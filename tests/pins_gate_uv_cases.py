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


FLOW_HOOK = (
    "{id: uv-sync, name: Duplicate sync, language: system, entry: uv sync --no-active --locked, "
    "always_run: true, pass_filenames: false, stages: [post-checkout, post-merge, post-rewrite]}"
)


def _append_layout(repo: Path, layout: str) -> None:
    """Append an unsupported repo or hook layout to the canonical fixture.

    Args:
        repo: Fixture repository root.
        layout: Additional YAML text.
    """
    replace(repo, ".pre-commit-config.yaml", PRE_COMMIT, PRE_COMMIT + layout)


def _add_uv_setting(repo: Path, setting: str) -> None:
    """Add an extra setting to the canonical uv-sync hook.

    Args:
        repo: Fixture repository root.
        setting: YAML key and value at the hook field level.
    """
    replace(repo, ".pre-commit-config.yaml", PRE_COMMIT, PRE_COMMIT + f"        {setting}\n")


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
    "duplicate flow-style hook": (
        lambda r: _append_layout(r, f"      - {FLOW_HOOK}\n"),
        "uv-sync",
    ),
    "duplicate flow-style hook in second repo": (
        lambda r: _append_layout(r, f"  - repo: local\n    hooks:\n      - {FLOW_HOOK}\n"),
        "uv-sync",
    ),
    "duplicate flow-style repo": (
        lambda r: _append_layout(r, f"  - {{repo: local, hooks: [{FLOW_HOOK}]}}\n"),
        "uv-sync",
    ),
    "duplicate flow-style hooks list": (
        lambda r: _append_layout(r, f"  - repo: local\n    hooks: [{FLOW_HOOK}]\n"),
        "uv-sync",
    ),
    "duplicate indentless hooks list": (
        lambda r: _append_layout(r, f"  - repo: local\n    hooks:\n    - {FLOW_HOOK}\n"),
        "uv-sync",
    ),
    "duplicate escaped double-quoted ID": (
        lambda r: _append_duplicate(r, r'"uv-\u0073ync"'),
        "uv-sync",
    ),
    "duplicate quoted id key": (
        lambda r: _append_layout(r, '      - "id": uv-sync\n        entry: uv sync\n'),
        "uv-sync",
    ),
    "uv hook extra args": (lambda r: _add_uv_setting(r, "args: [--help]"), "uv-sync"),
    "uv hook extra args with spaced key": (lambda r: _add_uv_setting(r, "args : [--help]"), "uv-sync"),
    "uv hook extra files filter": (lambda r: _add_uv_setting(r, "files: ^never-match$"), "uv-sync"),
    "uv hook extra execution property": (lambda r: _add_uv_setting(r, "verbose: true"), "uv-sync"),
}
