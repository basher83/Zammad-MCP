"""Define and compose explicit validation plans."""

import subprocess
from collections.abc import Callable
from typing import Any

VERSIONS = ["3.11", "3.12", "3.13"]


def plan(
    reason: str,
    *,
    validate: str = "none",
    tests: str = "none",
    versions: list[str] | None = None,
    bandit: bool = False,
    audits: list[str] | None = None,
    audit_scope: str = "both",
    docker: bool = False,
    tools: set[str] | None = None,
    docs: bool = False,
) -> dict[str, Any]:
    """Return the explicit contract for selected and skipped jobs.

    Args:
        reason: Human-readable classification.
        validate: Optional. Lint/build mode.
        tests: Optional. Full, smoke, or none.
        versions: Optional. Selected interpreter versions.
        bandit: Optional. Whether static security analysis is needed.
        audits: Optional. Interpreters for dependency audits.
        audit_scope: Optional. Both dependency scopes or dev only.
        docker: Optional. Whether a container build is needed.
        tools: Optional. Changed local tools to install and exercise.
        docs: Optional. Whether to check Markdown changes.
    Returns:
        JSON-compatible plan; test matrix defaults to a nonempty placeholder.
    """
    return {
        "reason": reason,
        "validate": validate,
        "tests": tests,
        "versions": versions or ["3.13"],
        "bandit": bandit,
        "audits": audits or [],
        "audit_scope": audit_scope,
        "docker": docker,
        "tools": sorted(tools or set()),
        "docs": docs,
    }


def full(reason: str, *, docker: bool = True, tools: set[str] | None = None) -> dict[str, Any]:
    """Select all established application gates without duplicating pytest.

    Args:
        reason: Explanation for the full route.
        docker: Optional. Whether container inputs may be affected.
        tools: Optional. Known changed local tools.
    Returns:
        Full plan for supported Python versions and applicable container build.
    """
    return plan(
        reason,
        validate="full",
        tests="full",
        versions=VERSIONS,
        bandit=True,
        audits=VERSIONS,
        docker=docker,
        tools=tools,
    )


def union(plans: list[dict[str, Any]]) -> dict[str, Any]:
    """Compose separate change classes without weakening their checks.

    Args:
        plans: Plans for every changed input class.
    Returns:
        Union of selected work, with full modes taking precedence.
    """
    modes = {p["validate"] for p in plans} - {"none"}
    validate = "full" if len(modes) > 1 else next(iter(modes), "none")
    test_modes = {p["tests"] for p in plans}
    tests = "full" if "full" in test_modes else ("smoke" if "smoke" in test_modes else "none")
    versions = sorted({v for p in plans if p["tests"] != "none" for v in p["versions"]})
    audits = sorted({v for p in plans for v in p["audits"]})
    tools = {t for p in plans for t in p["tools"]}
    return plan(
        "; ".join(p["reason"] for p in plans),
        validate=validate,
        tests=tests,
        versions=versions,
        bandit=any(p["bandit"] for p in plans),
        audits=audits,
        audit_scope="both" if any(p["audits"] and p["audit_scope"] == "both" for p in plans) else "dev",
        docker=any(p["docker"] for p in plans),
        tools=tools,
        docs=any(p["docs"] for p in plans),
    )


def safe_plan(classifier: Callable[..., dict[str, Any]], *args: Any) -> dict[str, Any]:
    """Fall back for one unreadable change class without discarding other known checks.

    Args:
        classifier: Change-class classifier.
        *args: Classifier inputs.
    Returns:
        The class plan or full application validation if its evidence is unreadable.
    """
    try:
        return classifier(*args)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.CalledProcessError) as error:
        return full(f"class evidence unavailable ({type(error).__name__})")
