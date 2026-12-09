"""Independent-component RBD and redundancy calculations."""

from __future__ import annotations

import itertools
import math
import re
from collections.abc import Mapping, Sequence
from typing import Any

from .distributions import exponential_reliability, weibull_reliability
from .response import EngineError, success
from .validation import canonicalize_theta_aliases, integer_at_least, positive, probability


def _probability_list(values: Any, formula_id: str) -> list[float]:
    if not isinstance(values, Sequence) or isinstance(values, (str, bytes)):
        raise EngineError("invalid", "reliability_must_be_a_list", field_name="R", invalid_value=values)
    if len(values) == 0:
        raise EngineError("invalid", "component_list_is_empty", field_name="R")
    return [probability(value, f"R[{index}]", formula_ids=[formula_id]) for index, value in enumerate(values)]


def _component_reliabilities(params: Mapping[str, Any], formula_ids: list[str]) -> list[float]:
    if params.get("common_cause") is True:
        raise EngineError(
            "needs_info",
            "required_fields_missing",
            required=["common_cause_model_or_joint_failure_probability"],
            message="The standard independent-component formula requires an explicit common-cause model",
            formula_ids=formula_ids,
        )
    if "R" in params:
        return _probability_list(params["R"], formula_ids[0])

    components = params.get("components")
    if components is not None:
        if not isinstance(components, Sequence) or isinstance(components, (str, bytes)):
            raise EngineError("invalid", "components_must_be_a_list", field_name="components")
        if not components:
            raise EngineError("invalid", "component_list_is_empty", field_name="components")
        if all(isinstance(item, (int, float)) and not isinstance(item, bool) for item in components):
            return _probability_list(components, formula_ids[0])
        if "t_h" not in params:
            raise EngineError(
                "needs_info",
                "required_fields_missing",
                required=["t_h"],
                formula_ids=formula_ids,
            )
        t = positive(params["t_h"], "t_h", formula_ids=formula_ids) if params["t_h"] != 0 else 0.0
        reliabilities: list[float] = []
        for index, component in enumerate(components):
            if not isinstance(component, Mapping):
                raise EngineError("invalid", "component_must_be_an_object", field_name=f"components[{index}]")
            component = canonicalize_theta_aliases(component)
            model = component.get("model")
            if model == "weibull" or "beta" in component:
                beta = positive(component.get("beta"), f"components[{index}].beta", formula_ids=["F009"])
                theta = positive(
                    component.get("theta_h"),
                    f"components[{index}].theta_h",
                    reason="theta_must_be_positive",
                    formula_ids=["F009"],
                )
                reliabilities.append(weibull_reliability(beta, theta, t))
            else:
                lam = positive(
                    component.get("lambda_per_h"),
                    f"components[{index}].lambda_per_h",
                    reason="lambda_must_be_positive",
                    formula_ids=["F007"],
                )
                reliabilities.append(exponential_reliability(lam, t))
        return reliabilities

    raise EngineError(
        "needs_info",
        "required_fields_missing",
        required=["all_component_reliabilities"],
        formula_ids=formula_ids,
    )


def system_series(
    params: dict[str, Any],
    *,
    trace_id: str | None = None,
) -> dict[str, Any]:
    if "target_R" in params and "n" in params:
        n = integer_at_least(params["n"], "n", 1, formula_ids=["F016"])
        target = probability(
            params["target_R"],
            "target_R",
            allow_zero=False,
            allow_one=True,
            formula_ids=["F016"],
        )
        component_r = target ** (1.0 / n)
        return success(
            {"R_component": component_r, "n": n, "target_R": target},
            assumptions=["identical independent components", "series structure"],
            formula_ids=["F016"],
            trace_id=trace_id,
        )

    if "lambda_per_h" in params:
        lambdas = params["lambda_per_h"]
        if not isinstance(lambdas, Sequence) or isinstance(lambdas, (str, bytes)) or not lambdas:
            raise EngineError("invalid", "lambda_list_is_empty_or_invalid", field_name="lambda_per_h")
        lambda_values = [
            positive(value, f"lambda_per_h[{index}]", reason="lambda_must_be_positive", formula_ids=["F007"])
            for index, value in enumerate(lambdas)
        ]
        system_lambda = sum(lambda_values)
        result: dict[str, Any] = {
            "lambda_system_per_h": system_lambda,
            "MTTF_h": 1.0 / system_lambda,
            "component_count": len(lambda_values),
        }
        if "t_h" in params:
            t = positive(params["t_h"], "t_h", formula_ids=["F007"]) if params["t_h"] != 0 else 0.0
            result["t_h"] = t
            result["R_t"] = exponential_reliability(system_lambda, t)
            result["R_system"] = result["R_t"]
        return success(
            result,
            assumptions=["independent exponential components", "series structure", "constant failure rates"],
            checks={"MTTF_reciprocal_rate": True},
            formula_ids=["F007", "F016"],
            trace_id=trace_id,
        )

    reliabilities = _component_reliabilities(params, ["F016"])
    system_r = math.prod(reliabilities)
    return success(
        {
            "R_system": system_r,
            "R_percent": 100.0 * system_r,
            "component_count": len(reliabilities),
            "component_reliabilities": reliabilities,
        },
        assumptions=["components are independent", "all components must function", "reliabilities refer to the same mission time"],
        checks={
            "probabilities_in_range": all(0.0 <= value <= 1.0 for value in reliabilities),
            "series_not_greater_than_weakest_component": system_r <= min(reliabilities) + 1e-15,
        },
        formula_ids=["F016"],
        trace_id=trace_id,
    )


def system_parallel(
    params: dict[str, Any],
    *,
    trace_id: str | None = None,
) -> dict[str, Any]:
    if params.get("common_cause") is True and "R" not in params:
        raise EngineError(
            "needs_info",
            "required_fields_missing",
            required=["common_cause_model_or_joint_failure_probability"],
            message="The standard parallel formula requires independent failures",
            formula_ids=["F017"],
        )
    reliabilities = _component_reliabilities(params, ["F017"])
    system_r = 1.0 - math.prod(1.0 - value for value in reliabilities)
    return success(
        {
            "R_system": system_r,
            "R_percent": 100.0 * system_r,
            "component_count": len(reliabilities),
            "component_reliabilities": reliabilities,
        },
        assumptions=["components are independent", "at least one component must function", "same mission time"],
        checks={
            "probabilities_in_range": all(0.0 <= value <= 1.0 for value in reliabilities),
            "parallel_not_less_than_strongest_component": system_r + 1e-15 >= max(reliabilities),
        },
        formula_ids=["F017"],
        trace_id=trace_id,
    )


def system_k_out_of_n(
    params: dict[str, Any],
    *,
    trace_id: str | None = None,
) -> dict[str, Any]:
    n = integer_at_least(params.get("n"), "n", 1, formula_ids=["F018"])
    k = integer_at_least(params.get("k"), "k", 1, formula_ids=["F018"])
    if k > n:
        raise EngineError(
            "invalid",
            "k_must_not_exceed_n",
            field_name="k",
            invalid_value=k,
            formula_ids=["F018"],
        )

    reliability_value = params.get("R")
    if isinstance(reliability_value, Sequence) and not isinstance(reliability_value, (str, bytes)):
        values = _probability_list(reliability_value, "F018")
        if len(values) != n:
            raise EngineError(
                "invalid",
                "component_count_must_equal_n",
                field_name="R",
                invalid_value={"R_count": len(values), "n": n},
            )
        # Exact enumeration is safer than applying the equal-reliability binomial formula.
        system_r = 0.0
        for indices in itertools.combinations(range(n), k):
            term = 1.0
            selected = set(indices)
            for index, value in enumerate(values):
                term *= value if index in selected else 1.0 - value
            system_r += term
        equal_components = False
    else:
        r = probability(reliability_value, "R", allow_zero=True, allow_one=True, formula_ids=["F018"])
        system_r = sum(
            math.comb(n, x) * r**x * (1.0 - r) ** (n - x)
            for x in range(k, n + 1)
        )
        equal_components = True

    return success(
        {
            "R_system": system_r,
            "R_percent": 100.0 * system_r,
            "n": n,
            "k": k,
        },
        assumptions=[
            "independent components",
            "components have equal reliability when using the binomial form",
            "system works when at least k components work",
        ],
        checks={"equal_reliability_formula_used": equal_components, "k_not_greater_than_n": True},
        formula_ids=["F018"],
        trace_id=trace_id,
    )


def redundancy_low_level(
    params: dict[str, Any],
    *,
    trace_id: str | None = None,
) -> dict[str, Any]:
    reliabilities = _probability_list(params.get("components"), "F019")
    m = integer_at_least(params.get("m", 2), "m", 1, formula_ids=["F019"])
    system_r = math.prod(1.0 - (1.0 - value) ** m for value in reliabilities)
    return success(
        {"R_low": system_r, "m": m, "component_reliabilities": reliabilities},
        assumptions=["component-level replication", "independent and identical copies", "perfect switching"],
        formula_ids=["F019"],
        trace_id=trace_id,
    )


def redundancy_high_level(
    params: dict[str, Any],
    *,
    trace_id: str | None = None,
) -> dict[str, Any]:
    reliabilities = _probability_list(params.get("components"), "F020")
    m = integer_at_least(params.get("m", 2), "m", 1, formula_ids=["F020"])
    system_r = 1.0 - (1.0 - math.prod(reliabilities)) ** m
    return success(
        {"R_high": system_r, "m": m, "component_reliabilities": reliabilities},
        assumptions=["whole-system replication", "independent standby/active copies", "reliable switching and voting"],
        formula_ids=["F020"],
        trace_id=trace_id,
    )


def system_bridge(
    params: dict[str, Any],
    *,
    trace_id: str | None = None,
) -> dict[str, Any]:
    reliabilities = {
        f"R{index}": probability(params.get(f"R{index}"), f"R{index}", formula_ids=["F021"])
        for index in range(1, 6)
    }
    r1, r2, r3, r4, r5 = (reliabilities[f"R{index}"] for index in range(1, 6))
    r3_up = r3 * (1.0 - (1.0 - r1) * (1.0 - r2)) * (1.0 - (1.0 - r4) * (1.0 - r5))
    r3_down = (1.0 - r3) * (r1 * r4 + r2 * r5 - r1 * r2 * r4 * r5)
    system_r = r3_up + r3_down
    return success(
        {
            "R_system": system_r,
            "R3_up_branch": r3_up,
            "R3_down_branch": r3_down,
            **reliabilities,
        },
        assumptions=["independent components", "bridge topology matches the specified numbered F021 layout"],
        checks={"probability_in_range": 0.0 <= system_r <= 1.0},
        formula_ids=["F021"],
        trace_id=trace_id,
    )


def calculate_mixed_structure(
    params: dict[str, Any],
    *,
    trace_id: str | None = None,
) -> dict[str, Any]:
    structure = params.get("structure")
    reliability_map = params.get("R")
    if isinstance(structure, str) and isinstance(reliability_map, Mapping):
        match = re.fullmatch(r"\s*([A-Za-z0-9_]+)\s*-\s*\(([^()|]+)\|\|([^()|]+)\)\s*-\s*([A-Za-z0-9_]+)\s*", structure)
        if match:
            left, branch_a, branch_b, right = (part.strip() for part in match.groups())
            needed = [left, branch_a, branch_b, right]
            if all(name in reliability_map for name in needed):
                values = {
                    name: probability(reliability_map[name], f"R.{name}", formula_ids=["F016", "F017"])
                    for name in needed
                }
                parallel_r = 1.0 - (1.0 - values[branch_a]) * (1.0 - values[branch_b])
                system_r = values[left] * parallel_r * values[right]
                return success(
                    {
                        "R_system": system_r,
                        "parallel_block_R": parallel_r,
                        "critical_path": [left, f"{branch_a}||{branch_b}", right],
                    },
                    assumptions=["components are independent", "string topology parsed as A-(B||C)-D"],
                    formula_ids=["F016", "F017"],
                    trace_id=trace_id,
                )

    tree = params.get("tree")
    if tree is None and isinstance(structure, Mapping):
        tree = structure
    if isinstance(tree, Mapping) and isinstance(reliability_map, Mapping):
        def evaluate(node: Any) -> float:
            if isinstance(node, str):
                if node not in reliability_map:
                    raise EngineError(
                        "needs_info",
                        "required_fields_missing",
                        required=[f"R.{node}"],
                        formula_ids=["F016", "F017"],
                    )
                return probability(reliability_map[node], f"R.{node}", formula_ids=["F016", "F017"])
            if not isinstance(node, Mapping):
                raise EngineError("invalid", "invalid_mixed_structure_node", invalid_value=str(node))
            node_type = node.get("type")
            children = node.get("children", [])
            values = [evaluate(child) for child in children]
            if not values:
                raise EngineError("invalid", "mixed_structure_node_has_no_children")
            if node_type == "series":
                return math.prod(values)
            if node_type == "parallel":
                return 1.0 - math.prod(1.0 - value for value in values)
            raise EngineError("invalid", "unsupported_structure_type", invalid_value=node_type)

        return success(
            {"R_system": evaluate(tree)},
            assumptions=["components are independent", "nodes are series or parallel", "same mission time"],
            formula_ids=["F016", "F017"],
            trace_id=trace_id,
        )

    raise EngineError(
        "needs_info",
        "required_fields_missing",
        required=["recognized_mixed_structure", "component_reliabilities"],
        formula_ids=["F016", "F017"],
    )


def system_cut_path_bounds(
    params: dict[str, Any],
    *,
    trace_id: str | None = None,
) -> dict[str, Any]:
    reliabilities_raw = params.get("R")
    cuts_raw = params.get("cuts")
    paths_raw = params.get("paths")
    if not isinstance(reliabilities_raw, Mapping):
        raise EngineError("needs_info", "required_fields_missing", required=["R"], formula_ids=["F022"])
    if not isinstance(cuts_raw, Sequence) or not isinstance(paths_raw, Sequence):
        raise EngineError(
            "needs_info",
            "required_fields_missing",
            required=["cuts", "paths"],
            formula_ids=["F022"],
        )
    reliabilities = {
        str(component): probability(value, f"R.{component}", formula_ids=["F022"])
        for component, value in reliabilities_raw.items()
    }
    lower_terms = []
    for cut in cuts_raw:
        lower_terms.append(1.0 - math.prod(1.0 - reliabilities[str(component)] for component in cut))
    upper_terms = []
    for path in paths_raw:
        upper_terms.append(math.prod(reliabilities[str(component)] for component in path))
    lower = math.prod(lower_terms)
    upper = 1.0 - math.prod(1.0 - value for value in upper_terms)
    return success(
        {"R_lower_bound": lower, "R_upper_bound": upper},
        assumptions=["independent components", "provided cut sets and path sets are minimal"],
        checks={"lower_not_greater_than_upper": lower <= upper + 1e-15},
        formula_ids=["F022"],
        trace_id=trace_id,
    )


def failure_modes(
    params: dict[str, Any],
    *,
    trace_id: str | None = None,
) -> dict[str, Any]:
    result: dict[str, Any] = {}
    if "lambda_per_h" in params:
        rates_raw = params["lambda_per_h"]
        if not isinstance(rates_raw, Sequence) or isinstance(rates_raw, (str, bytes)) or not rates_raw:
            raise EngineError("invalid", "lambda_list_is_empty_or_invalid", field_name="lambda_per_h")
        rates = [
            positive(value, f"lambda_per_h[{index}]", reason="lambda_must_be_positive", formula_ids=["F007"])
            for index, value in enumerate(rates_raw)
        ]
        combined_rate = sum(rates)
        result.update(
            {
                "lambda_system_per_h": combined_rate,
                "failure_mode_count": len(rates),
            }
        )
        if "t_h" in params:
            t = positive(params["t_h"], "t_h", formula_ids=["F007"]) if params["t_h"] != 0 else 0.0
            result["t_h"] = t
            result["R"] = exponential_reliability(combined_rate, t)
    else:
        reliabilities = _probability_list(params.get("R"), "F023")
        system_r = math.prod(reliabilities)
        result.update({"R": system_r, "failure_mode_count": len(reliabilities)})
    return success(
        result,
        assumptions=["independent failure modes"],
        checks={"probability_in_range": 0.0 <= result["R"] <= 1.0},
        formula_ids=["F023"],
        trace_id=trace_id,
    )

