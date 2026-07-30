#!/usr/bin/env python3
"""Move exactly one OpenArm CAN interface to the stored motor-zero pose.

This tool never writes motor-zero parameters. It reads the current motor state,
enables torque on the selected SocketCAN interface only, and sends a smooth MIT
position trajectory to 0 degrees for J1-J7 and the gripper. Torque is disabled
on every exit path.
"""

from __future__ import annotations

import argparse
import math
import re
import sys
import time
from dataclasses import dataclass
from typing import Any, Mapping, Sequence


CAN_PORT_PATTERN = re.compile(r"can[0-9]+")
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

# Conservative startup gains already used by openarm_teleop::AdjustPosition().
POSITION_KP = {
    "joint_1": 50.0,
    "joint_2": 50.0,
    "joint_3": 50.0,
    "joint_4": 50.0,
    "joint_5": 10.0,
    "joint_6": 10.0,
    "joint_7": 10.0,
    "gripper": 10.0,
}
POSITION_KD = {
    "joint_1": 1.2,
    "joint_2": 1.2,
    "joint_3": 1.2,
    "joint_4": 1.2,
    "joint_5": 0.3,
    "joint_6": 0.2,
    "joint_7": 0.3,
    "gripper": 0.5,
}

# Union of the OpenArm v1 left/right physical limits with a small readback
# tolerance. These bounds reject a bad zero calibration before motion starts.
START_POSITION_LIMITS_DEG = {
    "joint_1": (-205.0, 205.0),
    "joint_2": (-195.0, 195.0),
    "joint_3": (-95.0, 95.0),
    "joint_4": (-5.0, 145.0),
    "joint_5": (-95.0, 95.0),
    "joint_6": (-50.0, 50.0),
    "joint_7": (-95.0, 95.0),
    "gripper": (-65.0, 5.0),
}


@dataclass(frozen=True)
class MotionLimits:
    max_speed_deg_s: float
    initial_velocity_limit_deg_s: float
    runtime_velocity_limit_deg_s: float
    following_error_limit_deg: float
    position_tolerance_deg: float


def smoothstep(progress: float) -> float:
    """Cubic interpolation with zero velocity at both endpoints."""
    clamped = max(0.0, min(1.0, progress))
    return clamped * clamped * (3.0 - 2.0 * clamped)


def interpolate_positions(start_positions: Mapping[str, float], progress: float) -> dict[str, float]:
    scale = 1.0 - smoothstep(progress)
    return {name: float(start_positions[name]) * scale for name in JOINT_NAMES}


def minimum_duration_seconds(start_positions: Mapping[str, float], max_speed_deg_s: float) -> float:
    """Return duration required to cap cubic smoothstep peak joint speed."""
    maximum_distance = max(abs(float(start_positions[name])) for name in JOINT_NAMES)
    # The derivative of cubic smoothstep peaks at 1.5 times average speed.
    return max(2.0, 1.5 * maximum_distance / max_speed_deg_s)


def resolve_duration_seconds(
    start_positions: Mapping[str, float],
    requested_duration: float | None,
    max_speed_deg_s: float,
) -> float:
    required_duration = minimum_duration_seconds(start_positions, max_speed_deg_s)
    if requested_duration is not None and requested_duration + 1e-9 < required_duration:
        raise ValueError(
            f"--duration={requested_duration:.3f}s is too short for "
            f"--max-speed-deg-s={max_speed_deg_s:.3f}; use at least {required_duration:.3f}s"
        )
    return required_duration if requested_duration is None else requested_duration


def state_errors(
    states: Mapping[str, Mapping[str, float]],
    *,
    velocity_limit_deg_s: float,
    commanded_positions: Mapping[str, float] | None = None,
    following_error_limit_deg: float | None = None,
    require_response: bool = False,
) -> list[str]:
    errors: list[str] = []
    for name in JOINT_NAMES:
        state = states.get(name)
        if state is None:
            errors.append(f"{name}: state is missing")
            continue

        values = {
            key: float(state.get(key, math.nan))
            for key in ("position", "velocity", "torque", "temp_mos", "temp_rotor")
        }
        if not all(math.isfinite(value) for value in values.values()):
            errors.append(f"{name}: state contains NaN or Inf")
            continue
        if require_response and values["temp_mos"] <= 0.0 and values["temp_rotor"] <= 0.0:
            errors.append(f"{name}: no state response")
        if abs(values["velocity"]) > velocity_limit_deg_s:
            errors.append(
                f"{name}: velocity {values['velocity']:+.3f} deg/s exceeds "
                f"{velocity_limit_deg_s:.3f} deg/s"
            )

        minimum, maximum = START_POSITION_LIMITS_DEG[name]
        if not minimum <= values["position"] <= maximum:
            errors.append(
                f"{name}: position {values['position']:+.3f} deg is outside "
                f"the expected OpenArm v1 range [{minimum:.1f}, {maximum:.1f}]"
            )

        if commanded_positions is not None and following_error_limit_deg is not None:
            following_error = abs(values["position"] - float(commanded_positions[name]))
            if following_error > following_error_limit_deg:
                errors.append(
                    f"{name}: following error {following_error:.3f} deg exceeds "
                    f"{following_error_limit_deg:.3f} deg"
                )
    return errors


def cached_states(bus: Any) -> dict[str, dict[str, float]]:
    return {name: dict(bus._last_known_states[name]) for name in JOINT_NAMES}


def responding_motors(states: Mapping[str, Mapping[str, float]]) -> set[str]:
    return {
        name
        for name in JOINT_NAMES
        if name in states
        and (
            float(states[name].get("temp_mos", 0.0)) > 0.0
            or float(states[name].get("temp_rotor", 0.0)) > 0.0
        )
    }


def make_commands(positions: Mapping[str, float]) -> dict[str, tuple[float, float, float, float, float]]:
    return {
        name: (POSITION_KP[name], POSITION_KD[name], float(positions[name]), 0.0, 0.0)
        for name in JOINT_NAMES
    }


def send_checked_command(
    bus: Any,
    positions: Mapping[str, float],
    limits: MotionLimits,
) -> dict[str, dict[str, float]]:
    bus._mit_control_batch(make_commands(positions))
    states = cached_states(bus)
    errors = state_errors(
        states,
        velocity_limit_deg_s=limits.runtime_velocity_limit_deg_s,
        commanded_positions=positions,
        following_error_limit_deg=limits.following_error_limit_deg,
    )
    if errors:
        raise RuntimeError("runtime safety check failed:\n  " + "\n  ".join(errors))
    return states


def run_trajectory(
    bus: Any,
    start_positions: Mapping[str, float],
    *,
    duration_seconds: float,
    frequency_hz: float,
    limits: MotionLimits,
) -> None:
    step_count = max(1, math.ceil(duration_seconds * frequency_hz))
    period = 1.0 / frequency_hz
    start_time = time.perf_counter()
    next_report_second = 1

    for step in range(1, step_count + 1):
        progress = step / step_count
        positions = interpolate_positions(start_positions, progress)
        send_checked_command(bus, positions, limits)

        elapsed = time.perf_counter() - start_time
        if elapsed >= next_report_second or step == step_count:
            print(f"[MOVE] {100.0 * progress:6.2f}%  elapsed={elapsed:6.2f}s", flush=True)
            next_report_second += 1

        deadline = start_time + step * period
        remaining = deadline - time.perf_counter()
        if remaining > 0.0:
            time.sleep(remaining)


def settle_at_zero(
    bus: Any,
    *,
    settle_seconds: float,
    frequency_hz: float,
    limits: MotionLimits,
) -> dict[str, dict[str, float]]:
    zero_positions = {name: 0.0 for name in JOINT_NAMES}
    step_count = max(1, math.ceil(settle_seconds * frequency_hz))
    period = 1.0 / frequency_hz
    states: dict[str, dict[str, float]] = {}
    for _ in range(step_count):
        started = time.perf_counter()
        states = send_checked_command(bus, zero_positions, limits)
        remaining = period - (time.perf_counter() - started)
        if remaining > 0.0:
            time.sleep(remaining)
    return states


def print_positions(title: str, states: Mapping[str, Mapping[str, float]]) -> None:
    print(title)
    for name in JOINT_NAMES:
        print(
            f"  {name:9s} pos={float(states[name]['position']):+8.3f} deg  "
            f"vel={float(states[name]['velocity']):+8.3f} deg/s"
        )


def initialize_bus(can_port: str) -> Any:
    try:
        from lerobot.motors import Motor, MotorNormMode
        from lerobot.motors.damiao import DamiaoMotorsBus
    except ImportError as error:
        raise RuntimeError(
            "LeRobot Damiao support is unavailable; run this tool through "
            "apptainer/move_openarm_to_zero.sh"
        ) from error

    motors = {
        name: Motor(
            id=send_id,
            model=motor_type,
            norm_mode=MotorNormMode.DEGREES,
            motor_type_str=motor_type,
            recv_id=recv_id,
        )
        for name, send_id, recv_id, motor_type in MOTOR_CONFIG
    }
    return DamiaoMotorsBus(
        port=can_port,
        motors=motors,
        calibration={},
        can_interface="socketcan",
        use_can_fd=True,
        bitrate=1_000_000,
        data_bitrate=5_000_000,
    )


def confirm_motion(can_port: str, assume_yes: bool) -> bool:
    if assume_yes:
        return True
    if not sys.stdin.isatty():
        print("[ERROR] interactive confirmation requires a TTY; pass --yes to run non-interactively", file=sys.stderr)
        return False
    print("WARNING: the selected arm will move to motor-zero and can collide with its surroundings.")
    print("Support the arm: torque is disabled during preflight and again before exit.")
    print("Keep an emergency stop or power switch within reach. No other CAN port will be commanded.")
    answer = input(f"Type the target port '{can_port}' to continue: ").strip()
    return answer == can_port


def execute(args: argparse.Namespace) -> int:
    if not confirm_motion(args.can_port, args.yes):
        print("Cancelled; no motor command was sent.", file=sys.stderr)
        return 1

    limits = MotionLimits(
        max_speed_deg_s=args.max_speed_deg_s,
        initial_velocity_limit_deg_s=args.initial_velocity_limit_deg_s,
        runtime_velocity_limit_deg_s=args.runtime_velocity_limit_deg_s,
        following_error_limit_deg=args.following_error_limit_deg,
        position_tolerance_deg=args.position_tolerance_deg,
    )
    bus: Any | None = None
    connected = False
    zero_reached = False

    try:
        bus = initialize_bus(args.can_port)
        print(f"[INFO] Opening only {args.can_port} with CAN FD 1M/5M.", flush=True)
        bus.connect(handshake=False)
        connected = True

        # Disable is idempotent and provides a state response without a motion command.
        for _ in range(3):
            bus.disable_torque(num_retry=0)
            if responding_motors(cached_states(bus)) == set(JOINT_NAMES):
                break

        initial_states = cached_states(bus)
        initial_errors = state_errors(
            initial_states,
            velocity_limit_deg_s=limits.initial_velocity_limit_deg_s,
            require_response=True,
        )
        if initial_errors:
            raise RuntimeError("preflight safety check failed:\n  " + "\n  ".join(initial_errors))

        print_positions("[INFO] Initial motor state:", initial_states)
        start_positions = {name: float(initial_states[name]["position"]) for name in JOINT_NAMES}
        duration_seconds = resolve_duration_seconds(
            start_positions,
            args.duration,
            limits.max_speed_deg_s,
        )
        print(
            f"[INFO] Moving {args.can_port} to 0 deg over {duration_seconds:.3f}s "
            f"at {args.frequency_hz:.1f} Hz (speed limit {limits.max_speed_deg_s:.1f} deg/s).",
            flush=True,
        )

        bus.enable_torque(num_retry=1)
        run_trajectory(
            bus,
            start_positions,
            duration_seconds=duration_seconds,
            frequency_hz=args.frequency_hz,
            limits=limits,
        )
        final_states = settle_at_zero(
            bus,
            settle_seconds=args.settle_seconds,
            frequency_hz=args.frequency_hz,
            limits=limits,
        )
        print_positions("[INFO] Final motor state:", final_states)

        outside_tolerance = [
            f"{name}={float(final_states[name]['position']):+.3f} deg"
            for name in JOINT_NAMES
            if abs(float(final_states[name]["position"])) > limits.position_tolerance_deg
        ]
        if outside_tolerance:
            raise RuntimeError(
                f"zero-pose tolerance (+/-{limits.position_tolerance_deg:.3f} deg) was not reached: "
                + ", ".join(outside_tolerance)
            )

        zero_reached = True
        print(f"[OK] {args.can_port} reached the stored motor-zero pose.", flush=True)

        if args.hold:
            print("[HOLD] Holding zero pose. Press Ctrl+C to disable torque and exit.", flush=True)
            while True:
                settle_at_zero(
                    bus,
                    settle_seconds=0.1,
                    frequency_hz=args.frequency_hz,
                    limits=limits,
                )
        return 0
    except KeyboardInterrupt:
        print("\n[STOP] Ctrl+C received; disabling torque.", file=sys.stderr, flush=True)
        return 0 if zero_reached else 130
    except Exception as error:
        print(f"[ERROR] {type(error).__name__}: {error}", file=sys.stderr, flush=True)
        return 1
    finally:
        if connected:
            assert bus is not None
            try:
                bus.disable_torque(num_retry=2)
                print(f"[SAFE] Torque-disable command sent on {args.can_port}.", flush=True)
            except Exception as error:
                print(
                    f"[CRITICAL] Failed to send torque disable on {args.can_port}: {error}. "
                    "Use the hardware emergency stop or remove arm power.",
                    file=sys.stderr,
                    flush=True,
                )
            finally:
                try:
                    bus.disconnect(disable_torque=False)
                except Exception as error:
                    print(
                        f"[WARNING] Failed to close {args.can_port} cleanly: {error}",
                        file=sys.stderr,
                        flush=True,
                    )


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Move one OpenArm SocketCAN port to the stored motor-zero pose without "
            "writing calibration values."
        )
    )
    parser.add_argument("can_port", help="single SocketCAN port, for example can0")
    parser.add_argument(
        "--duration",
        type=float,
        help="trajectory duration in seconds; by default it is derived from the speed limit",
    )
    parser.add_argument("--max-speed-deg-s", type=float, default=10.0)
    parser.add_argument("--frequency-hz", type=float, default=100.0)
    parser.add_argument("--settle-seconds", type=float, default=1.0)
    parser.add_argument("--position-tolerance-deg", type=float, default=2.0)
    parser.add_argument("--initial-velocity-limit-deg-s", type=float, default=5.0)
    parser.add_argument("--runtime-velocity-limit-deg-s", type=float, default=60.0)
    parser.add_argument("--following-error-limit-deg", type=float, default=15.0)
    parser.add_argument(
        "--hold",
        action="store_true",
        help="keep commanding zero until Ctrl+C; otherwise torque is disabled after verification",
    )
    parser.add_argument("--yes", action="store_true", help="skip the interactive port confirmation")
    args = parser.parse_args(argv)

    if CAN_PORT_PATTERN.fullmatch(args.can_port) is None:
        parser.error("can_port must be a SocketCAN name such as can0 (motor IDs such as 0x01 are not valid)")

    positive_values = {
        "--max-speed-deg-s": args.max_speed_deg_s,
        "--frequency-hz": args.frequency_hz,
        "--position-tolerance-deg": args.position_tolerance_deg,
        "--initial-velocity-limit-deg-s": args.initial_velocity_limit_deg_s,
        "--runtime-velocity-limit-deg-s": args.runtime_velocity_limit_deg_s,
        "--following-error-limit-deg": args.following_error_limit_deg,
    }
    if args.duration is not None:
        positive_values["--duration"] = args.duration
    for option, value in positive_values.items():
        if not math.isfinite(value) or value <= 0.0:
            parser.error(f"{option} must be a positive finite number")
    if not math.isfinite(args.settle_seconds) or args.settle_seconds < 0.0:
        parser.error("--settle-seconds must be a non-negative finite number")
    if args.frequency_hz > 500.0:
        parser.error("--frequency-hz must not exceed 500 Hz")
    if args.runtime_velocity_limit_deg_s < args.max_speed_deg_s:
        parser.error("--runtime-velocity-limit-deg-s must be at least --max-speed-deg-s")
    return args


def main(argv: Sequence[str] | None = None) -> int:
    return execute(parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
