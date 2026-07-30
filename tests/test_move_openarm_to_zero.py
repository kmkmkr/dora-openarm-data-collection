from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path
from unittest.mock import patch


TOOL_PATH = Path(__file__).parents[1] / "tools" / "move_openarm_to_zero.py"
SPEC = importlib.util.spec_from_file_location("move_openarm_to_zero", TOOL_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"could not load zero-pose tool from {TOOL_PATH}")
tool = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = tool
SPEC.loader.exec_module(tool)


class TestMoveOpenArmToZero(unittest.TestCase):
    def test_cli_accepts_one_socketcan_port(self) -> None:
        args = tool.parse_args(["can2", "--yes"])

        self.assertEqual(args.can_port, "can2")
        self.assertTrue(args.yes)

    def test_cli_rejects_motor_arbitration_id(self) -> None:
        with self.assertRaises(SystemExit):
            tool.parse_args(["0x01", "--yes"])

    def test_smoothstep_interpolation_starts_at_current_and_ends_at_zero(self) -> None:
        start = {name: float(index + 1) for index, name in enumerate(tool.JOINT_NAMES)}

        self.assertEqual(tool.interpolate_positions(start, 0.0), start)
        self.assertEqual(
            tool.interpolate_positions(start, 1.0),
            {name: 0.0 for name in tool.JOINT_NAMES},
        )

    def test_automatic_duration_caps_smoothstep_peak_speed(self) -> None:
        start = {name: 0.0 for name in tool.JOINT_NAMES}
        start["joint_2"] = 90.0

        duration = tool.minimum_duration_seconds(start, max_speed_deg_s=10.0)

        self.assertAlmostEqual(duration, 13.5)

    def test_explicit_unsafe_duration_is_rejected(self) -> None:
        start = {name: 90.0 for name in tool.JOINT_NAMES}

        with self.assertRaisesRegex(ValueError, "too short"):
            tool.resolve_duration_seconds(start, requested_duration=2.0, max_speed_deg_s=10.0)

    def test_preflight_detects_missing_response(self) -> None:
        states = {
            name: {
                "position": 0.0,
                "velocity": 0.0,
                "torque": 0.0,
                "temp_mos": 30.0,
                "temp_rotor": 30.0,
            }
            for name in tool.JOINT_NAMES
        }
        states["joint_7"]["temp_mos"] = 0.0
        states["joint_7"]["temp_rotor"] = 0.0

        errors = tool.state_errors(states, velocity_limit_deg_s=5.0, require_response=True)

        self.assertIn("joint_7: no state response", errors)

    def test_runtime_detects_excessive_following_error(self) -> None:
        states = {
            name: {
                "position": 0.0,
                "velocity": 0.0,
                "torque": 0.0,
                "temp_mos": 30.0,
                "temp_rotor": 30.0,
            }
            for name in tool.JOINT_NAMES
        }
        commands = {name: 0.0 for name in tool.JOINT_NAMES}
        commands["joint_3"] = 20.0

        errors = tool.state_errors(
            states,
            velocity_limit_deg_s=60.0,
            commanded_positions=commands,
            following_error_limit_deg=15.0,
        )

        self.assertTrue(any(error.startswith("joint_3: following error") for error in errors))

    def test_execute_commands_only_the_selected_bus_and_disables_on_exit(self) -> None:
        class FakeBus:
            def __init__(self) -> None:
                self.connected = False
                self.enable_calls = 0
                self.disable_calls = 0
                self.commands = []
                self._last_known_states = {
                    name: {
                        "position": 5.0,
                        "velocity": 0.0,
                        "torque": 0.0,
                        "temp_mos": 30.0,
                        "temp_rotor": 30.0,
                    }
                    for name in tool.JOINT_NAMES
                }

            def connect(self, handshake: bool) -> None:
                self.connected = True
                self.handshake = handshake

            def enable_torque(self, num_retry: int) -> None:
                self.enable_calls += 1

            def disable_torque(self, num_retry: int) -> None:
                self.disable_calls += 1

            def disconnect(self, disable_torque: bool) -> None:
                self.connected = False
                self.disconnect_disable_torque = disable_torque

            def _mit_control_batch(self, commands) -> None:
                self.commands.append(commands)
                for name, command in commands.items():
                    self._last_known_states[name]["position"] = command[2]

        bus = FakeBus()
        args = tool.parse_args(
            [
                "can3",
                "--yes",
                "--duration=2",
                "--max-speed-deg-s=100",
                "--runtime-velocity-limit-deg-s=100",
                "--frequency-hz=1",
                "--settle-seconds=0",
            ]
        )

        with (
            patch.object(tool, "initialize_bus", return_value=bus) as initialize,
            patch.object(tool.time, "sleep"),
        ):
            result = tool.execute(args)

        self.assertEqual(result, 0)
        initialize.assert_called_once_with("can3")
        self.assertFalse(bus.handshake)
        self.assertEqual(bus.enable_calls, 1)
        self.assertGreaterEqual(bus.disable_calls, 2)
        self.assertTrue(bus.commands)
        self.assertFalse(bus.connected)
        self.assertFalse(bus.disconnect_disable_torque)


if __name__ == "__main__":
    unittest.main()
