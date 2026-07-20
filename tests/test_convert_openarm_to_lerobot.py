from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np


CONVERTER_PATH = Path(__file__).parents[1] / "tools" / "convert_openarm_to_lerobot.py"
REPO_ROOT = CONVERTER_PATH.parents[1]
SPEC = importlib.util.spec_from_file_location(
    "convert_openarm_to_lerobot", CONVERTER_PATH
)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"could not load converter module from {CONVERTER_PATH}")
converter = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(converter)


class TestLeRobotFeatureContract(unittest.TestCase):
    def test_default_robot_type_matches_bimanual_deployment_class(self) -> None:
        args = converter.parse_args(["/tmp/openarm_dataset"])

        self.assertEqual(args.robot_type, "bi_openarm_follower")
        self.assertEqual(args.source_contract_policy, "error")
        self.assertEqual(args.limit_policy, "warn")

    def test_position_feature_names_match_bimanual_openarm_runtime(self) -> None:
        expected = [
            *(f"left_joint_{index}.pos" for index in range(1, 8)),
            "left_gripper.pos",
            *(f"right_joint_{index}.pos" for index in range(1, 8)),
            "right_gripper.pos",
        ]

        self.assertEqual(converter._feature_names("pos"), expected)
        features = converter._build_features(
            {}, use_videos=False, include_dynamics=True
        )
        self.assertEqual(features[converter.OBS_STATE]["names"], expected)
        self.assertEqual(features[converter.ACTION]["names"], expected)

    def test_position_and_velocity_vectors_are_left_first_degrees(self) -> None:
        left_radians = np.arange(8, dtype=np.float32) * 0.1
        right_radians = -(np.arange(8, dtype=np.float32) + 1) * 0.1

        actual = converter._angular_vector_to_lerobot(left_radians, right_radians)
        expected = np.rad2deg(np.concatenate([left_radians, right_radians])).astype(
            np.float32
        )

        np.testing.assert_allclose(actual, expected, rtol=1e-6, atol=1e-6)
        self.assertEqual(actual.dtype, np.float32)
        np.testing.assert_allclose(
            actual[:8], np.rad2deg(left_radians), rtol=1e-6, atol=1e-6
        )
        np.testing.assert_allclose(
            actual[8:], np.rad2deg(right_radians), rtol=1e-6, atol=1e-6
        )

    def test_torque_vector_is_reordered_without_unit_conversion(self) -> None:
        left_torque = np.arange(8, dtype=np.float32)
        right_torque = np.arange(8, 16, dtype=np.float32)

        actual = converter._concat_left_right(left_torque, right_torque)

        np.testing.assert_array_equal(
            actual, np.concatenate([left_torque, right_torque])
        )

    def test_vectors_must_contain_all_seven_joints_and_gripper(self) -> None:
        with self.assertRaisesRegex(ValueError, "expected one 8-value vector per arm"):
            converter._angular_vector_to_lerobot(np.zeros(7), np.zeros(8))

    def test_dynamic_feature_names_use_their_physical_attributes(self) -> None:
        features = converter._build_features(
            {}, use_videos=False, include_dynamics=True
        )

        self.assertEqual(
            features["observation.velocity"]["names"][0], "left_joint_1.vel"
        )
        self.assertEqual(
            features["observation.velocity"]["names"][-1], "right_gripper.vel"
        )
        self.assertEqual(
            features["observation.torque"]["names"][0], "left_joint_1.torque"
        )
        self.assertEqual(
            features["observation.torque"]["names"][-1], "right_gripper.torque"
        )

    def test_manifest_records_the_output_coordinate_contract(self) -> None:
        args = SimpleNamespace(
            fps=30,
            camera_names="front,wrist1",
            camera_name="unused",
            episode_outcome="success",
            no_videos=False,
            no_dynamics=False,
            max_nearest_dt_ms=50.0,
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            output_root = Path(temp_dir)
            converter._write_conversion_manifest(output_root, output_root, args, {})
            manifest = json.loads(
                (output_root / "openarm_conversion.json").read_text(encoding="utf-8")
            )

        contract = manifest["feature_contract"]
        self.assertEqual(contract["arm_order"], ["left", "right"])
        self.assertEqual(contract["source_position_unit"], "radian")
        self.assertEqual(contract["position_unit"], "degree")
        self.assertEqual(contract["source_velocity_unit"], "radian_per_second")
        self.assertEqual(contract["velocity_unit"], "degree_per_second")
        self.assertEqual(contract["torque_unit"], "newton_meter")
        self.assertEqual(contract["coordinate_frame"], "openarm_v1_motor_zero")
        self.assertEqual(contract["hardware_version"], "1.1")
        self.assertEqual(
            manifest["joint_limit_contract"]["physical"]["right"]["joint_6"],
            [-45.0, 45.0],
        )
        self.assertEqual(
            manifest["joint_limit_contract"]["deployment_safe"]["right"]["joint_6"],
            [-45.0, 45.0],
        )

    def test_source_metadata_must_declare_v1_motor_zero_contract(self) -> None:
        metadata = {
            "equipment": {
                "embodiments": {
                    "arms": dict(converter.EXPECTED_SOURCE_ARM_CONTRACT),
                }
            }
        }

        contract = converter._validate_source_contract(metadata, "error")

        self.assertEqual(contract["status"], "matched")
        metadata["equipment"]["embodiments"]["arms"]["coordinate_frame"] = "unknown"
        with self.assertRaisesRegex(RuntimeError, "coordinate contract mismatch"):
            converter._validate_source_contract(metadata, "error")

    def test_collection_metadata_templates_declare_the_same_contract(self) -> None:
        for name in ("metadata.yaml", "metadata_d435.yaml", "metadata_no_camera.yaml"):
            metadata = converter.yaml.safe_load(
                (REPO_ROOT / name).read_text(encoding="utf-8")
            )
            with self.subTest(name=name):
                contract = converter._validate_source_contract(metadata, "error")
                self.assertEqual(contract["status"], "matched")

    def test_limit_audit_reports_physical_and_deployment_excess_without_clipping(
        self,
    ) -> None:
        audit = converter.PositionLimitAudit(tolerance_deg=0.5)
        right = np.zeros((2, 8), dtype=np.float32)
        right[1, 5] = -46.0

        audit.update_arm(converter.ACTION, "right", right)
        result = audit.to_dict()["signals"][converter.ACTION]

        physical = result["physical"]
        deployment = result["deployment_safe"]
        self.assertEqual(physical["violation_count"], 1)
        self.assertEqual(deployment["violation_count"], 1)
        self.assertEqual(
            physical["violations"]["right_joint_6.pos"]["max_excess_deg"],
            1.0,
        )
        np.testing.assert_array_equal(right[1], np.array([0, 0, 0, 0, 0, -46, 0, 0]))
        with self.assertRaisesRegex(RuntimeError, "Values were not clipped"):
            converter._apply_limit_policy(audit, "error")


if __name__ == "__main__":
    unittest.main()
