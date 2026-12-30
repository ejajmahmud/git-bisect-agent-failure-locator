"""CLI entrypoint for git-bisect-agent-failure-locator."""
import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from .core import BisectError, bisect_from_payload


def _demo_payload() -> Dict[str, Any]:
    return {
        "rule": {"min_pass_rate": 0.85, "required_flags": {"strict_json_schema": True}},
        "commits": [
            {"sha": "a10001", "message": "baseline agent v1", "changed_component": "prompt", "artifacts": {"eval_pass_rate": 0.94, "strict_json_schema": True}},
            {"sha": "a10002", "message": "update README badges", "changed_component": "docs", "artifacts": {"eval_pass_rate": 0.94, "strict_json_schema": True}},
            {"sha": "a10003", "message": "refactor retry jitter", "changed_component": "runtime", "artifacts": {"eval_pass_rate": 0.92, "strict_json_schema": True}},
            {"sha": "a10004", "message": "wip broken test build", "changed_component": "ci", "artifacts": {"build_status": "broken"}},
            {"sha": "a10005", "message": "relax tool schema additionalProperties", "changed_component": "tool_schema", "artifacts": {"eval_pass_rate": 0.68, "strict_json_schema": False}},
            {"sha": "a10006", "message": "bump model temperature", "changed_component": "model_config", "artifacts": {"eval_pass_rate": 0.66, "strict_json_schema": False}},
            {"sha": "a10007", "message": "add telemetry span tag", "changed_component": "telemetry", "artifacts": {"eval_pass_rate": 0.65, "strict_json_schema": False}},
        ],
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="git-bisect-agent-failure-locator",
        description="Binary-search agent commit histories to locate prompt, schema, or config regressions.",
    )
    parser.add_argument("--demo", action="store_true", help="Run built-in commit regression bisect demo")
    parser.add_argument("--input", type=str, help="Path to JSON payload with commits and rule")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args(argv)

    if args.demo:
        res = bisect_from_payload(_demo_payload())
        if args.json:
            print(json.dumps({"demo": True, **res.to_dict()}, indent=2))
        else:
            print(
                f"culprit={res.culprit_sha} component={res.culprit_component} "
                f"evals={res.evaluations_run} skipped={list(res.skipped_shas)}"
            )
        return 0

    if not args.input:
        parser.error("Provide --input <path> or --demo")

    try:
        payload = json.loads(Path(args.input).read_text(encoding="utf-8"))
        res = bisect_from_payload(payload)
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError, BisectError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(res.to_dict(), indent=2))
    else:
        print(
            f"culprit={res.culprit_sha} component={res.culprit_component} "
            f"evals={res.evaluations_run}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
