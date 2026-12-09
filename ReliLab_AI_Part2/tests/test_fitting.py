from __future__ import annotations

import unittest

from engine.api import analyze
from engine.fitting import kaplan_meier


class FittingTests(unittest.TestCase):
    def test_complete_weibull_mle(self) -> None:
        response = analyze(
            {
                "data_h": [120, 180, 250, 310, 420],
                "events": [1, 1, 1, 1, 1],
            }
        )
        self.assertEqual(response["status"], "ok")
        self.assertLess(
            abs(response["result"]["beta"] - 2.699790977835549) / 2.699790977835549,
            1e-6,
        )
        self.assertLess(
            abs(response["result"]["theta_h"] - 288.9981066487185) / 288.9981066487185,
            1e-6,
        )

    def test_censored_weibull_mle(self) -> None:
        response = analyze(
            {
                "times_h": [80, 120, 160, 220, 300, 360, 450, 520],
                "events": [1, 0, 1, 1, 0, 1, 0, 0],
            }
        )
        self.assertEqual(response["status"], "ok")
        self.assertLess(
            abs(response["result"]["beta"] - 1.4541529252706802) / 1.4541529252706802,
            1e-6,
        )
        self.assertLess(
            abs(response["result"]["theta_h"] - 474.0352478241031) / 474.0352478241031,
            1e-6,
        )
        self.assertEqual(response["result"]["right_censored"], 4)

    def test_all_censored_is_unavailable(self) -> None:
        response = analyze({"times_h": [100, 200, 300], "events": [0, 0, 0]})
        self.assertEqual(response["status"], "unavailable")
        self.assertEqual(
            response["result"]["reason"],
            "no_observed_events_weibull_parameters_not_identifiable",
        )

    def test_missing_event_does_not_default_to_failure(self) -> None:
        response = analyze({"times_h": [100, 200, 300]})
        self.assertEqual(response["status"], "needs_info")
        self.assertEqual(response["result"]["required"], ["event"])

    def test_invalid_zero_failure_time(self) -> None:
        response = analyze({"times_h": [0, 100, 200], "events": [1, 1, 1]})
        self.assertEqual(response["status"], "invalid")
        self.assertEqual(response["result"]["reason"], "failure_time_must_be_positive")

    def test_invalid_event_code(self) -> None:
        response = analyze({"times_h": [100, 200, 300], "events": [1, 0, 2]})
        self.assertEqual(response["status"], "invalid")
        self.assertEqual(response["result"]["reason"], "event_must_be_0_or_1")

    def test_kaplan_meier_preserves_censored_observations(self) -> None:
        response = kaplan_meier(
            {"times_h": [100, 200, 300, 400], "events": [1, 0, 1, 0]}
        )
        self.assertEqual(response["status"], "ok")
        self.assertEqual(response["result"]["right_censored"], 2)
        self.assertEqual(len(response["result"]["times_h"]), len(response["result"]["R_hat"]))


if __name__ == "__main__":
    unittest.main()

