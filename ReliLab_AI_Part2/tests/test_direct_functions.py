from __future__ import annotations

import math
import unittest

from engine.distributions import (
    basic_reliability,
    failure_density,
    hazard_rate,
    reliability_from_hazard,
)
from engine.systems import failure_modes


class DirectFunctionTests(unittest.TestCase):
    def test_basic_relation(self) -> None:
        response = basic_reliability({"R": 0.8})
        self.assertAlmostEqual(response["result"]["F"], 0.2, places=15)
        self.assertEqual(response["result"]["R_percent"], 80.0)

    def test_exponential_density_and_hazard(self) -> None:
        density = failure_density(
            {"model": "exponential", "lambda_per_h": 0.002, "t_h": 500}
        )
        hazard = hazard_rate(
            {"model": "exponential", "lambda_per_h": 0.002, "t_h": 500}
        )
        self.assertAlmostEqual(density["result"]["density_per_h"], 0.002 * math.exp(-1), places=15)
        self.assertEqual(hazard["result"]["h_per_h"], 0.002)

    def test_reliability_from_hazard(self) -> None:
        response = reliability_from_hazard(lambda _t: 0.002, 500)
        self.assertAlmostEqual(response["result"]["R"], 0.36787944117144233, places=12)

    def test_failure_mode_rate_addition(self) -> None:
        response = failure_modes({"lambda_per_h": [0.001, 0.002], "t_h": 100})
        self.assertAlmostEqual(response["result"]["lambda_system_per_h"], 0.003, places=15)
        self.assertAlmostEqual(response["result"]["R"], math.exp(-0.3), places=15)


if __name__ == "__main__":
    unittest.main()

