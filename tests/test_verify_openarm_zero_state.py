from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path


TOOL_PATH = Path(__file__).parents[1] / "tools" / "verify_openarm_zero_state.py"
SPEC = importlib.util.spec_from_file_location("verify_openarm_zero_state", TOOL_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"could not load verification tool from {TOOL_PATH}")
tool = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = tool
SPEC.loader.exec_module(tool)


class TestOpenArmZeroStateVerification(unittest.TestCase):
    def test_default_port_order_pairs_right_then_left(self) -> None:
        args = tool.parse_args([])

        self.assertEqual(args.ports, ["can0", "can2", "can1", "can3"])

    def test_joint_summary_passes_degree_thresholds(self) -> None:
        summary = tool.summarize_joint(
            "joint_1",
            [-0.5, 0.5],
            [-1.0, 1.0],
            [-0.2, 0.3],
            32.0,
            31.0,
            position_limit_deg=2.0,
            velocity_limit_deg_s=3.0,
        )

        self.assertAlmostEqual(summary.position_mean_deg, 0.0)
        self.assertAlmostEqual(summary.velocity_abs_max_deg_s, 1.0)
        self.assertAlmostEqual(summary.torque_abs_max_nm, 0.3)
        self.assertTrue(summary.response_seen)
        self.assertTrue(summary.passed)

    def test_joint_summary_fails_position_threshold(self) -> None:
        summary = tool.summarize_joint(
            "joint_6",
            [2.5, 2.7],
            [0.0, 0.0],
            [0.0, 0.0],
            30.0,
            30.0,
            position_limit_deg=2.0,
            velocity_limit_deg_s=3.0,
        )

        self.assertFalse(summary.position_passed)
        self.assertFalse(summary.passed)

    def test_zero_temperature_marks_missing_state_response(self) -> None:
        summary = tool.summarize_joint(
            "joint_7",
            [0.0],
            [0.0],
            [0.0],
            0.0,
            0.0,
            position_limit_deg=2.0,
            velocity_limit_deg_s=3.0,
        )

        self.assertFalse(summary.response_seen)
        self.assertFalse(summary.passed)


if __name__ == "__main__":
    unittest.main()
