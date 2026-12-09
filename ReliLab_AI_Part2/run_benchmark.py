"""Run the member-1 benchmark suite from the project root."""

from __future__ import annotations

import sys
from pathlib import Path

from engine.benchmark import run_benchmark, write_benchmark_report


def main() -> int:
    root = Path(__file__).resolve().parent
    report = run_benchmark(root / "data" / "benchmark.csv")
    write_benchmark_report(report, root)
    print(
        f"Benchmark: {report['passed']}/{report['total']} passed "
        f"({report['pass_rate']:.2%})"
    )
    if report["failed"]:
        for case in report["cases"]:
            if not case["passed"]:
                print(f"{case['case_id']}: {'; '.join(case['failures'])}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

