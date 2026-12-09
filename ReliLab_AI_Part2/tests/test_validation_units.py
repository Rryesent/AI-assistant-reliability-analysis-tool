from __future__ import annotations

import unittest

from engine.api import analyze
from engine.units import convert_duration, convert_failure_rate


class ValidationAndUnitTests(unittest.TestCase):
    def test_missing_model_is_needs_info(self) -> None:
        response = analyze({"t_h": 1000})
        self.assertEqual(response["status"], "needs_info")
        self.assertIn("lifetime_model_or_data", response["result"]["required"])

    def test_negative_time_is_invalid(self) -> None:
        response = analyze({"t_h": -100})
        self.assertEqual(response["status"], "invalid")
        self.assertEqual(response["result"]["reason"], "time_must_be_nonnegative")

    def test_reliability_out_of_range(self) -> None:
        response = analyze({"R": 1.5})
        self.assertEqual(response["status"], "invalid")
        self.assertEqual(response["result"]["reason"], "reliability_must_be_between_0_and_1")

    def test_day_to_hour_conversion(self) -> None:
        self.assertEqual(convert_duration(30, "day", "h"), 720)
        response = analyze({"lambda_per_h": 0.0002, "t_days": 30})
        self.assertEqual(response["result"]["t_h"], 720)
        self.assertAlmostEqual(response["result"]["R"], 0.865887748059205, places=12)

    def test_failure_rate_unit_conversion_is_inverse(self) -> None:
        self.assertAlmostEqual(convert_failure_rate(0.0002, "per_h", "per_day"), 0.0048, places=15)

    def test_per_1000_hours_rate(self) -> None:
        response = analyze({"failures": 2, "per_hours": 1000})
        self.assertEqual(response["result"]["lambda_per_h"], 0.002)

    def test_b10_is_not_mean_life(self) -> None:
        response = analyze({"model": "weibull", "beta": 2, "theta_h": 1000, "target_failure_prob": 0.1})
        self.assertAlmostEqual(response["result"]["B10_h"], 324.59284597450124, places=8)
        self.assertNotEqual(response["result"]["B10_h"], response["result"]["MTTF_h"])


if __name__ == "__main__":
    unittest.main()

