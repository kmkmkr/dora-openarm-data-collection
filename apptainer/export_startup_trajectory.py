#!/usr/bin/env python3
"""Export synchronized OpenArm leader actions from a recorded episode to CSV."""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import pyarrow.parquet as pq
import yaml


EXPECTED_COORDINATE_FRAME = "openarm_v1_motor_zero"
EXPECTED_POSITION_UNIT = "radian"
EXPECTED_DOF = 8


def _load_action(path: Path) -> tuple[list[int], list[list[float]]]:
    table = pq.read_table(path, columns=["timestamp", "value"])
    timestamps = [int(value.as_py()) for value in table["timestamp"].cast("int64")]
    positions = table["value"].to_pylist()
    if len(timestamps) < 2 or len(timestamps) != len(positions):
        raise ValueError(f"{path}: expected at least two timestamped samples")
    if any(current <= previous for previous, current in zip(timestamps, timestamps[1:])):
        raise ValueError(f"{path}: timestamps must be strictly increasing")
    for sample_index, sample in enumerate(positions):
        if len(sample) != EXPECTED_DOF or not all(math.isfinite(value) for value in sample):
            raise ValueError(f"{path}: invalid {EXPECTED_DOF}-DOF sample at row {sample_index}")
    return timestamps, positions


def _write_csv(
    path: Path,
    source_dataset: Path,
    episode: str,
    side: str,
    common_start_ns: int,
    timestamps: list[int],
    positions: list[list[float]],
) -> None:
    rows = list(zip(timestamps, positions, strict=True))
    if timestamps[0] > common_start_ns:
        rows.insert(0, (common_start_ns, positions[0]))

    temporary_path = path.with_suffix(path.suffix + ".tmp")
    with temporary_path.open("w", encoding="utf-8", newline="") as output:
        output.write(f"# source_dataset={source_dataset}\n")
        output.write(f"# episode={episode}\n")
        output.write(f"# side={side}\n")
        output.write("# signal=leader_action_qpos\n")
        output.write(f"# coordinate_frame={EXPECTED_COORDINATE_FRAME}\n")
        output.write(f"# position_unit={EXPECTED_POSITION_UNIT}\n")
        output.write("time_s,joint_1,joint_2,joint_3,joint_4,joint_5,joint_6,joint_7,gripper\n")
        for timestamp_ns, sample in rows:
            relative_time_s = (timestamp_ns - common_start_ns) / 1_000_000_000
            values = ",".join(f"{value:.9g}" for value in sample)
            output.write(f"{relative_time_s:.9f},{values}\n")
    temporary_path.replace(path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--episode", default="0")
    args = parser.parse_args()

    dataset = args.dataset.resolve()
    metadata_path = dataset / "metadata.yaml"
    with metadata_path.open(encoding="utf-8") as metadata_file:
        metadata = yaml.safe_load(metadata_file)
    arm_metadata = metadata["equipment"]["embodiments"]["arms"]
    if arm_metadata.get("coordinate_frame") != EXPECTED_COORDINATE_FRAME:
        raise ValueError(
            f"{metadata_path}: expected coordinate_frame={EXPECTED_COORDINATE_FRAME}"
        )
    if arm_metadata.get("position_unit") != EXPECTED_POSITION_UNIT:
        raise ValueError(f"{metadata_path}: expected position_unit={EXPECTED_POSITION_UNIT}")
    if len(arm_metadata.get("motor_order", [])) != EXPECTED_DOF:
        raise ValueError(f"{metadata_path}: expected {EXPECTED_DOF} entries in motor_order")

    episode_root = dataset / "episodes" / args.episode / "action" / "arms"
    trajectories: dict[str, tuple[list[int], list[list[float]]]] = {}
    for side in ("left", "right"):
        trajectories[side] = _load_action(episode_root / side / "qpos.parquet")

    common_start_ns = min(values[0][0] for values in trajectories.values())
    args.output.mkdir(parents=True, exist_ok=True)
    for side, (timestamps, positions) in trajectories.items():
        output_path = args.output / f"{side}_arm.csv"
        _write_csv(
            output_path,
            dataset,
            args.episode,
            side,
            common_start_ns,
            timestamps,
            positions,
        )
        duration_s = (timestamps[-1] - common_start_ns) / 1_000_000_000
        print(f"Exported {output_path}: {len(timestamps)} samples, {duration_s:.6f} s")


if __name__ == "__main__":
    main()
