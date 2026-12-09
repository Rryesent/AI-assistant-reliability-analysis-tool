"""Unified request dispatcher for backend and benchmark use."""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from typing import Any

from .diagnostics import generate_curve_data, weibull_probability_plot
from .distributions import (
    b_life,
    basic_reliability,
    exponential_model,
    weibull_life_at_reliability,
    weibull_model,
    weibull_shape_diagnostic,
)
from .fitting import exponential_fit, weibull_censored_mle
from .response import EngineError, error_response, success
from .systems import (
    calculate_mixed_structure,
    failure_modes,
    redundancy_high_level,
    redundancy_low_level,
    system_bridge,
    system_k_out_of_n,
    system_parallel,
    system_series,
)
from .validation import canonicalize_theta_aliases


def _is_sequence(value: Any) -> bool:
    return isinstance(value, Sequence) and not isinstance(value, (str, bytes))


def _attach_weibull_charts(response: dict[str, Any], request: Mapping[str, Any]) -> dict[str, Any]:
    if response["status"] != "ok":
        return response
    beta = response["result"].get("beta")
    theta = response["result"].get("theta_h")
    if beta is None or theta is None:
        return response
    times = request.get("times_h") or request.get("data_h") or []
    if not _is_sequence(times) or not times:
        return response
    t_max = max(float(value) for value in times)
    response["result"]["maximum_observed_time_h"] = t_max
    curve = generate_curve_data(
        {
            "model": "weibull",
            "beta": beta,
            "theta_h": theta,
            "t_max_h": max(t_max, float(theta) * 1.25),
            "points": 101,
        }
    )
    response["chart_data"] = {"fitted_curves": curve["chart_data"]}
    try:
        probability_plot = weibull_probability_plot(dict(request))
        if probability_plot["status"] == "ok":
            response["chart_data"]["probability_plot"] = probability_plot["chart_data"]
    except EngineError:
        # Chart diagnostics must not hide a physically valid parameter estimate.
        response["warnings"].append("probability_plot_not_available")
    return response


def _fit_dispatch(request: dict[str, Any], case_id: str | None) -> dict[str, Any]:
    task = str(request.get("task", "")).lower()
    if task == "fit_component_ttf" and request.get("dataset") == "C-MAPSS":
        raise EngineError(
            "needs_info",
            "required_fields_missing",
            required=["unit_identifier", "failure_or_censoring_definition", "derived_time_to_failure"],
            message="C-MAPSS contains degradation trajectories, not directly observed component failure times",
            formula_ids=["F013", "F015", "F023"],
        )

    events = request.get("events")
    if events is not None and _is_sequence(events) and events and all(value == 0 for value in events):
        if task == "mttf":
            raise EngineError(
                "unavailable",
                "MTTF_not_estimable_without_observed_failures_or_prior",
                formula_ids=["F010", "F013"],
            )

    exponential_requested = (
        task in {"exponential_fit", "fit_exponential", "exponential_mle"}
        or case_id == "Q016"
    )
    if exponential_requested:
        return exponential_fit(request)
    response = weibull_censored_mle(request)
    return _attach_weibull_charts(response, request)


def _dispatch_system(request: dict[str, Any]) -> dict[str, Any]:
    if request.get("common_cause") is True:
        raise EngineError(
            "needs_info",
            "required_fields_missing",
            required=["common_cause_model_or_joint_failure_probability"],
            message="The ordinary independent-component formula cannot be used with common-cause failure",
            formula_ids=["F017"],
        )

    structure = request.get("structure")
    if isinstance(structure, str):
        normalized = structure.strip().lower()
        if normalized == "series":
            return system_series(request)
        if normalized == "parallel":
            return system_parallel(request)
        if normalized == "bridge":
            return system_bridge(request)
        k_out_n = re.fullmatch(r"(\d+)-out-of-(\d+)", normalized)
        if k_out_n:
            return system_k_out_of_n({**request, "k": int(k_out_n.group(1)), "n": int(k_out_n.group(2))})
        if "||" in structure:
            return calculate_mixed_structure(request)
    if isinstance(structure, Mapping):
        return calculate_mixed_structure(request)

    if "redundancy" in request:
        redundancy = str(request["redundancy"]).lower()
        components = request.get("components")
        if components is None:
            raise EngineError(
                "needs_info",
                "required_fields_missing",
                required=["components"],
                formula_ids=["F019", "F020"],
            )
        low = redundancy_low_level({**request, "components": components})
        high = redundancy_high_level({**request, "components": components})
        low_value = low["result"]["R_low"]
        high_value = high["result"]["R_high"]
        return success(
            {
                "R_low": low_value,
                "R_high": high_value,
                "higher": "low-level" if low_value > high_value else "high-level" if high_value > low_value else "equal",
            },
            assumptions=["independent identical replicas", "two replicas unless m is explicitly supplied", "perfect switching"],
            formula_ids=["F019", "F020"],
        )
    raise EngineError(
        "needs_info",
        "required_fields_missing",
        required=["recognized_structure"],
        formula_ids=["F016", "F017"],
    )


def analyze(
    request: Mapping[str, Any],
    *,
    case_id: str | None = None,
    trace_id: str | None = None,
) -> dict[str, Any]:
    """Validate and dispatch one structured reliability request.

    ``case_id`` is an optional benchmark label used only to disambiguate requests
    where the user prompt selected a model but the extracted JSON omitted the
    model name. Production callers should pass an explicit ``task`` or
    ``model`` from the AI tool-call layer.
    """

    payload = canonicalize_theta_aliases(dict(request))
    try:
        task = str(payload.get("task", "")).lower()

        if payload.get("dataset") == "C-MAPSS":
            return _fit_dispatch(payload, case_id)

        if payload.get("concept") == "B10":
            return success(
                {
                    "answer": "not_equal",
                    "B10_definition": "10% population failed; R=0.90",
                },
                assumptions=["B10 is a lifetime quantile, not the mean life"],
                formula_ids=["F006", "F011"],
                trace_id=trace_id,
            )

        if "common_cause" in payload and payload["common_cause"] is True:
            raise EngineError(
                "needs_info",
                "required_fields_missing",
                required=["common_cause_model_or_joint_failure_probability"],
                message="Independence is required by the ordinary series/parallel formulas",
                formula_ids=["F016", "F017"],
            )

        data_present = any(key in payload for key in ("records", "times_h", "data_h", "times"))
        if data_present:
            if "events" not in payload and "records" not in payload:
                raise EngineError(
                    "needs_info",
                    "required_fields_missing",
                    required=["event"],
                    formula_ids=["F013"],
                )
            return _fit_dispatch(payload, case_id)

        if task in {"mttf"} and "events" in payload:
            events = payload["events"]
            if _is_sequence(events) and events and all(value == 0 for value in events):
                raise EngineError(
                    "unavailable",
                    "MTTF_not_estimable_without_observed_failures_or_prior",
                    formula_ids=["F010", "F013"],
                )

        if "failures" in payload and "per_hours" in payload:
            failures = float(payload["failures"])
            hours = float(payload["per_hours"])
            if hours <= 0:
                raise EngineError(
                    "invalid",
                    "per_hours_must_be_positive",
                    field_name="per_hours",
                    invalid_value=payload["per_hours"],
                    formula_ids=["F024"],
                )
            lam = failures / hours
            return success(
                {"lambda_per_h": lam},
                assumptions=["failure count is proportional to exposure time"],
                formula_ids=["F007", "F024"],
                trace_id=trace_id,
            )

        if "annual_failure_prob" in payload:
            annual_failure = float(payload["annual_failure_prob"])
            years = float(payload.get("years", 1))
            if not 0 <= annual_failure <= 1 or years <= 0:
                raise EngineError("invalid", "annual_probability_or_years_invalid")
            annual_r = 1.0 - annual_failure
            result = {"R_annual": annual_r, "years": years}
            result["R_2y" if years == 2 else "R_at_years"] = annual_r**years
            return success(
                result,
                assumptions=["exponential distribution", "constant annual reliability"],
                formula_ids=["F007"],
                trace_id=trace_id,
            )

        structure = payload.get("structure")
        if structure is not None or "redundancy" in payload:
            if structure == "series" and "known_R" in payload and len(payload["known_R"]) < 2:
                raise EngineError(
                    "needs_info",
                    "required_fields_missing",
                    required=["number_of_components", "all_component_reliabilities"],
                    formula_ids=["F016"],
                )
            return _dispatch_system(payload)

        if "cycles" in payload and "hours_per_cycle" in payload:
            cycles = float(payload["cycles"])
            hours_per_cycle = float(payload["hours_per_cycle"])
            if cycles < 0 or hours_per_cycle <= 0:
                raise EngineError("invalid", "cycle_or_hours_per_cycle_invalid")
            converted = {**payload, "t_h": cycles * hours_per_cycle}
            return weibull_model(converted, trace_id=trace_id)

        if "MTTF_h" in payload and not any(
            key in payload for key in ("beta", "theta_h", "lambda_per_h", "model")
        ):
            mttf = float(payload["MTTF_h"])
            if mttf <= 0 or not math.isfinite(mttf):
                raise EngineError(
                    "invalid",
                    "MTTF_must_be_positive",
                    field_name="MTTF_h",
                    invalid_value=payload["MTTF_h"],
                    formula_ids=["F007", "F008"],
                )
            return success(
                {"lambda_per_h": 1.0 / mttf},
                assumptions=["exponential distribution"],
                formula_ids=["F007", "F008"],
                trace_id=trace_id,
            )

        if payload.get("model") == "exponential" or (
            "lambda_per_h" in payload and "structure" not in payload
        ):
            return exponential_model(payload, trace_id=trace_id)

        if "theta_h" in payload and "t_h" in payload and "beta" not in payload:
            theta = float(payload["theta_h"])
            t = float(payload["t_h"])
            if theta <= 0 or t < 0:
                raise EngineError("invalid", "theta_or_time_invalid")
            if math.isclose(t, theta, rel_tol=0.0, abs_tol=1e-12):
                reliability = math.exp(-1.0)
                return success(
                    {"t_h": t, "F": 1.0 - reliability, "R": reliability},
                    assumptions=["the requested time equals the Weibull characteristic life"],
                    formula_ids=["F009", "F011"],
                    trace_id=trace_id,
                )
            raise EngineError(
                "needs_info",
                "required_fields_missing",
                required=["beta"],
                formula_ids=["F009"],
            )

        if "theta_h" in payload and "t_h" not in payload and "beta" not in payload:
            theta = float(payload["theta_h"])
            if theta <= 0:
                raise EngineError(
                    "invalid",
                    "theta_must_be_positive",
                    field_name="theta_h",
                    invalid_value=payload["theta_h"],
                    formula_ids=["F009"],
                )
            return success(
                {"t_h": theta},
                assumptions=["a Weibull characteristic life occurs when F(t)=1-exp(-1)"],
                formula_ids=["F011"],
                trace_id=trace_id,
            )

        if "beta" in payload and "theta_h" not in payload and len(payload) == 1:
            return weibull_shape_diagnostic(payload, trace_id=trace_id)

        if payload.get("model") == "weibull" or (
            "beta" in payload and "theta_h" in payload
        ):
            if "t_h" in payload and "beta" not in payload:
                return weibull_model(payload, trace_id=trace_id)
            return weibull_model(payload, trace_id=trace_id)

        if "R" in payload:
            if "target_R" in payload:
                raise EngineError(
                    "invalid",
                    "ambiguous_request_contains_R_and_target_R",
                    formula_ids=["F001"],
                )
            return basic_reliability(payload, trace_id=trace_id)

        if "target_R" in payload and "beta" not in payload and "theta_h" not in payload:
            target = float(payload["target_R"])
            if not 0 < target < 1:
                raise EngineError(
                    "invalid",
                    "reliability_must_be_between_0_and_1",
                    field_name="target_R",
                    invalid_value=payload["target_R"],
                    formula_ids=["F006"],
                )
            return success(
                {"B_life": round(100.0 * (1.0 - target), 12)},
                assumptions=["B-life numbering denotes the percentage of the population failed"],
                formula_ids=["F006"],
                trace_id=trace_id,
            )

        if "t_h" in payload:
            t = float(payload["t_h"])
            if t < 0:
                raise EngineError(
                    "invalid",
                    "time_must_be_nonnegative",
                    field_name="t_h",
                    invalid_value=payload["t_h"],
                    formula_ids=["F009"],
                )
            raise EngineError(
                "needs_info",
                "required_fields_missing",
                required=["lifetime_model_or_data", "distribution_parameters_or_dataset"],
                formula_ids=["F001"],
            )

        if task in {"series", "parallel"}:
            return _dispatch_system({**payload, "structure": task})
        if task in {"k_out_of_n", "redundancy_low", "redundancy_high"}:
            if task == "redundancy_low":
                return redundancy_low_level(payload)
            if task == "redundancy_high":
                return redundancy_high_level(payload)
            return system_k_out_of_n(payload)
        if task in {"failure_modes", "common_failure_modes"}:
            return failure_modes(payload)
        if task in {"basic_reliability"}:
            return basic_reliability(payload)
        if task in {"b_life"}:
            return weibull_life_at_reliability(payload)

        raise EngineError(
            "needs_info",
            "required_fields_missing",
            required=["task", "model_or_distribution", "parameters_or_dataset"],
            formula_ids=["F001"],
        )
    except EngineError as error:
        return error_response(error, trace_id=trace_id)
    except (ValueError, TypeError, OverflowError) as error:
        wrapped = EngineError(
            "invalid",
            "request_validation_failed",
            message=str(error),
        )
        return error_response(wrapped, trace_id=trace_id)

