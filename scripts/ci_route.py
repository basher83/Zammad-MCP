"""Classify the tested Git diff; unrecognized or unavailable evidence runs full CI."""

import json
import os
import re
import subprocess
from typing import Any

from scripts.ci_inputs import (
    LOCAL_TOOLS,
    MISE_FILES,
    PYTHON_FILES,
    action_pins_only,
    git,
    ruff_only,
    toml_at,
    tool_changes,
)
from scripts.ci_plan import VERSIONS, full, plan, safe_plan, union

PR_MERGE_PARENT_COUNT = 2
WORKFLOWS = frozenset(
    {
        ".github/workflows/tests.yml",
        ".github/workflows/security-scan.yml",
        ".github/workflows/docker-publish.yml",
        ".github/workflows/container-build.yml",
    }
)
DOCKER = frozenset({"Dockerfile", ".dockerignore", "docker-compose.yml"})
ROOT_DOCS = frozenset({"README.md", "CHANGELOG.md", "CONTRIBUTING.md", "SECURITY.md", "ARCHITECTURE.md", "AGENTS.md"})


def local_tools(base: str, head: str) -> dict[str, Any]:
    """Separate local tool versions/artifacts from CI's Python and uv.

    Args:
        base: Base tree ref.
        head: Head tree ref.
    Returns:
        Selected tool, interpreter, or full validation plan.
    Raises:
        ValueError: Unreadable or ambiguous tool metadata.
    """
    changed = tool_changes(base, head)
    if changed is None:
        return full("unrecognized mise changes")
    smoke = changed & LOCAL_TOOLS
    if "uv" in changed or "prek" in changed:
        return full("uv or checkout-hook environment changed", docker=False, tools=smoke)
    if "python" not in changed:
        return plan("local tool pins/lock only", tools=smoke)
    old, new = (toml_at(ref, "mise.toml")["tools"]["python"] for ref in (base, head))
    if not all(re.fullmatch(r"3\.13\.\d+", value) for value in (old, new)):
        return full("unrecognized Python interpreter change", tools=smoke)
    return plan(
        "CI Python 3.13 patch/artifact", validate="full", tests="full", bandit=True, audits=["3.13"], tools=smoke
    )


def workflows(base: str, head: str, paths: set[str]) -> dict[str, Any]:
    """Exercise changed pinned actions in their owning workflow.

    Args:
        base: Base tree ref.
        head: Head tree ref.
        paths: Changed workflow files.
    Returns:
        Selected workflow smoke plan or full application checks.
    Raises:
        subprocess.CalledProcessError: Workflow evidence unavailable.
    """
    if not all(action_pins_only(base, head, path) for path in paths):
        return full("workflow logic or unknown workflow changes")
    tests = ".github/workflows/tests.yml" in paths
    security = ".github/workflows/security-scan.yml" in paths
    docker = bool(paths & {".github/workflows/docker-publish.yml", ".github/workflows/container-build.yml"})
    return plan(
        "action pins only",
        validate="full" if tests else "none",
        tests="smoke" if tests else "none",
        bandit=security,
        audits=["3.13"] if security else None,
        docker=docker,
    )


def python_dependencies(base: str, head: str) -> dict[str, Any]:
    """Select a dev-only audit only for a proven Ruff-only dependency update.

    Args:
        base: Tested base tree.
        head: Tested head tree.
    Returns:
        Ruff-only or full validation plan.
    """
    if ruff_only(base, head):
        return plan("Ruff-only declared/locked dev dependency", validate="ruff", audits=VERSIONS, audit_scope="dev")
    return full("Python dependency or project policy changed")


def classify_paths(base: str, head: str, paths: set[str]) -> dict[str, Any]:
    """Combine known classes and require full application checks for unknown inputs.

    Args:
        base: Base tree ref.
        head: Head tree ref.
        paths: Changed paths.
    Returns:
        Combined validation plan.
    """
    if not paths:
        return full("empty diff: conservative fallback")
    docs = {path for path in paths if path in ROOT_DOCS or (path.startswith("docs/") and path.endswith(".md"))}
    known = docs | MISE_FILES | PYTHON_FILES | WORKFLOWS | DOCKER
    plans = [full("runtime or unrecognized paths")] if paths - known else []
    if docs:
        plans.append(plan("documentation", validate="build" if "README.md" in docs else "none", docs=True))
    if paths & MISE_FILES:
        plans.append(safe_plan(local_tools, base, head))
    if paths & DOCKER:
        plans.append(plan("container inputs only", docker=True))
    if paths & WORKFLOWS:
        plans.append(safe_plan(workflows, base, head, paths & WORKFLOWS))
    if paths & PYTHON_FILES:
        plans.append(safe_plan(python_dependencies, base, head))
    return union(plans)


def classify(base: str, head: str) -> dict[str, Any]:
    """Compare tested tree pairs; fall back for unreadable data.

    Args:
        base: Base tree ref.
        head: Head tree ref.
    Returns:
        Selected or conservative full plan.
    """
    try:
        paths = set(git("diff", "--name-only", "--no-renames", "-z", base, head).decode().rstrip("\0").split("\0"))
        result = classify_paths(base, head, paths - {""})
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.CalledProcessError) as error:
        return full(f"diff/parse unavailable ({type(error).__name__})")
    return result


def event_plan(event: str, before: str, expected_head: str, pr_head: str) -> dict[str, Any]:
    """Inspect the actual tested tree, not a mutable branch.

    Args:
        event: GitHub event name.
        before: Push's before SHA.
        expected_head: GitHub's tested SHA.
        pr_head: Pull request head SHA.
    Returns:
        Selected or conservative full validation plan.
    """
    try:
        head = git("rev-parse", "HEAD").decode().strip()
        if head != expected_head:
            return full("checkout SHA mismatch")
        if event == "pull_request":
            parents = git("show", "-s", "--format=%P", head).decode().split()
            if len(parents) != PR_MERGE_PARENT_COUNT or parents[1] != pr_head:
                return full("PR merge parents unavailable or mismatched")
            return classify(parents[0], head)
        if event == "push" and re.fullmatch(r"[0-9a-f]{40}", before) and set(before) != {"0"}:
            return classify(before, head)
    except (OSError, ValueError, subprocess.CalledProcessError):
        return full("event Git objects unavailable")
    return full("manual or unknown event")


def main() -> None:
    """Write the full plan plus explicit per-job Actions outputs."""
    result = event_plan(
        os.environ["GITHUB_EVENT_NAME"],
        os.environ.get("BEFORE", ""),
        os.environ["GITHUB_SHA"],
        os.environ.get("PR_HEAD", ""),
    )
    # Main publication remains a separate, unchanged policy. No duplicate PR-style container build there.
    result["docker"] = result["docker"] and os.environ["GITHUB_EVENT_NAME"] != "push"
    print(json.dumps(result, indent=2))
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        for key, value in result.items():
            text = value if isinstance(value, str) else json.dumps(value, separators=(",", ":"))
            output.write(f"{key}={text}\n")
        output.write(f"plan={json.dumps(result, separators=(',', ':'))}\n")
        output.write(f"tool_args={' '.join(result['tools'])}\n")
        output.write(f"audit_matrix={json.dumps(result['audits'] or ['3.13'])}\n")


if __name__ == "__main__":
    main()
