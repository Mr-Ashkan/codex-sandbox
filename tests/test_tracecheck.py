import json
import subprocess
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

from tracecheck import evaluate
from tracecheck.__main__ import main

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
POLICY = {"required_order": ["read", "cite"]}
TRACE = {
    "id": "sample",
    "status": "completed",
    "steps": ["read", "cite"],
    "duration_ms": 100,
}


class EvaluationTests(unittest.TestCase):
    def test_subsequence_allows_extra_steps(self):
        run = {**TRACE, "steps": ["search", "read", "read", "cite"]}
        self.assertTrue(evaluate(run, POLICY)["passed"])

    def test_out_of_order_is_distinct_from_missing(self):
        run = {**TRACE, "steps": ["cite", "read"]}
        self.assertEqual(
            evaluate(run, POLICY)["failures"], ["wrong order: expected read -> cite"]
        )

    def test_repeated_requirement_requires_a_second_occurrence(self):
        result = evaluate(TRACE, {"required_order": ["read", "read", "cite"]})
        self.assertEqual(result["failures"], ["missing: read"])

    def test_limits_are_inclusive(self):
        limits = {
            **POLICY,
            "max_steps": 2,
            "max_cost_usd_micros": 0,
            "max_duration_ms": 100,
        }
        self.assertTrue(evaluate({**TRACE, "cost_usd_micros": 0}, limits)["passed"])

    def test_missing_cost_is_not_free(self):
        result = evaluate(TRACE, {**POLICY, "max_cost_usd_micros": 10})
        self.assertEqual(result["failures"], ["cost_usd_micros: not reported"])

    def test_status_and_budget_are_independent(self):
        result = evaluate({**TRACE, "status": "stopped"}, {**POLICY, "max_steps": 1})
        self.assertEqual(result["failures"], ["status: stopped", "steps: 2 > 1"])

    def test_invalid_inputs(self):
        for run in (
            {"steps": "read"},
            {"steps": None},
            {"duration_ms": True},
            {"status": ""},
            {"duration_ms": -1},
            {"events": []},
        ):
            with self.subTest(run=run), self.assertRaises((ValueError, TypeError)):
                evaluate({**TRACE, **run}, POLICY)

    def test_rejects_bad_policy_instead_of_skipping_a_rule(self):
        for extra in (
            {"forbidden": ["read"]},
            {"max_step": 3},
            {"required_order": []},
            {"max_steps": False},
        ):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                evaluate(TRACE, {**POLICY, **extra})

    def test_agentforge_keeps_revision_and_collapses_adjacent_events(self):
        run = json.loads((EXAMPLES / "agentforge-run.json").read_text())
        policy = json.loads((EXAMPLES / "agentforge-policy.json").read_text())
        report = evaluate(run, policy)
        self.assertTrue(report["passed"])
        self.assertEqual(report["metrics"]["steps"], 7)
        self.assertEqual(report["metrics"]["duration_ms"], 16050)
        self.assertNotIn("message", json.dumps(report))

    def test_invalid_elapsed_time(self):
        for elapsed in (True, -1, float("nan"), float("inf"), "100"):
            with self.subTest(elapsed=elapsed), self.assertRaises(ValueError):
                evaluate(
                    {
                        "id": "run",
                        "status": "completed",
                        "elapsed": elapsed,
                        "events": [],
                    },
                    POLICY,
                )


class CliTests(unittest.TestCase):
    def test_mixed_batch(self):
        output = StringIO()
        with redirect_stdout(output):
            code = main(
                [
                    str(EXAMPLES / "search-policy.json"),
                    str(EXAMPLES / "search-runs.json"),
                    "--json",
                ]
            )
        self.assertEqual(code, 1)
        batch = json.loads(output.getvalue())
        self.assertEqual(batch["passed"], 1)
        self.assertEqual(
            batch["runs"][1]["failures"],
            [
                "missing: read",
                "forbidden: publish",
                "duration_ms: 4210 > 4000",
                "cost_usd_micros: 22200 > 20000",
            ],
        )

    def test_stdin(self):
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "tracecheck",
                str(EXAMPLES / "agentforge-policy.json"),
                "-",
            ],
            input=(EXAMPLES / "agentforge-run.json").read_bytes(),
            capture_output=True,
            check=False,
            timeout=10,
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn(b"1/1 passed", result.stdout)

    def test_bad_path(self):
        error = StringIO()
        with redirect_stderr(error):
            code = main(
                [str(EXAMPLES / "missing.json"), str(EXAMPLES / "search-runs.json")]
            )
        self.assertEqual(code, 2)
        self.assertIn("tracecheck:", error.getvalue())
