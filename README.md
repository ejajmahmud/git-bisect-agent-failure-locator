# Git Bisect Agent Failure Locator ⚡

<p align="center">
  <img src="assets/architecture.svg" alt="Git Bisect Agent Failure Locator Architecture" width="100%">
</p>

<p align="center">
  <a href="https://github.com/ejajmahmud/git-bisect-agent-failure-locator/releases"><img src="https://img.shields.io/github/v/release/ejajmahmud/git-bisect-agent-failure-locator?color=blue&label=version" alt="GitHub release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.9+-3776AB.svg?style=flat&logo=python&logoColor=white" alt="Python 3.9+"></a>
  <a href="https://github.com/ejajmahmud/git-bisect-agent-failure-locator/actions"><img src="https://img.shields.io/badge/tests-passing-brightgreen.svg" alt="Tests"></a>
</p>

**Git Bisect Agent Failure Locator** is a production-ready developer tool and connector: Performs binary-search bisection over commit eval histories to pinpoint exact prompt, tool-schema, or config regression commits.

---

## 🚀 Problem Statement

When an agent eval suite degrades over dozens of commits touching system prompts, tool schemas, and model settings, linear re-evaluation wastes CI budget instead of bisecting in O(log N).

---

## ⚡ Architecture Flow

```mermaid
flowchart LR
    Commits["Ordered Commit Snapshots"] --> Pre["Baseline Good / Head Bad Guard"]
    Pre --> Mid["Binary Midpoint Selector"]
    Mid --> Eval["Deterministic Local Evaluator"]
    Eval -->|"good / bad / skip"| Mid
    Mid --> Blame["First Bad Commit & Artifact Diff"]
```

---

## 📊 Performance Benchmarks

| Metric | Linear Commit Replay | Manual Prompt Diffing | Git Bisect Locator | Improvement |
|---|---|---|---|---|
| Evals on 64 Commits | Up to 64 full eval runs | Hours of guesswork | <= 6 deterministic steps | **>90% fewer CI eval runs** |
| Skipped/Broken Commits | Aborts bisect script | Manual step-over | Neighbor-pivot skip recovery | **Resilient to build skips** |
| Regression Attribution | Commit SHA only | Ad-hoc inspection | SHA + component + artifact diff | **Instant root-cause diff** |

---

## 🛠️ Installation & Quickstart

```bash
pip install git_bisect_agent_failure_locator
```

### Python API

```python
from git_bisect_agent_failure_locator import (
    CommitSnapshot,
    bisect_commit_history,
)

commits = [
    CommitSnapshot("c1", "init prompt", "prompt", {"max_steps": 8, "require_citations": True}),
    CommitSnapshot("c2", "bump timeout", "model_config", {"max_steps": 8, "require_citations": True}),
    CommitSnapshot("c3", "drop citation rule", "prompt", {"max_steps": 8, "require_citations": False}),
    CommitSnapshot("c4", "tune temp", "model_config", {"max_steps": 8, "require_citations": False}),
]
res = bisect_commit_history(commits, lambda c: "good" if c.artifacts.get("require_citations") else "bad")
print(res.culprit_sha, res.culprit_component, res.evaluations_run)
```

### CLI Usage

```bash
git-bisect-agent-failure-locator --help
```

---

## 📄 License

MIT License © 2026 Ejaj Mahmud
