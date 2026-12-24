"""Negative fixture mutations for the local uv-sync hook."""

from collections.abc import Callable
from pathlib import Path

from tests.pins_gate_support import PRE_COMMIT, replace


def _append_duplicate(
    repo: Path, hook_id: str, *, repo_header: str = "", entry: str = "uv sync --no-active --locked"
) -> None:
    """Append a second uv-sync hook, optionally in another local repo block.

    Args:
        repo: Fixture repository root.
        hook_id: Hook ID as it appears in YAML.
        repo_header: Optional second repo header and hooks list.
        entry: Command in the duplicate hook.
    """
    duplicate = (
        f"{repo_header}      - id: {hook_id}\n"
        "        name: Duplicate sync\n"
        f"        entry: {entry}\n"
        "        language: system\n"
        "        always_run: true\n"
        "        pass_filenames: false\n"
        "        stages: [post-checkout, post-merge, post-rewrite]\n"
    )
    replace(repo, ".pre-commit-config.yaml", PRE_COMMIT, PRE_COMMIT + duplicate)


UV_HOOK_BREAKS: dict[str, tuple[Callable[[Path], None], str]] = {
    "duplicate uv pin": (
        lambda r: replace(
            r, ".pre-commit-config.yaml", "repos:\n", "repos:\n  - repo: https://github.com/astral-sh/uv-pre-commit\n"
        ),
        "uv-pre-commit",
    ),
    "uv hook bypasses mise": (
        lambda r: replace(r, ".pre-commit-config.yaml", "mise exec -- uv sync", "uv sync"),
        "mise-pinned uv",
    ),
    "uv hook wrong stages": (
        lambda r: replace(r, ".pre-commit-config.yaml", "post-checkout, post-merge, post-rewrite", "post-checkout"),
        "stages",
    ),
    "uv hook missing stages": (
        lambda r: replace(
            r, ".pre-commit-config.yaml", "        stages: [post-checkout, post-merge, post-rewrite]\n", ""
        ),
        "stages",
    ),
    "uv hook skips empty changes": (
        lambda r: replace(r, ".pre-commit-config.yaml", "always_run: true", "always_run: false"),
        "always_run",
    ),
    "uv hook missing always_run": (
        lambda r: replace(r, ".pre-commit-config.yaml", "        always_run: true\n", ""),
        "always_run",
    ),
    "uv hook passes filenames": (
        lambda r: replace(r, ".pre-commit-config.yaml", "pass_filenames: false", "pass_filenames: true"),
        "pass_filenames",
    ),
    "uv hook missing pass_filenames": (
        lambda r: replace(r, ".pre-commit-config.yaml", "        pass_filenames: false\n", ""),
        "pass_filenames",
    ),
    "uv hook id missing": (
        lambda r: replace(r, ".pre-commit-config.yaml", "id: uv-sync", "id: other"),
        "uv-sync",
    ),
    "uv hook is not local": (
        lambda r: replace(r, ".pre-commit-config.yaml", "repo: local", "repo: https://example.invalid/hooks"),
        "uv-sync",
    ),
    "uv hook language is not system": (
        lambda r: replace(r, ".pre-commit-config.yaml", "language: system", "language: python"),
        "language",
    ),
    "uv hook stages only in a different hook": (
        lambda r: replace(
            r,
            ".pre-commit-config.yaml",
            "        stages: [post-checkout, post-merge, post-rewrite]",
            "      - id: other\n        stages: [post-checkout, post-merge, post-rewrite]",
        ),
        "stages",
    ),
    "uv hook entry only in a different hook": (
        lambda r: replace(
            r,
            ".pre-commit-config.yaml",
            "id: uv-sync\n",
            "id: uv-sync\n        entry: uv sync\n      - id: other\n",
        ),
        "mise-pinned uv",
    ),
    "duplicate double-quoted uv hook": (
        lambda r: _append_duplicate(r, '"uv-sync"'),
        "uv-sync",
    ),
    "duplicate single-quoted uv hook": (
        lambda r: _append_duplicate(r, "'uv-sync' # same hook"),
        "uv-sync",
    ),
    "duplicate otherwise-valid quoted uv hook": (
        lambda r: _append_duplicate(r, '"uv-sync"', entry="mise exec -- uv sync --no-active --locked"),
        "uv-sync",
    ),
    "duplicate hook in quoted local repo": (
        lambda r: _append_duplicate(r, "uv-sync", repo_header='  - repo: "local"\n    hooks:\n'),
        "uv-sync",
    ),
}
