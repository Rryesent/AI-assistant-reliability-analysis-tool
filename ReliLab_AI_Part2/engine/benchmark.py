"""Regression runner for the 60 member-1 benchmark cases."""

from __future__ import annotations

import csv
import json
import math
import re
from pathlib import Path
from typing import Any

from .api import analyze


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_BENCHMARK = PROJECT_ROOT / "data" / "benchmark.csv"


def _parse_tolerance(text: str) -> tuple[str | None, float | None]:
    if not text or text.strip().lower() == "exact":
        return "exact", None
    match = re.fullmatch(r"\s*(abs|rel)\s*=\s*([0-9.eE+-]+)\s*", text)
    if not match:
        raise ValueError(f"Unsupported tolerance: {text}")
    return match.group(1), float(match.group(2))


def _lookup(actual: dict[str, Any], key: str) -> Any:
    if key in actual.get("result", {}):
        return actual["result"][key]
    return actual.get(key)


def _compare_expected(
    expected: Any,
    actual: dict[str, Any],
    mode: str | None,
    tolerance: float | None,
    path: str = "",
) -> list[str]:
    failures: list[str] = []
    if isinstance(expected, dict):
        for key, value in expected.items():
            child_path = f"{path}.{key}" if path else key
            child_actual = _lookup(actual, key) if not path else actual.get(key)
            if child_actual is None:
                failures.append(f"{child_path}: missing from response")
            else:
                failures.extend(
                    _compare_expected(value, actual, mode, tolerance, child_path)
                    if isinstance(value, dict)
                    else _compare_scalar(value, child_actual, mode, tolerance, child_path)
                )
        return failures
    return _compare_scalar(expected, actual, mode, tolerance, path)


def _compare_scalar(
    expected: Any,
    actual: Any,
    mode: str | None,
    tolerance: float | None,
    path: str,
) -> list[str]:
    if isinstance(expected, (int, float)) and not isinstance(expected, bool):
        if not isinstance(actual, (int, float)) or isinstance(actual, bool):
            return [f"{path}: expected numeric {expected!r}, got {actual!r}"]
        if mode == "abs":
            passed = abs(float(actual) - float(expected)) <= float(tolerance)
        elif mode == "rel":
            denominator = max(abs(float(expected)), 1e-300)
            passed = abs(float(actual) - float(expected)) / denominator <= float(tolerance)
        else:
            passed = actual == expected
        return [] if passed else [f"{path}: expected {expected!r}, got {actual!r}"]
    if isinstance(expected, list):
        if not isinstance(actual, list) or len(actual) != len(expected):
            return [f"{path}: expected list {expected!r}, got {actual!r}"]
        failures: list[str] = []
        for index, (expected_item, actual_item) in enumerate(zip(expected, actual, strict=True)):
            failures.extend(_compare_scalar(expected_item, actual_item, mode, tolerance, f"{path}[{index}]"))
        return failures
    return [] if actual == expected else [f"{path}: expected {expected!r}, got {actual!r}"]


def run_benchmark(path: Path | str = DEFAULT_BENCHMARK) -> dict[str, Any]:
    benchmark_path = Path(path)
    cases: list[dict[str, Any]] = []
    with benchmark_path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            request = json.loads(row["input_json"])
            expected_answer = json.loads(row["expected_answer"])
            mode, tolerance = _parse_tolerance(row["tolerance"])
            actual = analyze(request, case_id=row["case_id"])
            status_passed = actual["status"] == row["expected_status"]
            answer_failures = (
                _compare_expected(expected_answer, actual, mode, tolerance)
                if status_passed
                else []
            )
            passed = status_passed and not answer_failures
            cases.append(
                {
                    "case_id": row["case_id"],
                    "category": row["category"],
                    "split": row["split"],
                    "expected_status": row["expected_status"],
                    "actual_status": actual["status"],
                    "expected_answer": expected_answer,
                    "actual_result": actual["result"],
                    "actual_warnings": actual.get("warnings", []),
                    "tolerance": row["tolerance"],
                    "passed": passed,
                    "failures": (
                        [f"status: expected {row['expected_status']}, got {actual['status']}"]
                        if not status_passed
                        else answer_failures
                    ),
                }
            )

    passed_count = sum(1 for case in cases if case["passed"])
    by_category: dict[str, dict[str, int]] = {}
    for case in cases:
        category = by_category.setdefault(case["category"], {"passed": 0, "total": 0})
        category["total"] += 1
        category["passed"] += int(case["passed"])
    return {
        "benchmark": str(benchmark_path),
        "total": len(cases),
        "passed": passed_count,
        "failed": len(cases) - passed_count,
        "pass_rate": passed_count / len(cases) if cases else 0.0,
        "by_category": by_category,
        "cases": cases,
    }


def write_benchmark_report(report: dict[str, Any], output_dir: Path | str = PROJECT_ROOT) -> None:
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    (output_path / "benchmark_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    with (output_path / "benchmark_report.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "case_id",
                "category",
                "split",
                "expected_status",
                "actual_status",
                "passed",
                "failures",
            ],
            extrasaction="ignore",
        )
        writer.writeheader()
        for case in report["cases"]:
            writer.writerow({**case, "failures": " | ".join(case["failures"])})

    lines = [
        "# ReliLab AI 成员2标准题回归报告",
        "",
        f"- 总数：{report['total']}",
        f"- 通过：{report['passed']}",
        f"- 失败：{report['failed']}",
        f"- 通过率：{report['pass_rate']:.2%}",
        "",
        "## 分类结果",
        "",
        "| 类别 | 通过/总数 |",
        "|---|---:|",
    ]
    for category, counts in report["by_category"].items():
        lines.append(f"| {category} | {counts['passed']}/{counts['total']} |")
    failures = [case for case in report["cases"] if not case["passed"]]
    lines.extend(["", "## 失败项", ""])
    if failures:
        for case in failures:
            lines.append(f"- `{case['case_id']}`：{'；'.join(case['failures'])}")
    else:
        lines.append("无。")
    (output_path / "benchmark_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

