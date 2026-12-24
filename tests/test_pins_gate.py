"""Contract tests for the version-pins gate (pre-commit hook and CI) in scripts/check-pins.sh.

Each failure must tell the reader, often an agent, what is wrong, why the rule exists and what to do instead.
"""

import shutil
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.pins_gate_support import busybox_grep_env, git, make_repo, replace, run_gate
from tests.pins_gate_uv_cases import UV_HOOK_BREAKS

pytestmark = pytest.mark.skipif(
    shutil.which("bash") is None or shutil.which("git") is None,
    reason="the pins gate is a bash script that reads the git index",
)

WORKFLOW_FILE = ".github/workflows/ci.yml"


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """Create a git repository whose pins follow every rule.

    Args:
        tmp_path: Temporary directory provided by pytest.

    Returns:
        The root of the new repository, with every file staged.
    """
    return make_repo(tmp_path)


def test_repository_that_follows_the_rules_passes(repo: Path) -> None:
    """A clean repository passes and names the pins it checked."""
    result = run_gate(repo)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "0.12.23" in result.stdout


def test_uv_bump_only_updates_mise_pins(repo: Path) -> None:
    """Accept a matching uv bump without changing the local venv hook."""
    replace(repo, "mise.toml", 'uv = "0.12.23"', 'uv = "0.13.14"')
    replace(repo, "mise.lock", 'version = "0.12.23"', 'version = "0.13.14"')
    result = run_gate(repo)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "uv 0.13.14" in result.stdout


@pytest.mark.parametrize("quote", ['"', "'"])
def test_uv_hook_accepts_quoted_headers(repo: Path, quote: str) -> None:
    """Quoted literal IDs and repo names identify the same local hook."""
    replace(repo, ".pre-commit-config.yaml", "repo: local", f"repo: {quote}local{quote} # local")
    replace(repo, ".pre-commit-config.yaml", "id: uv-sync", f"id: {quote}uv-sync{quote} # sync")
    result = run_gate(repo)

    assert result.returncode == 0, result.stdout + result.stderr


def test_uv_hook_does_not_restrict_other_hooks(repo: Path) -> None:
    """Extra properties on a different hook do not affect uv-sync."""
    replace(
        repo,
        ".pre-commit-config.yaml",
        "        stages: [post-checkout, post-merge, post-rewrite]\n",
        "        stages: [post-checkout, post-merge, post-rewrite]\n      - id: other\n        args: [--help]\n",
    )
    result = run_gate(repo)

    assert result.returncode == 0, result.stdout + result.stderr


def _add_python_version(repo: Path) -> None:
    """Commit a .python-version file to the fixture repository.

    Args:
        repo: Root of the fixture repository.
    """
    (repo / ".python-version").write_text("3.13.16\n")
    git(repo, "add", ".python-version")


def _drop_lockfile(repo: Path) -> None:
    """Remove mise.lock from the fixture repository.

    Args:
        repo: Root of the fixture repository.
    """
    git(repo, "rm", "-q", "-f", "mise.lock")


def _setup_uv_in_yaml_workflow(repo: Path) -> None:
    """Rename the workflow to .yaml and give it a setup-uv step.

    Args:
        repo: Root of the fixture repository.
    """
    git(repo, "mv", WORKFLOW_FILE, ".github/workflows/ci.yaml")
    replace(repo, ".github/workflows/ci.yaml", "jdx/mise-action", "astral-sh/setup-uv")


BREAKS: dict[str, tuple[Callable[[Path], None], str]] = {
    "python-version file": (_add_python_version, ".python-version"),
    "setup-uv step": (lambda r: replace(r, WORKFLOW_FILE, "jdx/mise-action", "astral-sh/setup-uv"), "setup-uv"),
    "setup-uv in .yaml workflow": (_setup_uv_in_yaml_workflow, "ci.yaml"),
    "workflow scan fails": (lambda r: git(r, "rm", "-r", "-q", "-f", ".github"), "cannot scan"),
    "quoted setup-uv step": (
        lambda r: replace(r, WORKFLOW_FILE, "uses: jdx/mise-action@", 'uses: "astral-sh/setup-uv@'),
        "setup-uv",
    ),
    "setup-python step": (
        lambda r: replace(r, WORKFLOW_FILE, "jdx/mise-action", "actions/setup-python"),
        "setup-python",
    ),
    "UV_PYTHON removed": (lambda r: replace(r, "mise.toml", "UV_PYTHON", "# UV_PYTHON"), "UV_PYTHON"),
    "UV_PYTHON wrong value": (
        lambda r: replace(r, "mise.toml", '"{{ tools.python.path }}"', '"/tmp/{{ tools.python.path }}"'),
        "UV_PYTHON",
    ),
    "UV_PYTHON outside [env]": (lambda r: replace(r, "mise.toml", "[env]", "[vars]"), "UV_PYTHON"),
    "lockfile removed": (_drop_lockfile, "mise.lock"),
    "lockfile behind mise.toml": (lambda r: replace(r, "mise.toml", '"3.13.16"', '"3.13.17"'), "mise lock"),
    "tool missing from lockfile": (
        lambda r: replace(r, "mise.toml", 'prek = "0.5.4"', 'prek = "0.5.4"\nfd = "10.5.0"'),
        "fd",
    ),
    "floating tool version": (lambda r: replace(r, "mise.toml", '"0.5.4"', '"latest"'), "prek"),
    "version prefix": (lambda r: replace(r, "mise.toml", '"0.5.4"', '"0"'), "prek"),
    **UV_HOOK_BREAKS,
    "uv pin missing": (lambda r: replace(r, "mise.toml", 'uv = "0.12.23"', ""), "uv pin"),
}


@pytest.mark.parametrize("name", list(BREAKS))
def test_each_break_fails_with_reason_and_remedy(repo: Path, name: str) -> None:
    """Every broken rule fails and explains what, why and what to do instead."""
    breaker, subject = BREAKS[name]
    breaker(repo)

    result = run_gate(repo)

    assert result.returncode == 1, result.stdout + result.stderr
    assert subject in result.stdout
    assert "Why:" in result.stdout
    assert "Instead:" in result.stdout
    assert "Do not weaken" in result.stdout


def test_python_version_failure_cites_the_regression(repo: Path) -> None:
    """The .python-version failure names the matrix regression it caused."""
    _add_python_version(repo)

    result = run_gate(repo)

    assert "#387" in result.stdout
    assert "3.10" in result.stdout


def test_untracked_python_version_is_not_blocked(repo: Path) -> None:
    """A local, uncommitted .python-version does not block commits."""
    (repo / ".python-version").write_text("3.12\n")

    result = run_gate(repo)

    assert result.returncode == 0, result.stdout


def test_gate_runs_with_busybox_grep(repo: Path, tmp_path_factory: pytest.TempPathFactory) -> None:
    """A clean repository passes when grep lacks GNU options, as on Alpine-based CI runners."""
    env = busybox_grep_env(tmp_path_factory.mktemp("bin"))

    result = run_gate(repo, env)

    assert result.returncode == 0, result.stdout + result.stderr


def test_gate_flags_setup_uv_with_busybox_grep(repo: Path, tmp_path_factory: pytest.TempPathFactory) -> None:
    """The workflow scan still finds a setup-uv step when grep lacks GNU options."""
    replace(repo, WORKFLOW_FILE, "jdx/mise-action", "astral-sh/setup-uv")
    env = busybox_grep_env(tmp_path_factory.mktemp("bin"))

    result = run_gate(repo, env)

    assert result.returncode == 1
    assert "setup-uv" in result.stdout
