#!/usr/bin/env python3
"""Verify OpenArm motor-zero state from torque-disable response frames.

The OpenArm CAN 1.2.9 Python batch receive path did not reliably populate its
state cache in this setup. This tool therefore uses LeRobot's sequential Damiao
transport: it sends only the idempotent torque-disable command and waits for the
matching state response from each motor. It never enables torque, sends MIT
control commands, or writes motor-zero parameters. The arms must be physically
supported before it is run.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence


DEFAULT_PORTS = ("can0", "can2", "can1", "can3")
JOINT_NAMES = (
    "joint_1",
    "joint_2",
    "joint_3",
    "joint_4",
    "joint_5",
    "joint_6",
    "joint_7",
    "gripper",
)
MOTOR_CONFIG = (
    ("joint_1", 0x01, 0x11, "dm8009"),
    ("joint_2", 0x02, 0x12, "dm8009"),
    ("joint_3", 0x03, 0x13, "dm4340"),
    ("joint_4", 0x04, 0x14, "dm4340"),
    ("joint_5", 0x05, 0x15, "dm4310"),
    ("joint_6", 0x06, 0x16, "dm4310"),
    ("joint_7", 0x07, 0x17, "dm4310"),
    ("gripper", 0x08, 0x18, "dm4310"),
)


@dataclass(frozen=True)
class JointSummary:
    name: str
    position_mean_deg: float
    position_min_deg: float
    position_max_deg: float
    velocity_abs_max_deg_s: float
    torque_abs_max_nm: float
    temperature_mos_c: float
    temperature_rotor_c: float
    response_seen: bool
    position_passed: bool
    stationary_passed: bool
    passed: bool


@dataclass(frozen=True)
class PortSummary:
    port: str
    joints: tuple[JointSummary, ...]
    passed: bool


def summarize_joint(
    name: str,
    positions_deg: Sequence[float],
    velocities_deg_s: Sequence[float],
    torques_nm: Sequence[float],
    temperature_mos_c: float,
    temperature_rotor_c: float,
    *,
    position_limit_deg: float,
    velocity_limit_deg_s: float,
) -> JointSummary:
    if not positions_deg or not velocities_deg_s or not torques_nm:
        raise ValueError(f"{name}: no motor-state samples")
    if not (
        len(positions_deg) == len(velocities_deg_s) == len(torques_nm)
    ):
        raise ValueError(f"{name}: inconsistent motor-state sample counts")

    position_mean_deg = statistics.fmean(positions_deg)
    velocity_abs_max_deg_s = max(abs(value) for value in velocities_deg_s)
    response_seen = temperature_mos_c > 0.0 or temperature_rotor_c > 0.0
    position_passed = abs(position_mean_deg) <= position_limit_deg
    stationary_passed = velocity_abs_max_deg_s <= velocity_limit_deg_s

    return JointSummary(
        name=name,
        position_mean_deg=position_mean_deg,
        position_min_deg=min(positions_deg),
        position_max_deg=max(positions_deg),
        velocity_abs_max_deg_s=velocity_abs_max_deg_s,
        torque_abs_max_nm=max(abs(value) for value in torques_nm),
        temperature_mos_c=float(temperature_mos_c),
        temperature_rotor_c=float(temperature_rotor_c),
        response_seen=response_seen,
        position_passed=position_passed,
        stationary_passed=stationary_passed,
        passed=response_seen and position_passed and stationary_passed,
    )


def initialize_bus(
    motor_class: Any,
    motor_norm_mode: Any,
    bus_class: Any,
    port: str,
) -> Any:
    motors = {
        name: motor_class(
            id=send_id,
            model=motor_type,
            norm_mode=motor_norm_mode.DEGREES,
            motor_type_str=motor_type,
            recv_id=recv_id,
        )
        for name, send_id, recv_id, motor_type in MOTOR_CONFIG
    }
    bus = bus_class(
        port=port,
        motors=motors,
        calibration={},
        can_interface="socketcan",
        use_can_fd=True,
        bitrate=1_000_000,
        data_bitrate=5_000_000,
    )
    # handshake=False is safety-critical: the Damiao handshake enables motors.
    bus.connect(handshake=False)
    return bus


def read_port(runtime: tuple[Any, Any, Any], port: str, args: argparse.Namespace) -> PortSummary:
    motor_class, motor_norm_mode, bus_class = runtime
    bus = initialize_bus(motor_class, motor_norm_mode, bus_class, port)
    positions = {name: [] for name in JOINT_NAMES}
    velocities = {name: [] for name in JOINT_NAMES}
    torques = {name: [] for name in JOINT_NAMES}

    try:
        # Send disable one motor at a time and wait for its matching response. This
        # avoids the response-drain race in the OpenArm CAN 1.2.9 Python binding.
        for _ in range(args.samples):
            bus.disable_torque(num_retry=0)
            for name in JOINT_NAMES:
                state = bus._last_known_states[name]
                positions[name].append(float(state["position"]))
                velocities[name].append(float(state["velocity"]))
                torques[name].append(float(state["torque"]))
            time.sleep(args.interval_ms / 1000.0)

        joints = tuple(
            summarize_joint(
                name,
                positions[name],
                velocities[name],
                torques[name],
                bus._last_known_states[name]["temp_mos"],
                bus._last_known_states[name]["temp_rotor"],
                position_limit_deg=args.position_limit_deg,
                velocity_limit_deg_s=args.velocity_limit_deg_s,
            )
            for name in JOINT_NAMES
        )
    finally:
        if bus.is_connected:
            # Every motor was just disabled. Avoid any implicit state command here.
            bus.disconnect(disable_torque=False)

    return PortSummary(
        port=port,
        joints=joints,
        passed=all(joint.passed for joint in joints),
    )


def print_port_summary(summary: PortSummary) -> None:
    print(f"\n[{summary.port}]")
    print(
        "joint       pos_mean_deg  pos_range_deg       vel_max_deg_s  "
        "tau_max_nm  temp_mos  result"
    )
    for joint in summary.joints:
        position_range = f"{joint.position_min_deg:+7.3f}..{joint.position_max_deg:+7.3f}"
        result = "PASS" if joint.passed else "FAIL"
        print(
            f"{joint.name:10s} {joint.position_mean_deg:+12.3f}  "
            f"{position_range:19s} {joint.velocity_abs_max_deg_s:14.3f}  "
            f"{joint.torque_abs_max_nm:10.3f} {joint.temperature_mos_c:9.1f}  {result}"
        )
    print(f"port_result: {'PASS' if summary.passed else 'FAIL'}")


def write_json_report(
    path: Path,
    args: argparse.Namespace,
    summaries: Sequence[PortSummary],
    errors: dict[str, str],
) -> None:
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "torque_off_snapshot_contract": {
            "allowed": [
                "idempotent torque-disable command",
                "CAN state response receive",
            ],
            "forbidden_and_not_used": [
                "torque enable",
                "MIT control",
                "motor-zero write",
            ],
        },
        "thresholds": {
            "position_limit_deg": args.position_limit_deg,
            "velocity_limit_deg_s": args.velocity_limit_deg_s,
        },
        "sampling": {
            "samples": args.samples,
            "interval_ms": args.interval_ms,
        },
        "ports": [asdict(summary) for summary in summaries],
        "errors": errors,
        "passed": not errors and all(summary.passed for summary in summaries),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"\nJSON report: {path}")


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Keep OpenArm torque disabled, decode the disable response without sending "
            "motion/zero commands, then verify a physically held zero pose."
        )
    )
    parser.add_argument(
        "ports",
        nargs="*",
        default=list(DEFAULT_PORTS),
        help="SocketCAN ports (default: can0 can2 can1 can3)",
    )
    parser.add_argument("--samples", type=int, default=20)
    parser.add_argument("--interval-ms", type=float, default=20.0)
    parser.add_argument("--position-limit-deg", type=float, default=2.0)
    parser.add_argument("--velocity-limit-deg-s", type=float, default=3.0)
    parser.add_argument("--output-json", type=Path)
    args = parser.parse_args(argv)

    if not args.ports:
        parser.error("at least one CAN port is required")
    if len(set(args.ports)) != len(args.ports):
        parser.error("CAN ports must not be duplicated")
    if args.samples <= 0:
        parser.error("--samples must be positive")
    if args.interval_ms < 0:
        parser.error("--interval-ms must be non-negative")
    if args.position_limit_deg < 0 or args.velocity_limit_deg_s < 0:
        parser.error("verification limits must be non-negative")
    return args


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        from lerobot.motors import Motor, MotorNormMode
        from lerobot.motors.damiao import DamiaoMotorsBus
    except ImportError:
        print(
            "[ERROR] LeRobot Damiao support is unavailable; run this tool through "
            "apptainer/verify_openarm_zero_state.sh",
            file=sys.stderr,
        )
        return 1

    print(
        "TORQUE-OFF SNAPSHOT CONTRACT: idempotent disable responses only",
        flush=True,
    )
    print("No torque enable, MIT control, or motor-zero write is performed.")
    print("The arms may move under gravity; they must be physically supported.")

    summaries: list[PortSummary] = []
    errors: dict[str, str] = {}
    runtime = (Motor, MotorNormMode, DamiaoMotorsBus)
    for port in args.ports:
        try:
            summary = read_port(runtime, port, args)
        except Exception as error:  # Keep checking the remaining independent CAN buses.
            errors[port] = f"{type(error).__name__}: {error}"
            print(f"\n[{port}] ERROR: {errors[port]}", file=sys.stderr)
            continue
        summaries.append(summary)
        print_port_summary(summary)

    if args.output_json is not None:
        write_json_report(args.output_json, args, summaries, errors)

    if errors or len(summaries) != len(args.ports):
        print("\noverall_result: ERROR", file=sys.stderr)
        return 1
    if not all(summary.passed for summary in summaries):
        print("\noverall_result: FAIL (threshold exceeded)", flush=True)
        return 2
    print("\noverall_result: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
