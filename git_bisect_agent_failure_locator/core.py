"""Binary-search bisection engine for agent prompt, schema, and config regressions."""
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple


class BisectError(ValueError):
    """Raised when commit history or bisection preconditions are invalid."""


@dataclass(frozen=True)
class CommitSnapshot:
    """Ordered commit record with changed agent component and config/eval artifacts."""

    sha: str
    message: str
    changed_component: str
    artifacts: Dict[str, Any] = field(default_factory=dict)
    author: str = "ci-bot"

    def __post_init__(self) -> None:
        if not self.sha or not isinstance(self.sha, str):
            raise BisectError("CommitSnapshot.sha must be a non-empty string")
        if not self.changed_component:
            raise BisectError(f"CommitSnapshot {self.sha} requires changed_component")


@dataclass(frozen=True)
class BisectStep:
    """Single probe recorded during binary search bisection."""

    step: int
    index: int
    sha: str
    verdict: str
    low_index: int
    high_index: int

    def to_dict(self) -> Dict[str, Any]:
        return {
            "step": self.step,
            "index": self.index,
            "sha": self.sha,
            "verdict": self.verdict,
            "low_index": self.low_index,
            "high_index": self.high_index,
        }


@dataclass(frozen=True)
class ArtifactDiff:
    """Changed artifact key between the last good commit and first bad commit."""

    key: str
    before: Any
    after: Any

    def to_dict(self) -> Dict[str, Any]:
        return {"key": self.key, "before": self.before, "after": self.after}


@dataclass(frozen=True)
class BisectResult:
    """Final regression localization report."""

    culprit_sha: str
    culprit_index: int
    culprit_message: str
    culprit_component: str
    last_good_sha: str
    evaluations_run: int
    skipped_shas: Tuple[str, ...]
    steps: Tuple[BisectStep, ...]
    artifact_diffs: Tuple[ArtifactDiff, ...]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "culprit_sha": self.culprit_sha,
            "culprit_index": self.culprit_index,
            "culprit_message": self.culprit_message,
            "culprit_component": self.culprit_component,
            "last_good_sha": self.last_good_sha,
            "evaluations_run": self.evaluations_run,
            "skipped_shas": list(self.skipped_shas),
            "steps": [s.to_dict() for s in self.steps],
            "artifact_diffs": [d.to_dict() for d in self.artifact_diffs],
        }


def _diff_artifacts(before: Dict[str, Any], after: Dict[str, Any]) -> Tuple[ArtifactDiff, ...]:
    keys = sorted(set(before.keys()) | set(after.keys()))
    diffs = [
        ArtifactDiff(key=k, before=before.get(k), after=after.get(k))
        for k in keys
        if before.get(k) != after.get(k)
    ]
    return tuple(diffs)


def _pick_non_skipped_probe(
    low: int,
    high: int,
    skipped: set,
) -> Optional[int]:
    """Select midpoint in (low, high) not in skipped, expanding outward if needed."""
    mid = (low + high) // 2
    if low < mid < high and mid not in skipped:
        return mid
    max_offset = high - low
    for offset in range(1, max_offset):
        for cand in (mid - offset, mid + offset):
            if low < cand < high and cand not in skipped:
                return cand
    return None


def bisect_commit_history(
    commits: Sequence[CommitSnapshot],
    evaluator: Callable[[CommitSnapshot], str],
    good_index: int = 0,
    bad_index: Optional[int] = None,
) -> BisectResult:
    """Locate the first bad commit using binary search with skip recovery."""
    if len(commits) < 2:
        raise BisectError("At least 2 commits are required for bisection")

    seen_shas = set()
    for c in commits:
        if c.sha in seen_shas:
            raise BisectError(f"Duplicate commit SHA: {c.sha}")
        seen_shas.add(c.sha)

    if bad_index is None:
        bad_index = len(commits) - 1
    if not (0 <= good_index < bad_index < len(commits)):
        raise BisectError("Indices must satisfy 0 <= good_index < bad_index < len(commits)")

    steps: List[BisectStep] = []
    skipped_indices: set = set()
    skipped_shas: List[str] = []
    eval_count = 0

    def run_eval(idx: int) -> str:
        nonlocal eval_count
        eval_count += 1
        verdict = evaluator(commits[idx])
        if verdict not in {"good", "bad", "skip"}:
            raise BisectError(f"Evaluator returned invalid verdict '{verdict}' for {commits[idx].sha}")
        return verdict

    v_good = run_eval(good_index)
    steps.append(BisectStep(len(steps) + 1, good_index, commits[good_index].sha, v_good, good_index, bad_index))
    if v_good != "good":
        raise BisectError(f"Baseline commit {commits[good_index].sha} is not 'good' (got '{v_good}')")

    v_bad = run_eval(bad_index)
    steps.append(BisectStep(len(steps) + 1, bad_index, commits[bad_index].sha, v_bad, good_index, bad_index))
    if v_bad != "bad":
        raise BisectError(f"Head commit {commits[bad_index].sha} is not 'bad' (got '{v_bad}')")

    low = good_index
    high = bad_index

    while high - low > 1:
        probe = _pick_non_skipped_probe(low, high, skipped_indices)
        if probe is None:
            break
        verdict = run_eval(probe)
        steps.append(BisectStep(len(steps) + 1, probe, commits[probe].sha, verdict, low, high))
        if verdict == "good":
            low = probe
        elif verdict == "bad":
            high = probe
        else:
            skipped_indices.add(probe)
            skipped_shas.append(commits[probe].sha)

    culprit = commits[high]
    last_good = commits[low]
    return BisectResult(
        culprit_sha=culprit.sha,
        culprit_index=high,
        culprit_message=culprit.message,
        culprit_component=culprit.changed_component,
        last_good_sha=last_good.sha,
        evaluations_run=eval_count,
        skipped_shas=tuple(skipped_shas),
        steps=tuple(steps),
        artifact_diffs=_diff_artifacts(last_good.artifacts, culprit.artifacts),
    )


def build_rule_evaluator(rule: Dict[str, Any]) -> Callable[[CommitSnapshot], str]:
    """Create a deterministic local evaluator from declarative artifact rules."""
    min_pass_rate = rule.get("min_pass_rate")
    required_flags = rule.get("required_flags", {})
    skip_shas = set(rule.get("skip_shas", []))

    def evaluate(commit: CommitSnapshot) -> str:
        if commit.sha in skip_shas or commit.artifacts.get("build_status") == "broken":
            return "skip"
        if min_pass_rate is not None:
            rate = commit.artifacts.get("eval_pass_rate")
            if rate is not None and float(rate) < float(min_pass_rate):
                return "bad"
        for k, expected in required_flags.items():
            if commit.artifacts.get(k) != expected:
                return "bad"
        return "good"

    return evaluate


def bisect_from_payload(payload: Dict[str, Any]) -> BisectResult:
    """Run commit bisection from a JSON payload dict."""
    if not isinstance(payload, dict):
        raise BisectError("Payload must be a JSON object")
    raw_commits = payload.get("commits")
    if not isinstance(raw_commits, list) or len(raw_commits) < 2:
        raise BisectError("Payload must contain at least 2 commits")
    commits = [
        CommitSnapshot(
            sha=str(c["sha"]),
            message=str(c.get("message", "")),
            changed_component=str(c.get("changed_component", "unknown")),
            artifacts=dict(c.get("artifacts", {})),
            author=str(c.get("author", "ci-bot")),
        )
        for c in raw_commits
    ]
    evaluator = build_rule_evaluator(dict(payload.get("rule", {})))
    return bisect_commit_history(
        commits,
        evaluator=evaluator,
        good_index=int(payload.get("good_index", 0)),
        bad_index=int(payload["bad_index"]) if payload.get("bad_index") is not None else None,
    )
