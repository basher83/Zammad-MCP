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
    """Read actual Git objects, not working-tree or PR-title guesses.

    Args:
        *args: Arguments to Git.
    Returns:
        Raw output bytes.
    Raises:
        subprocess.CalledProcessError: Git could not read the object.
    """
    return subprocess.check_output(["git", *args], stderr=subprocess.PIPE)


def toml_at(ref: str, path: str) -> dict[str, Any]:
    """Read a versioned TOML document.

    Args:
        ref: Commit or tree ref.
        path: Repository-relative TOML path.
    Returns:
        Parsed TOML table.
    Raises:
        subprocess.CalledProcessError: Object unavailable.
        ValueError: TOML or encoding invalid.
    """
    return tomllib.loads(git("show", f"{ref}:{path}").decode())


def changed_keys(before: dict[str, Any], after: dict[str, Any]) -> set[str]:
    """Find added, removed, or unequal keys.

    Args:
        before: Original table.
        after: Updated table.
    Returns:
        Keys whose values differ or are absent on one side.
    """
    return {key for key in before.keys() | after.keys() if before.get(key) != after.get(key)}


def tool_changes(base: str, head: str) -> set[str] | None:
    """Recognize changes only to named tool entries and locked artifacts.

    Args:
        base: Base tree ref.
        head: Head tree ref.
    Returns:
        Changed known tool keys, or None for unrecognized changes.
    Raises:
        ValueError: Invalid TOML.
        KeyError: Missing tools table.
        subprocess.CalledProcessError: Object unavailable.
    """
    changed: set[str] = set()
    for path in sorted(MISE_FILES):
        before, after = toml_at(base, path), toml_at(head, path)
        old, new = before.pop("tools"), after.pop("tools")
        if before != after or old.keys() != new.keys():
            return None
        changed |= changed_keys(old, new)
    return changed if changed and changed <= CI_TOOLS else None


def without_ruff_requirement(project: dict[str, Any]) -> dict[str, Any]:
    """Remove precisely one direct Ruff requirement from a copy.

    Args:
        project: Parsed project metadata.
    Returns:
        Project with only the direct Ruff dev requirement removed.
    Raises:
        ValueError: Ambiguous Ruff requirement.
        KeyError: Missing dev group.
    """
    result = copy.deepcopy(project)
    dev = result["dependency-groups"]["dev"]
    matches = [item for item in dev if isinstance(item, str) and re.match(r"^ruff(?=[<>=!~;\s]|$)", item)]
    if len(matches) != 1:
        raise ValueError("ambiguous Ruff requirement")
    dev.remove(matches[0])
    return result


def contains_ruff_reference(value: Any) -> bool:
    """Detect remaining package references to Ruff conservatively.

    Args:
        value: Nested lock data.
    Returns:
        True if a package name refers to Ruff.
    """
    if isinstance(value, dict):
        return value.get("name") == "ruff" or any(contains_ruff_reference(item) for item in value.values())
    if isinstance(value, list):
        return any(contains_ruff_reference(item) for item in value)
    return False


def without_ruff_lock(lock: dict[str, Any]) -> dict[str, Any]:
    """Remove Ruff's package and root dev requirement only.

    Args:
        lock: Parsed lock data.
    Returns:
        Lock with only the proven direct dev package removed.
    Raises:
        ValueError: Ambiguous or non-dev Ruff reachability.
        KeyError: Missing lock structure.
    """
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
    """Prove no other package or project policy changed.

    Args:
        base: Base tree ref.
        head: Head tree ref.
    Returns:
        True only if the normalized project and lock match.
    Raises:
        ValueError: Invalid or ambiguous TOML/lock data.
        KeyError: Missing lock or project structure.
        subprocess.CalledProcessError: Object unavailable.
    """
    a, b = (toml_at(ref, "pyproject.toml") for ref in (base, head))
    x, y = (toml_at(ref, "uv.lock") for ref in (base, head))
    return without_ruff_requirement(a) == without_ruff_requirement(b) and without_ruff_lock(x) == without_ruff_lock(y)


# Only SHA/comment replacements for the same action in the same location are
# eligible for narrow workflow validation. Do not normalize arbitrary YAML.
PIN = re.compile(r"^([ \t]*(?:- )?uses:[ \t]+[A-Za-z0-9_.\-/]+@)[0-9a-f]{40}([ \t]*(?:#.*)?)$", re.M)


def normalized_workflow(ref: str, path: str) -> str:
    """Normalize known immutable SHA pins and explanatory comments.

    Args:
        ref: Tree ref.
        path: Workflow path.
    Returns:
        Workflow text with only recognized pins normalized.
    Raises:
        subprocess.CalledProcessError: Workflow missing or unreadable.
    """
    source = git("show", f"{ref}:{path}").decode()
    source = PIN.sub(r"\1PIN", source)
    return re.sub(
        r'(uses: jdx/mise-action@PIN\n[ \t]+with:\n[ \t]+version: )"[0-9]+\.[0-9]+\.[0-9]+"', r'\1"VERSION"', source
    )


def action_pins_only(base: str, head: str, path: str) -> bool:
    """Reject structural edits and action identity changes as pin-only bumps.

    Args:
        base: Base tree ref.
        head: Head tree ref.
        path: Workflow path.
    Returns:
        True if only recognized action or mise version pins differ.
    Raises:
        subprocess.CalledProcessError: Workflow missing or unreadable.
    """
    a, b = (normalized_workflow(ref, path) for ref in (base, head))
    return a == b
