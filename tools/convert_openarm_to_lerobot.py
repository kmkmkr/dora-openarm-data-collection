#!/usr/bin/env python3
"""Convert an OpenArmDataset directory to the current LeRobotDataset format.

The converter uses LeRobot's public writer API instead of manually creating
`meta/`, `data/`, and `videos/` files. This keeps the output aligned with the
installed LeRobot codebase version.

OpenArmDataset stores motor positions and velocities in radians and orders
bimanual data right-arm first. LeRobot's ``BiOpenArmFollower`` exposes motor
features in degrees and orders them left-arm first. This converter normalizes
both conventions so training and ``lerobot-rollout`` use the same feature
contract.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import math
from pathlib import Path
import re
import shutil
import sys

import cv2
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import yaml

from lerobot.datasets import LeRobotDataset
from lerobot.robots.openarm_follower import (
    OPENARM_V1_CALIBRATION_METHOD,
    OPENARM_V1_COORDINATE_FRAME,
    OPENARM_V1_DESCRIPTION_PROFILE,
    OPENARM_V1_DESCRIPTION_REF,
    OPENARM_V1_HARDWARE_VERSION,
    OPENARM_V1_PHYSICAL_JOINT_LIMITS,
    OPENARM_V1_SAFE_JOINT_LIMITS,
)
from lerobot.utils.constants import ACTION, OBS_STATE


MOTOR_NAMES = [
    "joint_1",
    "joint_2",
    "joint_3",
    "joint_4",
    "joint_5",
    "joint_6",
    "joint_7",
    "gripper",
]
ARM_SIDES = ("left", "right")
SOURCE_POSITION_UNIT = "radian"
SOURCE_VELOCITY_UNIT = "radian_per_second"
LEROBOT_POSITION_UNIT = "degree"
LEROBOT_VELOCITY_UNIT = "degree_per_second"
TORQUE_UNIT = "newton_meter"
DEFAULT_ROBOT_TYPE = "bi_openarm_follower"
EXPECTED_SOURCE_ARM_CONTRACT = {
    "id": "OpenArm",
    "version": OPENARM_V1_HARDWARE_VERSION,
    "description_profile": OPENARM_V1_DESCRIPTION_PROFILE,
    "description_ref": OPENARM_V1_DESCRIPTION_REF,
    "coordinate_frame": OPENARM_V1_COORDINATE_FRAME,
    "calibration_method": OPENARM_V1_CALIBRATION_METHOD,
    "motor_order": MOTOR_NAMES,
    "position_unit": SOURCE_POSITION_UNIT,
    "velocity_unit": SOURCE_VELOCITY_UNIT,
}


class PositionLimitAudit:
    """Accumulate joint-limit statistics without modifying source values."""

    def __init__(self, tolerance_deg: float):
        if not math.isfinite(tolerance_deg) or tolerance_deg < 0:
            raise ValueError("limit tolerance must be a finite non-negative number")
        self.tolerance_deg = tolerance_deg
        self._limits = {
            "physical": self._flatten_limits(OPENARM_V1_PHYSICAL_JOINT_LIMITS),
            "deployment_safe": self._flatten_limits(OPENARM_V1_SAFE_JOINT_LIMITS),
        }
        self._sample_counts = {
            ACTION: {side: 0 for side in ARM_SIDES},
            OBS_STATE: {side: 0 for side in ARM_SIDES},
        }
        self._stats = {
            signal: {
                contract: {
                    name: {
                        "observed_min": math.inf,
                        "observed_max": -math.inf,
                        "below_count": 0,
                        "above_count": 0,
                        "max_excess_deg": 0.0,
                    }
                    for name in limits
                }
                for contract, limits in self._limits.items()
            }
            for signal in (ACTION, OBS_STATE)
        }

    @staticmethod
    def _flatten_limits(
        limits_by_side: dict[str, dict[str, tuple[float, float]]],
    ) -> dict[str, tuple[float, float]]:
        return {
            f"{side}_{motor}.pos": tuple(limits_by_side[side][motor])
            for side in ARM_SIDES
            for motor in MOTOR_NAMES
        }

    def update_arm(self, signal: str, side: str, values_deg: np.ndarray) -> None:
        if signal not in self._sample_counts:
            raise ValueError(f"unsupported position signal for limit audit: {signal}")
        if side not in ARM_SIDES:
            raise ValueError(f"unsupported arm side for limit audit: {side}")

        values = np.asarray(values_deg, dtype=np.float64)
        if values.ndim == 1:
            values = values.reshape(1, -1)
        if values.ndim != 2 or values.shape[1] != len(MOTOR_NAMES):
            raise ValueError(
                f"expected an N x {len(MOTOR_NAMES)} position matrix for {side}, got {values.shape}"
            )
        if values.shape[0] == 0:
            raise ValueError(f"empty {signal} position matrix for {side} arm")
        if not np.isfinite(values).all():
            raise ValueError(f"non-finite {signal} position found for {side} arm")

        self._sample_counts[signal][side] += values.shape[0]
        for motor_index, motor in enumerate(MOTOR_NAMES):
            name = f"{side}_{motor}.pos"
            column = values[:, motor_index]
            observed_min = float(column.min())
            observed_max = float(column.max())
            for contract, limits in self._limits.items():
                lower, upper = limits[name]
                stat = self._stats[signal][contract][name]
                stat["observed_min"] = min(stat["observed_min"], observed_min)
                stat["observed_max"] = max(stat["observed_max"], observed_max)
                below = column < lower - self.tolerance_deg
                above = column > upper + self.tolerance_deg
                stat["below_count"] += int(np.count_nonzero(below))
                stat["above_count"] += int(np.count_nonzero(above))
                if below.any():
                    stat["max_excess_deg"] = max(
                        stat["max_excess_deg"], float(lower - column[below].min())
                    )
                if above.any():
                    stat["max_excess_deg"] = max(
                        stat["max_excess_deg"], float(column[above].max() - upper)
                    )

    def violation_summaries(self) -> list[str]:
        summaries = []
        for signal, contracts in self._stats.items():
            for contract, joint_stats in contracts.items():
                violation_count = sum(
                    stat["below_count"] + stat["above_count"]
                    for stat in joint_stats.values()
                )
                violating_joints = sum(
                    stat["below_count"] + stat["above_count"] > 0
                    for stat in joint_stats.values()
                )
                if violation_count:
                    summaries.append(
                        f"{signal}/{contract}: {violation_count} values across {violating_joints} joints"
                    )
        return summaries

    def to_dict(self) -> dict:
        signals = {}
        for signal, contracts in self._stats.items():
            signal_result = {"samples_by_side": dict(self._sample_counts[signal])}
            for contract, joint_stats in contracts.items():
                violations = {}
                for name, stat in joint_stats.items():
                    count = stat["below_count"] + stat["above_count"]
                    if not count:
                        continue
                    violations[name] = {
                        "limit_deg": list(self._limits[contract][name]),
                        "observed_min_deg": stat["observed_min"],
                        "observed_max_deg": stat["observed_max"],
                        "below_count": stat["below_count"],
                        "above_count": stat["above_count"],
                        "max_excess_deg": stat["max_excess_deg"],
                    }
                signal_result[contract] = {
                    "violation_count": sum(
                        stat["below_count"] + stat["above_count"]
                        for stat in joint_stats.values()
                    ),
                    "violating_joint_count": len(violations),
                    "violations": violations,
                }
            signals[signal] = signal_result
        return {
            "scope": "all source position samples in selected episodes",
            "coordinate_frame": OPENARM_V1_COORDINATE_FRAME,
            "unit": LEROBOT_POSITION_UNIT,
            "tolerance_deg": self.tolerance_deg,
            "signals": signals,
        }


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
    qpos = _list_column_to_array(
        table["qpos"] if "qpos" in table.column_names else table["value"]
    )
    qvel = (
        _list_column_to_array(table["qvel"]) if "qvel" in table.column_names else None
    )
    qtorque = (
        _list_column_to_array(table["qtorque"])
        if "qtorque" in table.column_names
        else None
    )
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


def _concat_left_right(left: np.ndarray, right: np.ndarray) -> np.ndarray:
    """Return one LeRobot bimanual vector in left-arm then right-arm order."""

    left = np.asarray(left)
    right = np.asarray(right)
    expected_shape = (len(MOTOR_NAMES),)
    if left.shape != expected_shape or right.shape != expected_shape:
        raise ValueError(
            "expected one 8-value vector per arm "
            f"(left={left.shape}, right={right.shape}, expected={expected_shape})"
        )
    return np.concatenate([left, right]).astype(np.float32, copy=False)


def _angular_vector_to_lerobot(left: np.ndarray, right: np.ndarray) -> np.ndarray:
    """Convert a left/right radian vector to LeRobot's left/right degree vector."""

    radians = _concat_left_right(left, right)
    return np.rad2deg(radians).astype(np.float32, copy=False)


def _feature_names(attribute: str) -> list[str]:
    return [
        f"{side}_{motor}.{attribute}" for side in ARM_SIDES for motor in MOTOR_NAMES
    ]


def _load_metadata(source: Path) -> dict:
    path = source / "metadata.yaml"
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def _source_arm_contract(metadata: dict) -> dict:
    arms = metadata.get("equipment", {}).get("embodiments", {}).get("arms", {})
    return arms if isinstance(arms, dict) else {}


def _contract_values_equal(field: str, actual: object, expected: object) -> bool:
    if field in {"version", "description_ref"} and actual is not None:
        return str(actual) == str(expected)
    return actual == expected


def _validate_source_contract(metadata: dict, policy: str) -> dict:
    actual = _source_arm_contract(metadata)
    mismatches = []
    for field, expected in EXPECTED_SOURCE_ARM_CONTRACT.items():
        value = actual.get(field)
        if not _contract_values_equal(field, value, expected):
            mismatches.append({"field": field, "expected": expected, "actual": value})

    result = {
        "status": "matched" if not mismatches else "mismatch",
        "policy": policy,
        "expected": EXPECTED_SOURCE_ARM_CONTRACT,
        "actual": actual,
        "mismatches": mismatches,
    }
    if not mismatches or policy == "ignore":
        return result

    details = ", ".join(
        f"{item['field']}={item['actual']!r} (expected {item['expected']!r})"
        for item in mismatches
    )
    message = (
        "OpenArm source coordinate contract mismatch: "
        f"{details}. Refusing to assume that these values share the deployment motor zero."
    )
    if policy == "error":
        raise RuntimeError(message)
    print(f"WARNING: {message}", file=sys.stderr)
    return result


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
    return sorted(
        int(p.name) for p in episodes_dir.iterdir() if p.is_dir() and p.name.isdigit()
    )


def _task_for_episode(metadata: dict, episode_id: int, fallback: str) -> str:
    tasks = metadata.get("tasks") or []
    episodes = {int(ep.get("id", -1)): ep for ep in metadata.get("episodes", [])}
    task_index = int(episodes.get(episode_id, {}).get("task_index", 0))
    if 0 <= task_index < len(tasks):
        return (
            tasks[task_index].get("prompt")
            or tasks[task_index].get("description")
            or fallback
        )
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
            raise ValueError(
                f"invalid camera name: {name!r}; use letters, numbers, and underscores"
            )
        if name in seen:
            raise ValueError(f"duplicate camera name: {name}")
        seen.add(name)
    return names


def _camera_frames(
    episode_dir: Path, camera_name: str
) -> tuple[list[Path], np.ndarray]:
    camera_dir = episode_dir / "cameras" / camera_name
    if not camera_dir.exists():
        return [], np.asarray([], dtype=np.int64)
    paths = (
        sorted(camera_dir.glob("*.jpeg"))
        + sorted(camera_dir.glob("*.jpg"))
        + sorted(camera_dir.glob("*.png"))
    )
    paths = sorted(paths, key=lambda p: int(p.stem))
    timestamps = np.asarray([int(p.stem) for p in paths], dtype=np.int64)
    return paths, timestamps


def _frame_times_from_arms(
    right_action: ArmSeries, left_action: ArmSeries, fps: int
) -> np.ndarray:
    start = max(int(right_action.timestamps_ns[0]), int(left_action.timestamps_ns[0]))
    stop = min(int(right_action.timestamps_ns[-1]), int(left_action.timestamps_ns[-1]))
    if stop <= start:
        return np.asarray([], dtype=np.int64)
    step = int(round(1_000_000_000 / fps))
    return np.arange(start, stop + 1, step, dtype=np.int64)


def _load_episode(episode_dir: Path) -> dict[str, ArmSeries]:
    return {
        "left_action": _read_action(
            episode_dir / "action" / "arms" / "left" / "qpos.parquet"
        ),
        "right_action": _read_action(
            episode_dir / "action" / "arms" / "right" / "qpos.parquet"
        ),
        "left_observation": _read_observation(
            episode_dir / "obs" / "arms" / "left" / "state.parquet"
        ),
        "right_observation": _read_observation(
            episode_dir / "obs" / "arms" / "right" / "state.parquet"
        ),
    }


def _audit_source_limits(
    source: Path,
    episode_ids: list[int],
    tolerance_deg: float,
) -> PositionLimitAudit:
    audit = PositionLimitAudit(tolerance_deg)
    for episode_id in episode_ids:
        series = _load_episode(source / "episodes" / str(episode_id))
        for key, signal, side in (
            ("left_action", ACTION, "left"),
            ("right_action", ACTION, "right"),
            ("left_observation", OBS_STATE, "left"),
            ("right_observation", OBS_STATE, "right"),
        ):
            try:
                audit.update_arm(signal, side, np.rad2deg(series[key].qpos))
            except ValueError as exc:
                raise ValueError(f"episode {episode_id} {key}: {exc}") from exc
    return audit


def _apply_limit_policy(audit: PositionLimitAudit, policy: str) -> None:
    summaries = audit.violation_summaries()
    if not summaries or policy == "ignore":
        return
    message = (
        "OpenArm joint-limit audit found "
        + "; ".join(summaries)
        + ". Values were not clipped."
    )
    if policy == "error":
        raise RuntimeError(message)
    print(f"WARNING: {message}", file=sys.stderr)


def _build_features(
    camera_shapes: dict[str, tuple[int, int, int]],
    use_videos: bool,
    include_dynamics: bool,
) -> dict:
    dim = len(MOTOR_NAMES) * len(ARM_SIDES)
    position_names = _feature_names("pos")
    features = {
        OBS_STATE: {"dtype": "float32", "shape": (dim,), "names": position_names},
        ACTION: {"dtype": "float32", "shape": (dim,), "names": position_names},
    }
    if include_dynamics:
        features["observation.velocity"] = {
            "dtype": "float32",
            "shape": (dim,),
            "names": _feature_names("vel"),
        }
        features["observation.torque"] = {
            "dtype": "float32",
            "shape": (dim,),
            "names": _feature_names("torque"),
        }
    for camera_name, image_shape in camera_shapes.items():
        height, width, channels = image_shape
        features[f"observation.images.{camera_name}"] = {
            "dtype": "video" if use_videos else "image",
            "shape": (height, width, channels),
            "names": ["height", "width", "channel"],
        }
    return features


def _episode_camera_shapes(
    first_episode_dir: Path, camera_names: list[str], no_camera: bool
) -> dict[str, tuple[int, int, int]]:
    if no_camera:
        return {}
    shapes = {}
    for camera_name in camera_names:
        paths, _ = _camera_frames(first_episode_dir, camera_name)
        if not paths:
            continue
        shapes[camera_name] = _read_image_rgb(paths[0]).shape
    return shapes


def _episode_camera_data(
    episode_dir: Path, camera_names: list[str]
) -> dict[str, tuple[list[Path], np.ndarray]]:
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


def _serialize_joint_limits(
    limits_by_side: dict[str, dict[str, tuple[float, float]]],
) -> dict[str, dict[str, list[float]]]:
    return {
        side: {motor: list(limits_by_side[side][motor]) for motor in MOTOR_NAMES}
        for side in ARM_SIDES
    }


def _write_conversion_manifest(
    output_root: Path,
    source: Path,
    args: argparse.Namespace,
    stats: dict,
    source_contract: dict | None = None,
    limit_audit: PositionLimitAudit | None = None,
) -> None:
    manifest = {
        "source": str(source.resolve()),
        "fps": args.fps,
        "camera_names": _parse_camera_names(args),
        "episode_outcome": args.episode_outcome,
        "use_videos": not args.no_videos,
        "include_dynamics": not args.no_dynamics,
        "nearest_tolerance_ms": args.max_nearest_dt_ms,
        "feature_contract": {
            "arm_order": list(ARM_SIDES),
            "motor_order": MOTOR_NAMES,
            "position_names": _feature_names("pos"),
            "source_position_unit": SOURCE_POSITION_UNIT,
            "position_unit": LEROBOT_POSITION_UNIT,
            "source_velocity_unit": SOURCE_VELOCITY_UNIT,
            "velocity_unit": LEROBOT_VELOCITY_UNIT,
            "torque_unit": TORQUE_UNIT,
            "coordinate_frame": OPENARM_V1_COORDINATE_FRAME,
            "calibration_method": OPENARM_V1_CALIBRATION_METHOD,
            "hardware_version": OPENARM_V1_HARDWARE_VERSION,
            "description_profile": OPENARM_V1_DESCRIPTION_PROFILE,
            "description_ref": OPENARM_V1_DESCRIPTION_REF,
        },
        "source_contract": source_contract,
        "joint_limit_contract": {
            "unit": LEROBOT_POSITION_UNIT,
            "coordinate_frame": OPENARM_V1_COORDINATE_FRAME,
            "physical": _serialize_joint_limits(OPENARM_V1_PHYSICAL_JOINT_LIMITS),
            "deployment_safe": _serialize_joint_limits(OPENARM_V1_SAFE_JOINT_LIMITS),
            "policy": getattr(args, "limit_policy", "warn"),
        },
        "limit_audit": limit_audit.to_dict() if limit_audit is not None else None,
        "stats": stats,
    }
    with (output_root / "openarm_conversion.json").open("w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)


def convert(args: argparse.Namespace) -> Path:
    source = args.source.resolve()
    if not source.exists():
        raise FileNotFoundError(source)

    metadata = _load_metadata(source)
    source_contract = _validate_source_contract(metadata, args.source_contract_policy)
    repo_id = args.repo_id or f"local/{_slug(source.name)}"
    output_root = (
        args.output_root or source.with_name(f"{source.name}_lerobot")
    ).resolve()

    episode_ids = _episode_ids(metadata, source, args.episode_outcome)
    if not episode_ids:
        message = f"no {args.episode_outcome} episodes found in {source}"
        if args.allow_empty:
            print(f"skipping conversion: {message}")
            return output_root
        raise RuntimeError(message)

    limit_audit = _audit_source_limits(source, episode_ids, args.limit_tolerance_deg)
    _apply_limit_policy(limit_audit, args.limit_policy)

    if output_root.exists():
        if not args.overwrite:
            raise FileExistsError(
                f"output already exists: {output_root} (pass --overwrite to replace it)"
            )
        shutil.rmtree(output_root)

    camera_names = _parse_camera_names(args)
    first_episode_dir = source / "episodes" / str(episode_ids[0])
    camera_shapes = _episode_camera_shapes(
        first_episode_dir, camera_names, args.no_camera
    )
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
                    raise RuntimeError(
                        f"episode {episode_id}: missing camera frames for {missing}"
                    )
                reference_camera = active_camera_names[0]
                frame_times = camera_data[reference_camera][1]
            else:
                frame_times = _frame_times_from_arms(
                    series["right_action"], series["left_action"], args.fps
                )

            task = args.task or _task_for_episode(
                metadata, episode_id, "OpenArm teleoperation"
            )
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
                    camera_images, camera_dts = _nearest_camera_images(
                        camera_data, int(target_ns)
                    )
                    dts.extend(camera_dts)
                worst_dt_ns = max(worst_dt_ns, max(dts))
                if max(dts) > max_dt_ns:
                    skipped += 1
                    continue

                left_action = series["left_action"].qpos[indexes["left_action"]]
                right_action = series["right_action"].qpos[indexes["right_action"]]
                left_obs = series["left_observation"]
                right_obs = series["right_observation"]
                left_obs_idx = indexes["left_observation"]
                right_obs_idx = indexes["right_observation"]

                frame = {
                    ACTION: _angular_vector_to_lerobot(left_action, right_action),
                    OBS_STATE: _angular_vector_to_lerobot(
                        left_obs.qpos[left_obs_idx], right_obs.qpos[right_obs_idx]
                    ),
                    "task": task,
                }
                if not args.no_dynamics:
                    zero_left = np.zeros_like(
                        left_obs.qpos[left_obs_idx], dtype=np.float32
                    )
                    zero_right = np.zeros_like(
                        right_obs.qpos[right_obs_idx], dtype=np.float32
                    )
                    frame["observation.velocity"] = _angular_vector_to_lerobot(
                        left_obs.qvel[left_obs_idx]
                        if left_obs.qvel is not None
                        else zero_left,
                        right_obs.qvel[right_obs_idx]
                        if right_obs.qvel is not None
                        else zero_right,
                    )
                    frame["observation.torque"] = _concat_left_right(
                        left_obs.qtorque[left_obs_idx]
                        if left_obs.qtorque is not None
                        else zero_left,
                        right_obs.qtorque[right_obs_idx]
                        if right_obs.qtorque is not None
                        else zero_right,
                    )
                for camera_name, image_path in camera_images.items():
                    frame[f"observation.images.{camera_name}"] = _read_image_rgb(
                        image_path
                    )

                dataset.add_frame(frame)
                added += 1

            if added == 0:
                dataset.clear_episode_buffer(delete_images=True)
                raise RuntimeError(
                    f"episode {episode_id}: no frames added (skipped={skipped})"
                )
            dataset.save_episode()
            conversion_stats[str(episode_id)] = {
                "frames": added,
                "skipped": skipped,
                "max_nearest_dt_ms": worst_dt_ns / 1_000_000,
                "task": task,
            }
            print(
                f"episode {episode_id}: wrote {added} frames, skipped {skipped}, max nearest dt {worst_dt_ns / 1_000_000:.3f} ms"
            )
    finally:
        dataset.finalize()

    _write_conversion_manifest(
        output_root,
        source,
        args,
        conversion_stats,
        source_contract=source_contract,
        limit_audit=limit_audit,
    )
    print(f"wrote LeRobotDataset: {output_root}")
    print(f"repo_id: {repo_id}")
    return output_root


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Convert OpenArmDataset to LeRobotDataset v3 format"
    )
    parser.add_argument("source", type=Path, help="OpenArmDataset directory")
    parser.add_argument(
        "--output-root", type=Path, help="Output LeRobotDataset root directory"
    )
    parser.add_argument(
        "--repo-id", help="LeRobot repo_id metadata, e.g. local/openarm_teleop"
    )
    parser.add_argument(
        "--fps",
        type=int,
        default=30,
        help="Output LeRobot fps. Use 30 for D435 quality checks.",
    )
    parser.add_argument(
        "--robot-type",
        default=DEFAULT_ROBOT_TYPE,
        help=f"LeRobot robot_type metadata (default: {DEFAULT_ROBOT_TYPE})",
    )
    parser.add_argument(
        "--camera-name",
        default="d435",
        help="Single OpenArm camera directory name under episodes/<id>/cameras",
    )
    parser.add_argument(
        "--camera-names",
        help="Comma-separated OpenArm camera directory names to convert",
    )
    parser.add_argument("--task", help="Override task string for all episodes")
    parser.add_argument(
        "--episode-outcome",
        choices=("success", "fail", "all"),
        default="success",
        help="Which OpenArm episodes to convert based on metadata.yaml success flag",
    )
    parser.add_argument(
        "--max-nearest-dt-ms",
        type=float,
        default=50.0,
        help="Drop frames if nearest arm sample is farther than this",
    )
    parser.add_argument("--image-writer-threads", type=int, default=4)
    parser.add_argument("--batch-encoding-size", type=int, default=1)
    parser.add_argument("--encoder-threads", type=int)
    parser.add_argument(
        "--no-camera",
        action="store_true",
        help="Do not include camera images even if present",
    )
    parser.add_argument(
        "--no-videos",
        action="store_true",
        help="Store image features as PNG images instead of MP4 videos",
    )
    parser.add_argument(
        "--no-dynamics",
        action="store_true",
        help="Do not store observation.velocity/observation.torque",
    )
    parser.add_argument(
        "--source-contract-policy",
        choices=("error", "warn", "ignore"),
        default="error",
        help=(
            "How to handle metadata that does not declare the OpenArm v1.1 motor-zero coordinate "
            "contract (default: error)"
        ),
    )
    parser.add_argument(
        "--limit-policy",
        choices=("error", "warn", "ignore"),
        default="warn",
        help="How to handle physical or deployment-safe joint-limit violations (default: warn)",
    )
    parser.add_argument(
        "--limit-tolerance-deg",
        type=float,
        default=0.5,
        help="Tolerance applied when auditing joint limits in degrees (default: 0.5)",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace output directory if it already exists",
    )
    parser.add_argument(
        "--allow-empty",
        action="store_true",
        help="Exit successfully if no episodes match --episode-outcome",
    )
    return parser.parse_args(argv)


def main() -> None:
    convert(parse_args())


if __name__ == "__main__":
    main()
