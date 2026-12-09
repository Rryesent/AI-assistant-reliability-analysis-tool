from __future__ import annotations

import unittest

from engine.diagnostics import generate_curve_data


class DiagnosticsTests(unittest.TestCase):
    def test_curve_data_is_chart_ready(self) -> None:
        response = generate_curve_data(
            {
                "model": "weibull",
                "beta": 2,
                "theta_h": 1000,
                "t_max_h": 2000,
                "points": 101,
            }
        )
        self.assertEqual(response["status"], "ok")
        self.assertEqual(len(response["chart_data"]["x"]), 101)
        self.assertEqual(len(response["chart_data"]["series"]), 3)
        reliability = response["chart_data"]["series"][0]["y"]
        self.assertEqual(reliability[0], 1.0)
        self.assertTrue(all(0.0 <= value <= 1.0 for value in reliability))


if __name__ == "__main__":
    unittest.main()

