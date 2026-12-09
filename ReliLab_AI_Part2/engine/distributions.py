"""Deterministic exponential and Weibull calculations."""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

from scipy.integrate import quad

from .response import EngineError, success
from .validation import (
    as_number,
    canonicalize_theta_aliases,
    finite_result,
    nonnegative,
    positive,
    probability,
    require_fields,
)


def exponential_reliability(lam: float, t: float) -> float:
    return math.exp(-lam * t)


def exponential_failure_probability(lam: float, t: float) -> float:
    return -math.expm1(-lam * t)


def exponential_density(lam: float, t: float) -> float:
    return lam * math.exp(-lam * t)


def weibull_reliability(beta: float, theta: float, t: float) -> float:
    if t == 0:
        return 1.0
    log_z = beta * (math.log(t) - math.log(theta))
    if log_z > 700:
        return 0.0
    return math.exp(-math.exp(log_z))


def weibull_failure_probability(beta: float, theta: float, t: float) -> float:
    return 1.0 - weibull_reliability(beta, theta, t)


def weibull_density(beta: float, theta: float, t: float) -> float:
    if t == 0:
        if beta < 1:
            return math.inf
        if beta == 1:
            return 1.0 / theta
        return 0.0
    return (
        (beta / theta)
        * math.exp((beta - 1.0) * (math.log(t) - math.log(theta)))
        * weibull_reliability(beta, theta, t)
    )


def weibull_hazard(beta: float, theta: float, t: float) -> float:
    if t == 0:
        if beta < 1:
            return math.inf
        if beta == 1:
            return 1.0 / theta
        return 0.0
    return (beta / theta) * math.exp((beta - 1.0) * (math.log(t) - math.log(theta)))


def weibull_mttf_value(beta: float, theta: float) -> float:
    return theta * math.gamma(1.0 + 1.0 / beta)


def weibull_life_value(beta: float, theta: float, reliability: float) -> float:
    return theta * (-math.log(reliability)) ** (1.0 / beta)


def b_life_value(
    beta: float | None,
    theta: float | None,
    *,
    failure_probability: float,
    reliability: float | None,
    lambda_per_h: float | None,
) -> float:
    if reliability is None:
        reliability = 1.0 - failure_probability
    if lambda_per_h is not None:
        return -math.log(reliability) / lambda_per_h
    if beta is None or theta is None:
        raise EngineError(
            "needs_info",
            "required_fields_missing",
            required=["beta", "theta_h"],
            formula_ids=["F006", "F011"],
        )
    return weibull_life_value(beta, theta, reliability)


def weibull_moments(
    params: dict[str, Any],
    *,
    trace_id: str | None = None,
) -> dict[str, Any]:
    params = canonicalize_theta_aliases(params)
    require_fields(params, ["beta", "theta_h"], reason="required_weibull_parameters_missing", formula_ids=["F010"])
    beta = positive(params["beta"], "beta", formula_ids=["F009", "F010"])
    theta = positive(params["theta_h"], "theta_h", reason="theta_must_be_positive", formula_ids=["F009", "F010"])
    mttf = weibull_mttf_value(beta, theta)
    variance = theta**2 * (
        math.gamma(1.0 + 2.0 / beta) - math.gamma(1.0 + 1.0 / beta) ** 2
    )
    mode = theta * (1.0 - 1.0 / beta) ** (1.0 / beta) if beta > 1 else 0.0
    return success(
        {
            "beta": beta,
            "theta_h": theta,
            "MTTF_h": mttf,
            "standard_deviation_h": math.sqrt(variance),
            "variance_h2": variance,
            "mode_h": mode,
        },
        assumptions=["Weibull distribution", "independent and identically distributed observations"],
        checks={"parameters_positive": True, "metrics_finite": math.isfinite(mttf)},
        formula_ids=["F010"],
        trace_id=trace_id,
    )


def weibull_life_at_reliability_value(beta: float, theta: float, reliability: float) -> float:
    return theta * (-math.log(reliability)) ** (1.0 / beta)


def weibull_life_at_reliability(
    params: dict[str, Any],
    *,
    trace_id: str | None = None,
) -> dict[str, Any]:
    params = canonicalize_theta_aliases(params)
    require_fields(
        params,
        ["beta", "theta_h"],
        reason="required_weibull_parameters_missing",
        formula_ids=["F011"],
    )
    beta = positive(params["beta"], "beta", formula_ids=["F009", "F011"])
    theta = positive(params["theta_h"], "theta_h", reason="theta_must_be_positive", formula_ids=["F009", "F011"])

    if "target_R" in params:
        target_r = probability(
            params["target_R"],
            "target_R",
            allow_zero=False,
            allow_one=False,
            formula_ids=["F011"],
        )
        life = weibull_life_at_reliability_value(beta, theta, target_r)
        result = {"t_h": life, "target_R": target_r, "target_failure_prob": 1.0 - target_r}
        warnings: list[str] = []
    elif "target_failure_prob" in params:
        failure_probability = probability(
            params["target_failure_prob"],
            "target_failure_prob",
            allow_zero=False,
            allow_one=False,
            formula_ids=["F006", "F011"],
        )
        life = weibull_life_at_reliability_value(beta, theta, 1.0 - failure_probability)
        result = {
            "B10_h" if abs(failure_probability - 0.1) < 1e-15 else "B_life_h": life,
            "t_h": life,
            "target_failure_prob": failure_probability,
            "target_R": 1.0 - failure_probability,
        }
        warnings = []
    else:
        target_r = 0.9
        life = weibull_life_at_reliability_value(beta, theta, target_r)
        result = {"B10_h": life, "t_h": life, "target_R": target_r, "target_failure_prob": 0.1}
        warnings = []

    return success(
        result,
        warnings=warnings,
        assumptions=["Weibull distribution", "target reliability is strictly between 0 and 1"],
        checks={"life_nonnegative": life >= 0, "result_in_range": True},
        formula_ids=["F006", "F011"],
        trace_id=trace_id,
    )


def weibull_shape_diagnostic(
    params: dict[str, Any],
    *,
    trace_id: str | None = None,
) -> dict[str, Any]:
    require_fields(params, ["beta"], formula_ids=["F012"])
    beta = positive(params["beta"], "beta", formula_ids=["F009", "F012"])
    if beta < 1:
        pattern = "decreasing"
        interpretation = "DFR"
    elif math.isclose(beta, 1.0, rel_tol=1e-12, abs_tol=1e-12):
        pattern = "constant"
        interpretation = "CFR"
    else:
        pattern = "increasing"
        interpretation = "IFR"
    notes = []
    if abs(beta - 2.0) <= 0.05:
        notes.append("beta_near_2_linear_hazard")
    if abs(beta - 3.44) <= 0.05:
        notes.append("beta_near_3_44_approximately_normal")
    return success(
        {
            "beta": beta,
            "failure_rate_pattern": pattern,
            "interpretation": interpretation,
            "notes": notes,
        },
        assumptions=["shape parameter is diagnostic evidence, not proof of a physical failure mechanism"],
        formula_ids=["F012"],
        trace_id=trace_id,
    )


def exponential_life_measures(
    params: dict[str, Any],
    *,
    trace_id: str | None = None,
) -> dict[str, Any]:
    require_fields(params, ["lambda_per_h"], reason="required_lambda_missing", formula_ids=["F008"])
    lam = positive(
        params["lambda_per_h"],
        "lambda_per_h",
        reason="lambda_must_be_positive",
        formula_ids=["F007", "F008"],
    )
    mttf = 1.0 / lam
    median = math.log(2.0) / lam
    b10 = math.log(10.0 / 9.0) / lam
    result: dict[str, Any] = {
        "lambda_per_h": lam,
        "MTTF_h": mttf,
        "median_life_h": median,
        "B10_h": b10,
    }
    if "target_R" in params:
        target_r = probability(
            params["target_R"],
            "target_R",
            allow_zero=False,
            allow_one=False,
            formula_ids=["F008"],
        )
        result["t_h"] = -math.log(target_r) / lam
        result["target_R"] = target_r
    return success(
        result,
        assumptions=["exponential distribution", "constant failure rate", "memoryless life"],
        checks={"lambda_positive": True, "probabilities_in_range": True},
        formula_ids=["F007", "F008"],
        trace_id=trace_id,
    )


def exponential_model(
    params: dict[str, Any],
    *,
    trace_id: str | None = None,
) -> dict[str, Any]:
    if "lambda_per_h" not in params and "lambda" in params:
        params = {**params, "lambda_per_h": params["lambda"]}
    require_fields(params, ["lambda_per_h"], reason="required_lambda_missing", formula_ids=["F007"])
    lam = positive(
        params["lambda_per_h"],
        "lambda_per_h",
        reason="lambda_must_be_positive",
        formula_ids=["F007"],
    )

    result = exponential_life_measures({**params, "lambda_per_h": lam}, trace_id=trace_id)["result"]
    warnings: list[str] = []
    checks = {"input_valid": True, "result_in_range": True}

    if "t_days" in params:
        days = nonnegative(params["t_days"], "t_days", formula_ids=["F007", "F024"])
        t = days * 24.0
        result["t_h"] = t
    elif "t_h" in params:
        t = nonnegative(params["t_h"], "t_h", reason="time_must_be_nonnegative", formula_ids=["F007"])
        result["t_h"] = t
    else:
        t = None

    if t is not None:
        result["R"] = exponential_reliability(lam, t)
        result["F"] = exponential_failure_probability(lam, t)
        result["h_per_h"] = lam
        checks["result_in_range"] = 0.0 <= result["R"] <= 1.0

    if "target_R" in params:
        target_r = probability(
            params["target_R"],
            "target_R",
            allow_zero=False,
            allow_one=False,
            formula_ids=["F008"],
        )
        result["target_R"] = target_r
        result["design_life_h"] = -math.log(target_r) / lam
        result.setdefault("t_h", result["design_life_h"])

    if "annual_failure_prob" in params:
        probability(params["annual_failure_prob"], "annual_failure_prob", formula_ids=["F007"])
        years = positive(params["years"], "years", formula_ids=["F007"])
        annual_r = 1.0 - float(params["annual_failure_prob"])
        result["R_annual"] = annual_r
        result["R_2y" if years == 2 else "R_at_years"] = annual_r**years

    if abs(lam * 1.0) > 0:
        result["MTTF_h"] = finite_result(1.0 / lam)

    return success(
        result,
        assumptions=["exponential distribution", "constant failure rate", "time in hours"],
        warnings=warnings,
        checks=checks,
        formula_ids=["F001", "F003", "F005", "F007", "F008", "F024"],
        trace_id=trace_id,
    )


def weibull_model(
    params: dict[str, Any],
    *,
    trace_id: str | None = None,
) -> dict[str, Any]:
    params = canonicalize_theta_aliases(params)
    # Validate supplied parameters before asking for a mission time. This preserves
    # the contract for malformed inputs such as beta=0 without t.
    if "beta" in params:
        beta = positive(params["beta"], "beta", formula_ids=["F009"])
    else:
        beta = None
    if "theta_h" not in params and "theta" in params:
        params = {**params, "theta_h": params["theta"]}
    theta = None
    if "theta_h" in params:
        theta = positive(
            params["theta_h"],
            "theta_h",
            reason="theta_must_be_positive",
            formula_ids=["F009"],
        )

    if beta is None:
        raise EngineError(
            "needs_info",
            "required_fields_missing",
            required=["beta"],
            message="Weibull calculations require beta",
            formula_ids=["F009"],
        )
    if theta is None:
        raise EngineError(
            "needs_info",
            "required_fields_missing",
            required=["theta_h"],
            message="Weibull calculations require theta_h",
            formula_ids=["F009"],
        )

    assert beta is not None and theta is not None
    result: dict[str, Any] = {"beta": beta, "theta_h": theta}
    warnings: list[str] = []
    checks: dict[str, Any] = {"parameters_positive": True}

    if "t_h" in params:
        t = nonnegative(
            params["t_h"],
            "t_h",
            reason="time_must_be_nonnegative",
            formula_ids=["F009"],
        )
        result["t_h"] = t
        result["R"] = weibull_reliability(beta, theta, t)
        result["F"] = weibull_failure_probability(beta, theta, t)
        h = weibull_hazard(beta, theta, t)
        if math.isfinite(h):
            result["h_per_h"] = h
        else:
            warnings.append("hazard_rate_is_infinite_at_zero_for_beta_less_than_1")
        checks["probability_in_range"] = 0.0 <= result["R"] <= 1.0
    elif "target_R" in params or "target_failure_prob" in params:
        life_response = weibull_life_at_reliability({**params, "beta": beta, "theta_h": theta})
        result.update(life_response["result"])
    elif beta == 1:
        result["lambda_per_h"] = 1.0 / theta
        warnings.append("beta_equal_1_weibull_reduces_to_exponential")

    result.update(weibull_moments({"beta": beta, "theta_h": theta})["result"])
    if "B10_h" not in result:
        result["B10_h"] = weibull_life_value(beta, theta, 0.9)

    return success(
        result,
        assumptions=["Weibull distribution", "beta>0", "theta>0", "time in hours"],
        warnings=warnings,
        checks=checks,
        formula_ids=["F003", "F005", "F006", "F009", "F010", "F011"],
        trace_id=trace_id,
    )


def basic_reliability(
    params: dict[str, Any],
    *,
    trace_id: str | None = None,
) -> dict[str, Any]:
    if "R" in params:
        r = probability(params["R"], "R", formula_ids=["F001"])
        return success(
            {"R": r, "F": 1.0 - r, "R_percent": 100.0 * r},
            assumptions=["same population and same time point"],
            formula_ids=["F001"],
            trace_id=trace_id,
        )
    if "F" in params:
        f = probability(
            params["F"],
            "F",
            reason="failure_probability_must_be_between_0_and_1",
            formula_ids=["F001"],
        )
        return success(
            {"F": f, "R": 1.0 - f},
            assumptions=["same population and same time point"],
            formula_ids=["F001"],
            trace_id=trace_id,
        )
    raise EngineError(
        "needs_info",
        "required_fields_missing",
        required=["R_or_F"],
        formula_ids=["F001"],
    )


def failure_density(
    params: dict[str, Any],
    *,
    trace_id: str | None = None,
) -> dict[str, Any]:
    response = reliability_curve_value(params, "density")
    response["formula_ids"] = ["F002", "F007", "F009"]
    response["trace_id"] = trace_id or response["trace_id"]
    return response


def hazard_rate(
    params: dict[str, Any],
    *,
    trace_id: str | None = None,
) -> dict[str, Any]:
    response = reliability_curve_value(params, "hazard")
    response["formula_ids"] = ["F003", "F007", "F009"]
    response["trace_id"] = trace_id or response["trace_id"]
    return response


def reliability_curve_value(params: dict[str, Any], value_name: str) -> dict[str, Any]:
    params = canonicalize_theta_aliases(params)
    model = params.get("model")
    if model not in {"exponential", "weibull"}:
        if "lambda_per_h" in params:
            model = "exponential"
        elif "beta" in params and "theta_h" in params:
            model = "weibull"
        else:
            raise EngineError(
                "needs_info",
                "required_fields_missing",
                required=["model", "distribution_parameters"],
                formula_ids=["F002", "F003"],
            )
    if "t_h" not in params:
        raise EngineError(
            "needs_info",
            "required_fields_missing",
            required=["t_h"],
            formula_ids=["F002", "F003"],
        )
    t = nonnegative(params["t_h"], "t_h", formula_ids=["F002", "F003"])
    if model == "exponential":
        lam = positive(
            params.get("lambda_per_h"),
            "lambda_per_h",
            reason="lambda_must_be_positive",
            formula_ids=["F007"],
        )
        value = exponential_density(lam, t) if value_name == "density" else lam
        key = "density_per_h" if value_name == "density" else "h_per_h"
    else:
        beta = positive(params.get("beta"), "beta", formula_ids=["F009"])
        theta = positive(params.get("theta_h"), "theta_h", reason="theta_must_be_positive", formula_ids=["F009"])
        raw_value = weibull_density(beta, theta, t) if value_name == "density" else weibull_hazard(beta, theta, t)
        value = raw_value
        key = "density_per_h" if value_name == "density" else "h_per_h"
    if not math.isfinite(value):
        raise EngineError("unavailable", f"{value_name}_not_finite_at_requested_time")
    return success({key: value, "t_h": t}, formula_ids=["F002", "F003"], trace_id=None)


def reliability_from_hazard(
    hazard_function: Callable[[float], float],
    t: float,
    *,
    trace_id: str | None = None,
) -> dict[str, Any]:
    """Numerically integrate a user-supplied, already-validated hazard model."""

    t_value = nonnegative(t, "t", formula_ids=["F004"])
    integral, error = quad(hazard_function, 0.0, t_value)
    reliability = math.exp(-integral)
    return success(
        {"R": reliability, "cumulative_hazard": integral, "integration_error": error},
        assumptions=["hazard function is integrable on [0,t]"],
        formula_ids=["F004"],
        trace_id=trace_id,
    )


def mttf_from_reliability(
    reliability_function: Callable[[float], float],
    *,
    trace_id: str | None = None,
) -> dict[str, Any]:
    mttf, error = quad(reliability_function, 0.0, math.inf)
    return success(
        {"MTTF": mttf, "integration_error": error},
        assumptions=["reliability function is integrable on [0,infinity)"],
        formula_ids=["F005"],
        trace_id=trace_id,
    )


def b_life(
    distribution: str,
    params: dict[str, Any],
    *,
    target_failure_prob: float = 0.1,
    trace_id: str | None = None,
) -> dict[str, Any]:
    params = canonicalize_theta_aliases(params)
    failure_probability = probability(
        target_failure_prob,
        "target_failure_prob",
        allow_zero=False,
        allow_one=False,
        formula_ids=["F006"],
    )
    target_r = 1.0 - failure_probability
    if distribution == "weibull":
        beta = positive(params.get("beta"), "beta", formula_ids=["F009"])
        theta = positive(params.get("theta_h"), "theta_h", reason="theta_must_be_positive", formula_ids=["F009"])
        life = weibull_life_value(beta, theta, target_r)
    elif distribution == "exponential":
        lam = positive(
            params.get("lambda_per_h"),
            "lambda_per_h",
            reason="lambda_must_be_positive",
            formula_ids=["F007"],
        )
        life = -math.log(target_r) / lam
    else:
        raise EngineError("invalid", "unsupported_distribution", field_name="distribution", invalid_value=distribution)
    return success(
        {
            "B_life": life,
            "t_h": life,
            "target_failure_prob": failure_probability,
            "target_R": target_r,
        },
        formula_ids=["F006"],
        trace_id=trace_id,
    )

