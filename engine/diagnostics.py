"""Chart-ready data and model diagnostics."""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from .distributions import (
    exponential_failure_probability,
    exponential_reliability,
    weibull_failure_probability,
    weibull_hazard,
    weibull_reliability,
)
from .fitting import kaplan_meier
from .response import EngineError, success
from .validation import canonicalize_theta_aliases, nonnegative, positive


def generate_curve_data(
    params: dict[str, Any],
    *,
    trace_id: str | None = None,
) -> dict[str, Any]:
    params = canonicalize_theta_aliases(params)
    model = params.get("model")
    points = int(params.get("points", 101))
    if points < 3 or points > 5000:
        raise EngineError(
            "invalid",
            "points_must_be_between_3_and_5000",
            field_name="points",
            invalid_value=points,
        )
    if model not in {"exponential", "weibull"}:
        raise EngineError(
            "needs_info",
            "required_fields_missing",
            required=["model"],
        )

    t_max = nonnegative(params.get("t_max_h"), "t_max_h", formula_ids=["F007", "F009"])
    if t_max == 0:
        raise EngineError("invalid", "t_max_h_must_be_positive", field_name="t_max_h", invalid_value=0)
    x = np.linspace(0.0, t_max, points)
    if model == "exponential":
        lam = positive(
            params.get("lambda_per_h"),
            "lambda_per_h",
            reason="lambda_must_be_positive",
            formula_ids=["F007"],
        )
        reliability = [exponential_reliability(lam, float(t)) for t in x]
        failure = [exponential_failure_probability(lam, float(t)) for t in x]
        hazard = [lam for _ in x]
    else:
        beta = positive(params.get("beta"), "beta", formula_ids=["F009"])
        theta = positive(
            params.get("theta_h"),
            "theta_h",
            reason="theta_must_be_positive",
            formula_ids=["F009"],
        )
        reliability = [weibull_reliability(beta, theta, float(t)) for t in x]
        failure = [weibull_failure_probability(beta, theta, float(t)) for t in x]
        hazard = [
            weibull_hazard(beta, theta, float(t))
            if t > 0 or beta >= 1
            else None
            for t in x
        ]

    chart_data = {
        "x": [float(value) for value in x],
        "x_label": "Time (h)",
        "series": [
            {"name": "Reliability R(t)", "y": reliability, "y_label": "Probability"},
            {"name": "Failure probability F(t)", "y": failure, "y_label": "Probability"},
            {"name": "Hazard h(t)", "y": hazard, "y_label": "1/h"},
        ],
    }
    return success(
        {"model": model, "point_count": points, "t_max_h": t_max},
        assumptions=["curves use the supplied parameters without refitting"],
        checks={"reliabilities_in_range": all(0.0 <= value <= 1.0 for value in reliability)},
        formula_ids=["F007", "F009"],
        trace_id=trace_id,
    ) | {"chart_data": chart_data}


def weibull_probability_plot(
    params: dict[str, Any],
    *,
    trace_id: str | None = None,
) -> dict[str, Any]:
    km = kaplan_meier(params)
    if km["status"] != "ok":
        return km

    x_points: list[float] = []
    y_points: list[float] = []
    survival_points: list[float] = []
    for t, survival in zip(km["result"]["times_h"], km["result"]["R_hat"], strict=True):
        if t <= 0 or not (0.0 < survival < 1.0):
            continue
        x_points.append(math.log(t))
        y_points.append(math.log(-math.log(survival)))
        survival_points.append(survival)

    if len(x_points) < 2:
        raise EngineError(
            "unavailable",
            "insufficient_distinct_failure_times_for_probability_plot",
            formula_ids=["F013", "F015"],
        )

    slope, intercept = np.polyfit(np.asarray(x_points), np.asarray(y_points), 1)
    beta_plot = float(slope)
    theta_plot = math.exp(-float(intercept) / beta_plot) if beta_plot > 0 else None
    chart_data = {
        "x": x_points,
        "x_label": "ln(time in h)",
        "series": [
            {"name": "Kaplan-Meier transformed points", "y": y_points},
            {
                "name": "Weibull linear reference",
                "x": [min(x_points), max(x_points)],
                "y": [
                    float(slope * min(x_points) + intercept),
                    float(slope * max(x_points) + intercept),
                ],
            },
        ],
        "y_label": "ln(-ln R(t))",
        "method": "Kaplan-Meier reliability transformed to the Weibull probability-plot coordinates",
    }
    return success(
        {
            "probability_plot_slope_beta": beta_plot,
            "probability_plot_intercept": float(intercept),
            "probability_plot_theta_h": theta_plot,
            "source_survival": survival_points,
        },
        assumptions=["non-informative right censoring", "Kaplan-Meier is used before linearisation"],
        formula_ids=["F013", "F015"],
        trace_id=trace_id,
    ) | {"chart_data": chart_data}


def fitted_weibull_chart_data(
    fit_result: dict[str, Any],
    *,
    points: int = 201,
) -> dict[str, Any]:
    beta = float(fit_result["beta"])
    theta = float(fit_result["theta_h"])
    maximum_hint = float(fit_result.get("maximum_observed_time_h", theta * 2.0))
    t_max = max(maximum_hint, theta * 1.25)
    return generate_curve_data(
        {
            "model": "weibull",
            "beta": beta,
            "theta_h": theta,
            "t_max_h": t_max,
            "points": points,
        }
    )["chart_data"]

