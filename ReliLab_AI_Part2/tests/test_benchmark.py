from __future__ import annotations

import unittest

from engine.benchmark import run_benchmark


class BenchmarkTests(unittest.TestCase):
    def test_all_sixty_cases_pass(self) -> None:
        report = run_benchmark()
        self.assertEqual(report["total"], 60)
        self.assertEqual(report["failed"], 0, msg=report)


if __name__ == "__main__":
    unittest.main()

