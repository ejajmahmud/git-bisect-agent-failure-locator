import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from git_bisect_agent_failure_locator import (
    BisectError,
    CommitSnapshot,
    bisect_commit_history,
    build_rule_evaluator,
)
from git_bisect_agent_failure_locator.cli import main


class TestGitBisectAgentFailureLocator(unittest.TestCase):
    def _history(self, count: int = 16, bad_from: int = 11):
        commits = []
        for i in range(count):
            good = i < bad_from
            commits.append(
                CommitSnapshot(
                    sha=f"sha-{i:02d}",
                    message=f"commit {i}",
                    changed_component="prompt" if i == bad_from else "code",
                    artifacts={"eval_pass_rate": 0.95 if good else 0.60, "prompt_v": 1 if good else 2},
                )
            )
        return commits

    def test_locates_exact_regression_in_logarithmic_evals(self):
        commits = self._history(count=32, bad_from=21)
        ev = build_rule_evaluator({"min_pass_rate": 0.85})
        res = bisect_commit_history(commits, ev)
        self.assertEqual(res.culprit_sha, "sha-21")
        self.assertEqual(res.last_good_sha, "sha-20")
        self.assertEqual(res.culprit_component, "prompt")
        self.assertLessEqual(res.evaluations_run, 8)
        diff_keys = {d.key for d in res.artifact_diffs}
        self.assertIn("prompt_v", diff_keys)

    def test_handles_skipped_commits_without_aborting(self):
        commits = self._history(count=8, bad_from=5)
        ev = build_rule_evaluator({"min_pass_rate": 0.85, "skip_shas": ["sha-03", "sha-04"]})
        res = bisect_commit_history(commits, ev)
        self.assertEqual(res.culprit_sha, "sha-05")
        self.assertTrue(len(res.skipped_shas) >= 1)

    def test_invalid_baseline_or_head_raises_bisect_error(self):
        commits = self._history(count=4, bad_from=0)  # all bad
        ev = build_rule_evaluator({"min_pass_rate": 0.85})
        with self.assertRaises(BisectError):
            bisect_commit_history(commits, ev)

        all_good = self._history(count=4, bad_from=99)
        with self.assertRaises(BisectError):
            bisect_commit_history(all_good, ev)

    def test_duplicate_sha_and_invalid_verdict_rejected(self):
        c1 = CommitSnapshot("dup", "a", "prompt")
        c2 = CommitSnapshot("dup", "b", "prompt")
        with self.assertRaises(BisectError):
            bisect_commit_history([c1, c2], lambda _: "good")

        commits = self._history(count=3, bad_from=2)
        with self.assertRaises(BisectError):
            bisect_commit_history(commits, lambda _: "unknown")

    def test_subrange_bisection_with_explicit_indices(self):
        commits = self._history(count=10, bad_from=6)
        ev = build_rule_evaluator({"min_pass_rate": 0.85})
        res = bisect_commit_history(commits, ev, good_index=4, bad_index=8)
        self.assertEqual(res.culprit_sha, "sha-06")

    def test_cli_demo_and_input_file(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["--demo", "--json"])
        self.assertEqual(rc, 0)
        out = json.loads(buf.getvalue())
        self.assertTrue(out["demo"])
        self.assertEqual(out["culprit_sha"], "a10005")
        self.assertEqual(out["culprit_component"], "tool_schema")

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "bisect.json"
            p.write_text(
                json.dumps(
                    {
                        "rule": {"min_pass_rate": 0.8},
                        "commits": [
                            {"sha": "c1", "changed_component": "prompt", "artifacts": {"eval_pass_rate": 0.9}},
                            {"sha": "c2", "changed_component": "model_config", "artifacts": {"eval_pass_rate": 0.5}},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            out2 = io.StringIO()
            with redirect_stdout(out2):
                rc2 = main(["--input", str(p), "--json"])
            self.assertEqual(rc2, 0)
            self.assertEqual(json.loads(out2.getvalue())["culprit_sha"], "c2")


if __name__ == "__main__":
    unittest.main()
