"""Fail closed unless every selected job passed and every unused job skipped."""

import json
import os
from typing import Any


def expected_jobs(plan: dict[str, Any]) -> dict[str, bool]:
    """Map each CI plan field to its owning job."""
    if plan["validate"] not in {"none", "ruff", "build", "full"} or plan["tests"] not in {"none", "smoke", "full"}:
        raise ValueError("unrecognized validation mode")
    return {
        "route": True,
        "validate": plan["validate"] != "none",
        "tests": plan["tests"] != "none",
        "local-tools": bool(plan["tools"]),
        "security": plan["bandit"] or bool(plan["audits"]),
        "docker": plan["docker"],
    }


def failures(plan: dict[str, Any], results: dict[str, Any]) -> list[str]:
    """An unexpected skip, failure, cancellation, or missing result is a gate failure."""
    expected = expected_jobs(plan)
    return [
        f"{job}: expected {'success' if selected else 'skipped'}, got {results.get(job, {}).get('result', 'missing')}"
        for job, selected in expected.items()
        if results.get(job, {}).get("result") != ("success" if selected else "skipped")
    ]


def main() -> None:
    """Use the reported plan and actual GitHub needs results, not skipped-green semantics."""
    try:
        issues = failures(json.loads(os.environ["PLAN"]), json.loads(os.environ["RESULTS"]))
    except (ValueError, KeyError, TypeError) as error:
        raise SystemExit(f"CI gate: invalid or missing routing evidence: {error}") from error
    if issues:
        raise SystemExit("CI gate failed:\n" + "\n".join(issues))
    print("All selected checks passed; all unselected checks skipped.")


if __name__ == "__main__":
    main()
