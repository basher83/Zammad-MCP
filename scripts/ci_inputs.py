"""Small, dependency-free semantic comparisons used by the CI router."""

import copy
import re
import subprocess
from typing import Any

import tomllib

LOCAL_TOOLS = frozenset({"eza", "fd", "rg", "git-cliff", "hk", "prek", "shellcheck"})
CI_TOOLS = LOCAL_TOOLS | {"python", "uv"}
MISE_FILES = frozenset({"mise.toml", "mise.lock"})
PYTHON_FILES = frozenset({"pyproject.toml", "uv.lock"})


def git(*args: str) -> bytes:
    """Read the actual Git objects, not working-tree or PR-title guesses."""
    return subprocess.check_output(["git", *args], stderr=subprocess.PIPE)


def toml_at(ref: str, path: str) -> dict[str, Any]:
    """Read a versioned TOML document."""
    return tomllib.loads(git("show", f"{ref}:{path}").decode())


def changed_keys(before: dict[str, Any], after: dict[str, Any]) -> set[str]:
    """Return added, removed, or unequal keys."""
    return {key for key in before.keys() | after.keys() if before.get(key) != after.get(key)}


def tool_changes(base: str, head: str) -> set[str] | None:
    """Only recognize changes to named tool entries, including locked artifacts."""
    changed: set[str] = set()
    for path in sorted(MISE_FILES):
        before, after = toml_at(base, path), toml_at(head, path)
        old, new = before.pop("tools"), after.pop("tools")
        if before != after or old.keys() != new.keys():
            return None
        changed |= changed_keys(old, new)
    return changed if changed and changed <= CI_TOOLS else None


def without_ruff_requirement(project: dict[str, Any]) -> dict[str, Any]:
    """Remove precisely one direct Ruff requirement, rejecting an ambiguous layout."""
    result = copy.deepcopy(project)
    dev = result["dependency-groups"]["dev"]
    matches = [item for item in dev if isinstance(item, str) and re.match(r"^ruff(?=[<>=!~;\s]|$)", item)]
    if len(matches) != 1:
        raise ValueError("ambiguous Ruff requirement")
    dev.remove(matches[0])
    return result


def contains_ruff_reference(value: Any) -> bool:
    """A remaining package dependency on Ruff makes its reachability uncertain."""
    if isinstance(value, dict):
        return value.get("name") == "ruff" or any(contains_ruff_reference(item) for item in value.values())
    if isinstance(value, list):
        return any(contains_ruff_reference(item) for item in value)
    return False


def without_ruff_lock(lock: dict[str, Any]) -> dict[str, Any]:
    """Remove Ruff's package and root dev requirement only, not its dependencies."""
    result = copy.deepcopy(lock)
    packages = result["package"]
    ruff = [entry for entry in packages if entry["name"] == "ruff"]
    roots = [entry for entry in packages if entry["name"] == "mcp-zammad"]
    if len(ruff) != 1 or len(roots) != 1 or ruff[0].get("dependencies"):
        raise ValueError("ambiguous Ruff lock entry")
    packages.remove(ruff[0])
    dev = roots[0]["metadata"]["requires-dev"]["dev"]
    requirements = [entry for entry in dev if entry["name"] == "ruff"]
    if len(requirements) != 1:
        raise ValueError("ambiguous Ruff lock requirement")
    dev.remove(requirements[0])
    declared = roots[0].get("dev-dependencies", {}).get("dev", [])
    declared[:] = [item for item in declared if item.get("name") != "ruff"]
    if contains_ruff_reference(result):
        raise ValueError("Ruff may be reachable outside its direct dev requirement")
    return result


def ruff_only(base: str, head: str) -> bool:
    """Prove no other package, root metadata, or project policy changed."""
    a, b = (toml_at(ref, "pyproject.toml") for ref in (base, head))
    x, y = (toml_at(ref, "uv.lock") for ref in (base, head))
    return without_ruff_requirement(a) == without_ruff_requirement(b) and without_ruff_lock(x) == without_ruff_lock(y)


# Only SHA/comment replacements for the same action in the same location are
# eligible for narrow workflow validation. Do not normalize arbitrary YAML.
PIN = re.compile(r"^([ \t]*(?:- )?uses:[ \t]+[A-Za-z0-9_.\-/]+@)[0-9a-f]{40}([ \t]*(?:#.*)?)$", re.M)


def normalized_workflow(ref: str, path: str) -> str:
    """Normalize known immutable SHA pins plus their explanatory comments."""
    source = git("show", f"{ref}:{path}").decode()
    source = PIN.sub(r"\1PIN", source)
    return re.sub(
        r'(uses: jdx/mise-action@PIN\n[ \t]+with:\n[ \t]+version: )"[0-9]+\.[0-9]+\.[0-9]+"', r'\1"VERSION"', source
    )


def action_pins_only(base: str, head: str, path: str) -> bool:
    """A structural edit or a removed action cannot qualify as a pin-only bump."""
    a, b = (normalized_workflow(ref, path) for ref in (base, head))
    return a == b
