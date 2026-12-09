from __future__ import annotations

import unittest

from engine.api import analyze
from engine.systems import failure_modes, system_cut_path_bounds


class SystemTests(unittest.TestCase):
    def test_series(self) -> None:
        response = analyze({"structure": "series", "R": [0.99, 0.98, 0.97]})
        self.assertEqual(response["status"], "ok")
        self.assertAlmostEqual(response["result"]["R_system"], 0.941094, places=12)

    def test_nested_legacy_eta_components_remain_compatible(self) -> None:
        legacy = analyze(
            {
                "structure": "series",
                "components": [
                    {"beta": 1.5, "eta_h": 500},
                    {"beta": 2, "eta_h": 800},
                ],
                "t_h": 100,
            }
        )
        canonical = analyze(
            {
                "structure": "series",
                "components": [
                    {"beta": 1.5, "theta_h": 500},
                    {"beta": 2, "theta_h": 800},
                ],
                "t_h": 100,
            }
        )
        self.assertEqual(legacy["status"], "ok")
        self.assertEqual(legacy["result"]["R_system"], canonical["result"]["R_system"])

    def test_parallel(self) -> None:
        response = analyze({"structure": "parallel", "R": [0.9, 0.9]})
        self.assertEqual(response["status"], "ok")
        self.assertAlmostEqual(response["result"]["R_system"], 0.99, places=12)

    def test_mixed_structure(self) -> None:
        response = analyze(
            {
                "structure": "A-(B||C)-D",
                "R": {"A": 0.99, "B": 0.9, "C": 0.9, "D": 0.98},
            }
        )
        self.assertAlmostEqual(response["result"]["R_system"], 0.960498, places=12)

    def test_nested_mixed_structure(self) -> None:
        response = analyze(
            {
                "structure": {
                    "type": "series",
                    "children": [
                        "A",
                        {"type": "parallel", "children": ["B", "C"]},
                        "D",
                    ],
                },
                "R": {"A": 0.99, "B": 0.9, "C": 0.9, "D": 0.98},
            }
        )
        self.assertAlmostEqual(response["result"]["R_system"], 0.960498, places=12)

    def test_k_out_of_n(self) -> None:
        response = analyze({"structure": "2-out-of-3", "R": 0.9})
        self.assertAlmostEqual(response["result"]["R_system"], 0.972, places=12)

    def test_low_and_high_level_redundancy(self) -> None:
        response = analyze(
            {"components": [0.8, 0.9, 0.85], "redundancy": "low vs high"}
        )
        self.assertAlmostEqual(response["result"]["R_low"], 0.929016, places=12)
        self.assertAlmostEqual(response["result"]["R_high"], 0.849456, places=12)
        self.assertEqual(response["result"]["higher"], "low-level")

    def test_bridge(self) -> None:
        response = analyze(
            {
                "structure": "bridge",
                "R1": 0.9,
                "R2": 0.9,
                "R3": 0.8,
                "R4": 0.95,
                "R5": 0.95,
            }
        )
        self.assertAlmostEqual(response["result"]["R_system"], 0.9858, places=4)

    def test_common_cause_requires_model(self) -> None:
        response = analyze({"structure": "parallel", "common_cause": True})
        self.assertEqual(response["status"], "needs_info")
        self.assertIn("common_cause_model_or_joint_failure_probability", response["result"]["required"])

    def test_failure_mode_synthesis(self) -> None:
        response = failure_modes({"R": [0.9, 0.8]})
        self.assertAlmostEqual(response["result"]["R"], 0.72, places=12)

    def test_cut_path_bounds(self) -> None:
        response = system_cut_path_bounds(
            {
                "R": {"A": 0.9, "B": 0.8},
                "cuts": [["A", "B"]],
                "paths": [["A"], ["B"]],
            }
        )
        self.assertEqual(response["status"], "ok")
        self.assertLessEqual(response["result"]["R_lower_bound"], response["result"]["R_upper_bound"])


if __name__ == "__main__":
    unittest.main()

