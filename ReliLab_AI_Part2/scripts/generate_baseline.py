"""Generate deterministic integration examples for members 3, 4, and 5."""

from __future__ import annotations

import csv
import importlib
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import ENGINE_VERSION, analyze  # noqa: E402
from engine.diagnostics import generate_curve_data, weibull_probability_plot  # noqa: E402


def load_cases() -> dict[str, dict]:
    cases: dict[str, dict] = {}
    with (ROOT / "data" / "benchmark.csv").open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            cases[row["case_id"]] = row
    return cases


def main() -> None:
    cases = load_cases()
    baseline_ids = ["Q001", "Q005", "Q012", "Q021", "Q027", "Q033", "Q056", "Q060"]
    baseline_cases = []
    for case_id in baseline_ids:
        row = cases[case_id]
        request = json.loads(row["input_json"])
        response = analyze(request, case_id=case_id, trace_id=f"baseline-{case_id}")
        baseline_cases.append(
            {
                "case_id": case_id,
                "request": request,
                "expected_status": row["expected_status"],
                "response": response,
            }
        )
    baseline = {
        "engine_version": ENGINE_VERSION,
        "generated_from": "data/benchmark.csv",
        "cases": baseline_cases,
    }
    (ROOT / "baseline_output.json").write_text(
        json.dumps(baseline, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    weibull_curve = generate_curve_data(
        {
            "model": "weibull",
            "beta": 2,
            "theta_h": 1000,
            "t_max_h": 2000,
            "points": 101,
        },
        trace_id="baseline-chart-weibull",
    )
    censored_plot = weibull_probability_plot(
        {
            "times_h": [80, 120, 160, 220, 300, 360, 450, 520],
            "events": [1, 0, 1, 1, 0, 1, 0, 0],
        },
        trace_id="baseline-chart-probability-plot",
    )
    chart_data = {
        "engine_version": ENGINE_VERSION,
        "weibull_curve": weibull_curve["chart_data"],
        "probability_plot": censored_plot["chart_data"],
    }
    (ROOT / "chart_data.json").write_text(
        json.dumps(chart_data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    functions = []
    with (ROOT / "data" / "formula_catalog.csv").open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            function_name = row["engine_function"]
            resolved = False
            for module_name in (
                "engine.distributions",
                "engine.fitting",
                "engine.systems",
                "engine.units",
            ):
                module = importlib.import_module(module_name)
                if callable(getattr(module, function_name, None)):
                    resolved = True
                    functions.append(
                        {
                            "formula_id": row["formula_id"],
                            "formula_name": row["formula_name"],
                            "engine_function": function_name,
                            "module": module_name,
                        }
                    )
                    break
            if not resolved:
                raise RuntimeError(f"Unresolved engine function: {function_name}")

    manifest = {
        "engine_version": ENGINE_VERSION,
        "public_entrypoint": "engine.analyze",
        "response_fields": [
            "status",
            "result",
            "assumptions",
            "warnings",
            "checks",
            "formula_ids",
            "trace_id",
            "engine_version",
        ],
        "formula_function_count": len(functions),
        "functions": functions,
    }
    (ROOT / "engine_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Generated {len(baseline_cases)} baseline cases and {len(functions)} function mappings.")


if __name__ == "__main__":
    main()

