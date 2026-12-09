"""Life-data fitting for right-censored observations."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np
from scipy.optimize import minimize

from .response import EngineError, success
from .validation import as_number, positive


def _extract_times_and_events(params: Mapping[str, Any]) -> tuple[list[float], list[int]]:
    records = params.get("records")
    if records is not None:
        if not isinstance(records, Sequence) or isinstance(records, (str, bytes)):
            raise EngineError("invalid", "records_must_be_a_list", field_name="records")
        times: list[Any] = []
        events: list[Any] = []
        for index, record in enumerate(records):
            if not isinstance(record, Mapping):
                raise EngineError(
                    "invalid",
                    "record_must_be_an_object",
                    field_name=f"records[{index}]",
                    invalid_value=record,
                )
            times.append(record.get("time"))
            events.append(record.get("event"))
    else:
        if "times_h" in params:
            times = params["times_h"]
        elif "data_h" in params:
            times = params["data_h"]
        elif "times" in params:
            times = params["times"]
        else:
            raise EngineError(
                "needs_info",
                "required_fields_missing",
                required=["times_h"],
                formula_ids=["F013"],
            )
        if "events" not in params:
            raise EngineError(
                "needs_info",
                "required_fields_missing",
                required=["event"],
                message="Event status is required; right-censored records must not be inferred",
                formula_ids=["F013"],
            )
        events = params["events"]

    if not isinstance(times, Sequence) or isinstance(times, (str, bytes)):
        raise EngineError("invalid", "times_must_be_a_list", field_name="times_h")
    if not isinstance(events, Sequence) or isinstance(events, (str, bytes)):
        raise EngineError("invalid", "events_must_be_a_list", field_name="event")
    if len(times) == 0:
        raise EngineError("invalid", "life_data_is_empty", field_name="times_h")
    if len(times) != len(events):
        raise EngineError(
            "invalid",
            "times_and_events_length_mismatch",
            field_name="event",
            invalid_value={"times": len(times), "events": len(events)},
        )

    clean_times: list[float] = []
    clean_events: list[int] = []
    for index, (time_value, event_value) in enumerate(zip(times, events, strict=True)):
        time_number = as_number(time_value, f"times_h[{index}]", formula_ids=["F013"])
        if time_number <= 0:
            reason = (
                "failure_time_must_be_positive"
                if event_value == 1
                else "observation_time_must_be_positive"
            )
            raise EngineError(
                "invalid",
                reason,
                field_name=f"times_h[{index}]",
                invalid_value=time_value,
                formula_ids=["F013"],
            )
        if isinstance(event_value, bool) or not isinstance(event_value, int) or event_value not in (0, 1):
            raise EngineError(
                "invalid",
                "event_must_be_0_or_1",
                field_name=f"event[{index}]",
                invalid_value=event_value,
                formula_ids=["F013"],
            )
        clean_times.append(time_number)
        clean_events.append(event_value)
    return clean_times, clean_events


def _validate_fitting_data(params: Mapping[str, Any]) -> tuple[np.ndarray, np.ndarray]:
    times, events = _extract_times_and_events(params)
    return np.asarray(times, dtype=float), np.asarray(events, dtype=int)


def _weibull_nll(theta: np.ndarray, times: np.ndarray, events: np.ndarray) -> float:
    log_beta, log_theta = theta
    beta = math.exp(float(log_beta))
    theta = math.exp(float(log_theta))
    log_t_ratio = np.log(times) - float(log_theta)
    z = np.exp(beta * log_t_ratio)
    failure_log_density = (
        float(log_beta)
        - float(log_theta)
        + (beta - 1.0) * log_t_ratio
    )
    log_likelihood = float(np.sum(failure_log_density[events == 1]) - np.sum(z))
    if not math.isfinite(log_likelihood):
        return math.inf
    return -log_likelihood


def fit_weibull_mle(times: Sequence[float], events: Sequence[int]) -> dict[str, Any]:
    times_array = np.asarray(times, dtype=float)
    events_array = np.asarray(events, dtype=int)
    observed = int(np.sum(events_array == 1))
    censored = int(np.sum(events_array == 0))
    if observed == 0:
        raise EngineError(
            "unavailable",
            "no_observed_events_weibull_parameters_not_identifiable",
            formula_ids=["F013"],
        )

    positive_times = times_array > 0
    if not bool(np.all(positive_times)):
        index = int(np.flatnonzero(~positive_times)[0])
        reason = (
            "failure_time_must_be_positive"
            if events_array[index] == 1
            else "observation_time_must_be_positive"
        )
        raise EngineError(
            "invalid",
            reason,
            field_name=f"times_h[{index}]",
            invalid_value=float(times_array[index]),
            formula_ids=["F013"],
        )

    log_theta_start = float(np.log(np.median(times_array)))
    starts = [np.array([0.0, log_theta_start])]
    if observed < len(times_array):
        starts.append(np.array([math.log(1.5), log_theta_start]))
        starts.append(np.array([math.log(0.7), log_theta_start]))

    best: Any = None
    for start in starts:
        candidate = minimize(
            _weibull_nll,
            start,
            args=(times_array, events_array),
            method="L-BFGS-B",
            bounds=[(-20.0, 20.0), (-30.0, 40.0)],
            options={"maxiter": 5000, "ftol": 1e-14, "gtol": 1e-10, "maxls": 100},
        )
        if math.isfinite(float(candidate.fun)) and (best is None or candidate.fun < best.fun):
            best = candidate

    if best is None or not best.success:
        raise EngineError(
            "unavailable",
            "weibull_optimization_failed",
            message=str(best.message) if best is not None else "No finite optimizer result",
            formula_ids=["F013"],
        )

    beta = math.exp(float(best.x[0]))
    theta = math.exp(float(best.x[1]))
    if not (math.isfinite(beta) and math.isfinite(theta) and beta > 0 and theta > 0):
        raise EngineError("unavailable", "weibull_fit_produced_nonfinite_parameters", formula_ids=["F013"])

    return {
        "beta": beta,
        "theta_h": theta,
        "log_likelihood": -float(best.fun),
        "sample_size": len(times_array),
        "observed_failures": observed,
        "right_censored": censored,
        "method": "right-censored two-parameter Weibull maximum likelihood",
        "optimizer_success": bool(best.success),
    }


def weibull_censored_mle(
    params: dict[str, Any],
    *,
    trace_id: str | None = None,
) -> dict[str, Any]:
    times, events = _validate_fitting_data(params)
    fit = fit_weibull_mle(times.tolist(), events.tolist())
    warnings: list[str] = []
    if fit["sample_size"] < 5:
        warnings.extend(["sample_size_is_small", "uncertainty_is_large"])
    elif fit["sample_size"] < 10:
        warnings.append("sample_size_is_small")
    return success(
        fit,
        assumptions=[
            "independent and identically distributed lifetimes",
            "right censoring is non-informative",
            "two-parameter Weibull model is adequate as a candidate model",
        ],
        warnings=warnings,
        checks={
            "event_codes_valid": True,
            "observed_event_exists": True,
            "optimizer_converged": True,
            "parameters_finite": True,
        },
        formula_ids=["F013"],
        trace_id=trace_id,
    )


def fit_exponential_mle(times: Sequence[float], events: Sequence[int]) -> dict[str, Any]:
    times_array = np.asarray(times, dtype=float)
    events_array = np.asarray(events, dtype=int)
    failures = int(np.sum(events_array == 1))
    if failures == 0:
        raise EngineError(
            "unavailable",
            "no_observed_events_exponential_rate_not_identifiable",
            formula_ids=["F007", "F013"],
        )
    exposure = float(np.sum(times_array))
    lam = failures / exposure
    return {
        "lambda_per_h": lam,
        "MTTF_h": 1.0 / lam,
        "log_likelihood": float(
            failures * math.log(lam) - np.sum(times_array) * lam
        ),
        "sample_size": len(times_array),
        "observed_failures": failures,
        "right_censored": int(np.sum(events_array == 0)),
        "method": "right-censored exponential maximum likelihood",
    }


def exponential_fit(
    params: dict[str, Any],
    *,
    trace_id: str | None = None,
) -> dict[str, Any]:
    times, events = _validate_fitting_data(params)
    fit = fit_exponential_mle(times.tolist(), events.tolist())
    warnings = ["sample_size_is_small"] if fit["sample_size"] < 5 else []
    return success(
        fit,
        assumptions=["exponential distribution", "constant failure rate", "non-informative censoring"],
        warnings=warnings,
        checks={"event_codes_valid": True, "observed_event_exists": True},
        formula_ids=["F007", "F008", "F013"],
        trace_id=trace_id,
    )


def empirical_reliability_complete(
    params: dict[str, Any],
    *,
    trace_id: str | None = None,
) -> dict[str, Any]:
    times, events = _extract_times_and_events(params)
    if any(event == 0 for event in events):
        raise EngineError(
            "invalid",
            "complete_data_required_use_kaplan_meier_for_censoring",
            formula_ids=["F014", "F015"],
        )
    sorted_times = sorted(times)
    n = len(sorted_times)
    reliabilities = [(n + 1 - rank) / (n + 1) for rank in range(1, n + 1)]
    return success(
        {
            "times_h": sorted_times,
            "R_hat": reliabilities,
            "sample_size": n,
            "method": "complete-data empirical reliability",
        },
        assumptions=["complete failure data", "independent and identically distributed observations"],
        formula_ids=["F014"],
        trace_id=trace_id,
    )


def kaplan_meier(
    params: dict[str, Any],
    *,
    trace_id: str | None = None,
) -> dict[str, Any]:
    times_raw, events_raw = _extract_times_and_events(params)
    times = np.asarray(times_raw, dtype=float)
    events = np.asarray(events_raw, dtype=int)
    unique_times = sorted({float(value) for value in times})

    survival = 1.0
    times_out = [0.0]
    survival_out = [1.0]
    at_risk_out = [len(times)]
    failures_out = [0]
    for event_time in unique_times:
        at_risk = int(np.sum(times >= event_time))
        failures = int(np.sum((times == event_time) & (events == 1)))
        if failures:
            survival *= 1.0 - failures / at_risk
        times_out.append(event_time)
        survival_out.append(max(0.0, survival))
        at_risk_out.append(at_risk)
        failures_out.append(failures)

    return success(
        {
            "times_h": times_out,
            "R_hat": survival_out,
            "at_risk": at_risk_out,
            "failures": failures_out,
            "sample_size": len(times),
            "observed_failures": int(np.sum(events == 1)),
            "right_censored": int(np.sum(events == 0)),
            "method": "Kaplan-Meier product-limit estimator",
        },
        assumptions=["non-informative right censoring", "independent and identically distributed observations"],
        formula_ids=["F015"],
        trace_id=trace_id,
    )

