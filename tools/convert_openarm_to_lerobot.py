#!/usr/bin/env python3
"""Convert an OpenArmDataset directory to the current LeRobotDataset format.

The converter uses LeRobot's public writer API instead of manually creating
`meta/`, `data/`, and `videos/` files. This keeps the output aligned with the
installed LeRobot codebase version.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import re
import shutil

import cv2
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import yaml

from lerobot.datasets import LeRobotDataset
from lerobot.utils.constants import ACTION, OBS_STATE


JOINT_NAMES = ["j0", "j1", "j2", "j3", "j4", "j5", "j6", "gripper"]


@dataclass(frozen=True)
class ArmSeries:
    timestamps_ns: np.ndarray
    qpos: np.ndarray
    qvel: np.ndarray | None = None
    qtorque: np.ndarray | None = None


def _slug(value: str) -> str:
    value = re.sub(r"[^A-Za-z0-9._-]+", "-", value.strip())
    value = value.strip("-._")
    return value or "dataset"


def _timestamp_ns(table: pa.Table) -> np.ndarray:
    return np.asarray(table["timestamp"].cast(pa.int64()).to_pylist(), dtype=np.int64)


def _list_column_to_array(column: pa.ChunkedArray) -> np.ndarray:
    return np.asarray([x.as_py() for x in column], dtype=np.float32)


def _read_action(path: Path) -> ArmSeries:
    table = pq.read_table(path)
    return ArmSeries(
        timestamps_ns=_timestamp_ns(table),
        qpos=_list_column_to_array(table["value"]),
    )


def _read_observation(path: Path) -> ArmSeries:
    table = pq.read_table(path)
    qpos = _list_column_to_array(table["qpos"] if "qpos" in table.column_names else table["value"])
    qvel = _list_column_to_array(table["qvel"]) if "qvel" in table.column_names else None
    qtorque = _list_column_to_array(table["qtorque"]) if "qtorque" in table.column_names else None
    return ArmSeries(
        timestamps_ns=_timestamp_ns(table),
        qpos=qpos,
        qvel=qvel,
        qtorque=qtorque,
    )


def _nearest_index(timestamps_ns: np.ndarray, target_ns: int) -> tuple[int, int]:
    idx = int(np.searchsorted(timestamps_ns, target_ns))
    candidates = []
    if idx < len(timestamps_ns):
        candidates.append(idx)
    if idx > 0:
        candidates.append(idx - 1)
    if not candidates:
        raise ValueError("empty timestamp series")
    best = min(candidates, key=lambda i: abs(int(timestamps_ns[i]) - int(target_ns)))
    return best, abs(int(timestamps_ns[best]) - int(target_ns))


def _concat_right_left(right: np.ndarray, left: np.ndarray) -> np.ndarray:
    return np.concatenate([right, left]).astype(np.float32, copy=False)


def _feature_names(prefix: str) -> list[str]:
    return [f"right_{name}" for name in JOINT_NAMES] + [f"left_{name}" for name in JOINT_NAMES]


def _load_metadata(source: Path) -> dict:
    path = source / "metadata.yaml"
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def _episode_success(episode: dict) -> bool:
    value = episode.get("success", True)
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return bool(value)


def _episode_ids(metadata: dict, source: Path, outcome: str) -> list[int]:
    if metadata.get("episodes"):
        ids = []
        for episode in metadata["episodes"]:
            success = _episode_success(episode)
            if outcome == "success" and not success:
                continue
            if outcome == "fail" and success:
                continue
            ids.append(int(episode["id"]))
        return ids

    episodes_dir = source / "episodes"
    if outcome == "fail":
        return []
    return sorted(int(p.name) for p in episodes_dir.iterdir() if p.is_dir() and p.name.isdigit())


def _task_for_episode(metadata: dict, episode_id: int, fallback: str) -> str:
    tasks = metadata.get("tasks") or []
    episodes = {int(ep.get("id", -1)): ep for ep in metadata.get("episodes", [])}
    task_index = int(episodes.get(episode_id, {}).get("task_index", 0))
    if 0 <= task_index < len(tasks):
        return tasks[task_index].get("prompt") or tasks[task_index].get("description") or fallback
    if tasks:
        return tasks[0].get("prompt") or tasks[0].get("description") or fallback
    return fallback


def _read_image_rgb(path: Path) -> np.ndarray:
    image = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if image is None:
        raise RuntimeError(f"failed to read image: {path}")
    return cv2.cvtColor(image, cv2.COLOR_BGR2RGB)


def _parse_camera_names(args: argparse.Namespace) -> list[str]:
    value = args.camera_names or args.camera_name
    names = [name.strip() for name in value.split(",") if name.strip()]
    if not names:
        return []
    seen = set()
    for name in names:
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", name):
            raise ValueError(f"invalid camera name: {name!r}; use letters, numbers, and underscores")
        if name in seen:
            raise ValueError(f"duplicate camera name: {name}")
        seen.add(name)
    return names


def _camera_frames(episode_dir: Path, camera_name: str) -> tuple[list[Path], np.ndarray]:
    camera_dir = episode_dir / "cameras" / camera_name
    if not camera_dir.exists():
        return [], np.asarray([], dtype=np.int64)
    paths = sorted(camera_dir.glob("*.jpeg")) + sorted(camera_dir.glob("*.jpg")) + sorted(camera_dir.glob("*.png"))
    paths = sorted(paths, key=lambda p: int(p.stem))
    timestamps = np.asarray([int(p.stem) for p in paths], dtype=np.int64)
    return paths, timestamps


def _frame_times_from_arms(right_action: ArmSeries, left_action: ArmSeries, fps: int) -> np.ndarray:
    start = max(int(right_action.timestamps_ns[0]), int(left_action.timestamps_ns[0]))
    stop = min(int(right_action.timestamps_ns[-1]), int(left_action.timestamps_ns[-1]))
    if stop <= start:
        return np.asarray([], dtype=np.int64)
    step = int(round(1_000_000_000 / fps))
    return np.arange(start, stop + 1, step, dtype=np.int64)


def _load_episode(episode_dir: Path) -> dict[str, ArmSeries]:
    return {
        "right_action": _read_action(episode_dir / "action" / "arms" / "right" / "qpos.parquet"),
        "left_action": _read_action(episode_dir / "action" / "arms" / "left" / "qpos.parquet"),
        "right_observation": _read_observation(episode_dir / "obs" / "arms" / "right" / "state.parquet"),
        "left_observation": _read_observation(episode_dir / "obs" / "arms" / "left" / "state.parquet"),
    }


def _build_features(camera_shapes: dict[str, tuple[int, int, int]], use_videos: bool, include_dynamics: bool) -> dict:
    dim = len(JOINT_NAMES) * 2
    names = _feature_names("qpos")
    features = {
        OBS_STATE: {"dtype": "float32", "shape": (dim,), "names": names},
        ACTION: {"dtype": "float32", "shape": (dim,), "names": names},
    }
    if include_dynamics:
        features["observation.velocity"] = {"dtype": "float32", "shape": (dim,), "names": names}
        features["observation.torque"] = {"dtype": "float32", "shape": (dim,), "names": names}
    for camera_name, image_shape in camera_shapes.items():
        height, width, channels = image_shape
        features[f"observation.images.{camera_name}"] = {
            "dtype": "video" if use_videos else "image",
            "shape": (height, width, channels),
            "names": ["height", "width", "channel"],
        }
    return features


def _episode_camera_shapes(first_episode_dir: Path, camera_names: list[str], no_camera: bool) -> dict[str, tuple[int, int, int]]:
    if no_camera:
        return {}
    shapes = {}
    for camera_name in camera_names:
        paths, _ = _camera_frames(first_episode_dir, camera_name)
        if not paths:
            continue
        shapes[camera_name] = _read_image_rgb(paths[0]).shape
    return shapes


def _episode_camera_data(episode_dir: Path, camera_names: list[str]) -> dict[str, tuple[list[Path], np.ndarray]]:
    data = {}
    for camera_name in camera_names:
        paths, timestamps = _camera_frames(episode_dir, camera_name)
        if paths:
            data[camera_name] = (paths, timestamps)
    return data


def _nearest_camera_images(
    camera_data: dict[str, tuple[list[Path], np.ndarray]],
    target_ns: int,
) -> tuple[dict[str, Path], list[int]]:
    images = {}
    dts = []
    for camera_name, (paths, timestamps) in camera_data.items():
        idx, dt = _nearest_index(timestamps, int(target_ns))
        images[camera_name] = paths[idx]
        dts.append(dt)
    return images, dts

def _write_conversion_manifest(output_root: Path, source: Path, args: argparse.Namespace, stats: dict) -> None:
    manifest = {
        "source": str(source.resolve()),
        "fps": args.fps,
        "camera_names": _parse_camera_names(args),
        "episode_outcome": args.episode_outcome,
        "use_videos": not args.no_videos,
        "include_dynamics": not args.no_dynamics,
        "nearest_tolerance_ms": args.max_nearest_dt_ms,
        "stats": stats,
    }
    with (output_root / "openarm_conversion.json").open("w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)


def convert(args: argparse.Namespace) -> Path:
    source = args.source.resolve()
    if not source.exists():
        raise FileNotFoundError(source)

    metadata = _load_metadata(source)
    repo_id = args.repo_id or f"local/{_slug(source.name)}"
    output_root = (args.output_root or source.with_name(f"{source.name}_lerobot")).resolve()
    if output_root.exists():
        if not args.overwrite:
            raise FileExistsError(f"output already exists: {output_root} (pass --overwrite to replace it)")
        shutil.rmtree(output_root)

    episode_ids = _episode_ids(metadata, source, args.episode_outcome)
    if not episode_ids:
        message = f"no {args.episode_outcome} episodes found in {source}"
        if args.allow_empty:
            print(f"skipping conversion: {message}")
            return output_root
        raise RuntimeError(message)

    camera_names = _parse_camera_names(args)
    first_episode_dir = source / "episodes" / str(episode_ids[0])
    camera_shapes = _episode_camera_shapes(first_episode_dir, camera_names, args.no_camera)
    if args.camera_names and not args.no_camera:
        missing = sorted(set(camera_names) - set(camera_shapes))
        if missing:
            raise RuntimeError(f"missing camera frames in first episode for {missing}")
    active_camera_names = list(camera_shapes)

    features = _build_features(
        camera_shapes=camera_shapes,
        use_videos=not args.no_videos,
        include_dynamics=not args.no_dynamics,
    )

    dataset = LeRobotDataset.create(
        repo_id=repo_id,
        fps=args.fps,
        root=output_root,
        robot_type=args.robot_type,
        features=features,
        use_videos=not args.no_videos,
        image_writer_threads=args.image_writer_threads if active_camera_names else 0,
        batch_encoding_size=args.batch_encoding_size,
        encoder_threads=args.encoder_threads,
    )

    max_dt_ns = int(args.max_nearest_dt_ms * 1_000_000)
    conversion_stats: dict[str, dict] = {}
    try:
        for episode_id in episode_ids:
            episode_dir = source / "episodes" / str(episode_id)
            series = _load_episode(episode_dir)
            camera_data = _episode_camera_data(episode_dir, active_camera_names)
            if active_camera_names:
                missing = sorted(set(active_camera_names) - set(camera_data))
                if missing:
                    raise RuntimeError(f"episode {episode_id}: missing camera frames for {missing}")
                reference_camera = active_camera_names[0]
                frame_times = camera_data[reference_camera][1]
            else:
                frame_times = _frame_times_from_arms(series["right_action"], series["left_action"], args.fps)

            task = args.task or _task_for_episode(metadata, episode_id, "OpenArm teleoperation")
            added = 0
            skipped = 0
            worst_dt_ns = 0

            for target_ns in frame_times:
                indexes: dict[str, int] = {}
                dts: list[int] = []
                for key, arm_series in series.items():
                    idx, dt = _nearest_index(arm_series.timestamps_ns, int(target_ns))
                    indexes[key] = idx
                    dts.append(dt)
                camera_images: dict[str, Path] = {}
                if active_camera_names:
                    camera_images, camera_dts = _nearest_camera_images(camera_data, int(target_ns))
                    dts.extend(camera_dts)
                worst_dt_ns = max(worst_dt_ns, max(dts))
                if max(dts) > max_dt_ns:
                    skipped += 1
                    continue

                right_action = series["right_action"].qpos[indexes["right_action"]]
                left_action = series["left_action"].qpos[indexes["left_action"]]
                right_obs = series["right_observation"]
                left_obs = series["left_observation"]
                right_obs_idx = indexes["right_observation"]
                left_obs_idx = indexes["left_observation"]

                frame = {
                    ACTION: _concat_right_left(right_action, left_action),
                    OBS_STATE: _concat_right_left(right_obs.qpos[right_obs_idx], left_obs.qpos[left_obs_idx]),
                    "task": task,
                }
                if not args.no_dynamics:
                    zero_right = np.zeros_like(right_obs.qpos[right_obs_idx], dtype=np.float32)
                    zero_left = np.zeros_like(left_obs.qpos[left_obs_idx], dtype=np.float32)
                    frame["observation.velocity"] = _concat_right_left(
                        right_obs.qvel[right_obs_idx] if right_obs.qvel is not None else zero_right,
                        left_obs.qvel[left_obs_idx] if left_obs.qvel is not None else zero_left,
                    )
                    frame["observation.torque"] = _concat_right_left(
                        right_obs.qtorque[right_obs_idx] if right_obs.qtorque is not None else zero_right,
                        left_obs.qtorque[left_obs_idx] if left_obs.qtorque is not None else zero_left,
                    )
                for camera_name, image_path in camera_images.items():
                    frame[f"observation.images.{camera_name}"] = _read_image_rgb(image_path)

                dataset.add_frame(frame)
                added += 1

            if added == 0:
                dataset.clear_episode_buffer(delete_images=True)
                raise RuntimeError(f"episode {episode_id}: no frames added (skipped={skipped})")
            dataset.save_episode()
            conversion_stats[str(episode_id)] = {
                "frames": added,
                "skipped": skipped,
                "max_nearest_dt_ms": worst_dt_ns / 1_000_000,
                "task": task,
            }
            print(f"episode {episode_id}: wrote {added} frames, skipped {skipped}, max nearest dt {worst_dt_ns / 1_000_000:.3f} ms")
    finally:
        dataset.finalize()

    _write_conversion_manifest(output_root, source, args, conversion_stats)
    print(f"wrote LeRobotDataset: {output_root}")
    print(f"repo_id: {repo_id}")
    return output_root


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Convert OpenArmDataset to LeRobotDataset v3 format")
    parser.add_argument("source", type=Path, help="OpenArmDataset directory")
    parser.add_argument("--output-root", type=Path, help="Output LeRobotDataset root directory")
    parser.add_argument("--repo-id", help="LeRobot repo_id metadata, e.g. local/openarm_teleop")
    parser.add_argument("--fps", type=int, default=30, help="Output LeRobot fps. Use 30 for D435 quality checks.")
    parser.add_argument("--robot-type", default="openarm_v1", help="LeRobot robot_type metadata")
    parser.add_argument("--camera-name", default="d435", help="Single OpenArm camera directory name under episodes/<id>/cameras")
    parser.add_argument("--camera-names", help="Comma-separated OpenArm camera directory names to convert")
    parser.add_argument("--task", help="Override task string for all episodes")
    parser.add_argument(
        "--episode-outcome",
        choices=("success", "fail", "all"),
        default="success",
        help="Which OpenArm episodes to convert based on metadata.yaml success flag",
    )
    parser.add_argument("--max-nearest-dt-ms", type=float, default=50.0, help="Drop frames if nearest arm sample is farther than this")
    parser.add_argument("--image-writer-threads", type=int, default=4)
    parser.add_argument("--batch-encoding-size", type=int, default=1)
    parser.add_argument("--encoder-threads", type=int)
    parser.add_argument("--no-camera", action="store_true", help="Do not include camera images even if present")
    parser.add_argument("--no-videos", action="store_true", help="Store image features as PNG images instead of MP4 videos")
    parser.add_argument("--no-dynamics", action="store_true", help="Do not store observation.velocity/observation.torque")
    parser.add_argument("--overwrite", action="store_true", help="Replace output directory if it already exists")
    parser.add_argument("--allow-empty", action="store_true", help="Exit successfully if no episodes match --episode-outcome")
    return parser.parse_args()


def main() -> None:
    convert(parse_args())


if __name__ == "__main__":
    main()
