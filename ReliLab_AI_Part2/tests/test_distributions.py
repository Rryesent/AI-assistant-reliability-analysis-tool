from __future__ import annotations

import math
import unittest

from engine.api import analyze
from engine.distributions import (
    exponential_reliability,
    weibull_reliability,
)


class DistributionTests(unittest.TestCase):
    def test_exponential_reference(self) -> None:
        self.assertAlmostEqual(exponential_reliability(0.002, 500.0), 0.36787944117144233, places=12)

    def test_weibull_reference(self) -> None:
        self.assertAlmostEqual(weibull_reliability(2.0, 1000.0, 500.0), 0.7788007830714049, places=12)

    def test_legacy_eta_field_is_accepted_as_theta_alias(self) -> None:
        canonical = analyze(
            {"model": "weibull", "beta": 2, "theta_h": 1000, "t_h": 500}
        )
        legacy = analyze(
            {"model": "weibull", "beta": 2, "eta_h": 1000, "t_h": 500}
        )
        self.assertEqual(canonical["status"], "ok")
        self.assertEqual(legacy["status"], "ok")
        self.assertEqual(canonical["result"]["R"], legacy["result"]["R"])
        self.assertNotIn("eta_h", legacy["result"])
        self.assertIn("theta_h", legacy["result"])

    def test_probability_boundaries_and_monotonicity(self) -> None:
        times = [0.0, 1.0, 10.0, 100.0, 1000.0]
        reliabilities = [weibull_reliability(1.7, 500.0, t) for t in times]
        self.assertEqual(reliabilities[0], 1.0)
        self.assertTrue(all(0.0 <= value <= 1.0 for value in reliabilities))
        self.assertTrue(all(left >= right for left, right in zip(reliabilities, reliabilities[1:])))

    def test_analysis_rejects_invalid_parameters(self) -> None:
        response = analyze({"model": "weibull", "beta": 0, "theta_h": 1000, "t_h": 500})
        self.assertEqual(response["status"], "invalid")
        self.assertEqual(response["result"]["reason"], "beta_must_be_positive")

    def test_analysis_requires_weibull_beta(self) -> None:
        response = analyze({"model": "weibull", "theta_h": 1000, "t_h": 500})
        self.assertEqual(response["status"], "needs_info")
        self.assertEqual(response["result"]["required"], ["beta"])

    def test_characteristic_life_is_distribution_independent_at_theta(self) -> None:
        for beta in (0.6, 1.0, 2.0, 5.0):
            response = analyze(
                {"model": "weibull", "beta": beta, "theta_h": 2500, "t_h": 2500}
            )
            self.assertEqual(response["status"], "ok")
            self.assertTrue(math.isclose(response["result"]["F"], 0.6321205588285577, rel_tol=0, abs_tol=1e-12))


if __name__ == "__main__":
    unittest.main()

