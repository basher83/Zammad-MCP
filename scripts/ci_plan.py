"""Define and compose explicit validation plans."""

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
    """Return an explicit contract for every optional job; arrays never use an empty matrix."""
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
    """All established application gates, without repeating the test suite in validate."""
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
    """Compose independently understood change classes without weakening either."""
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
