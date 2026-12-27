"""Exercise the real Git/TOML classifier and aggregate without network or dependencies."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

MISE = '[tools]\npython = "3.13.18"\nuv = "0.14.0"\nrg = "15.2.0"\n'
LOCK = 'lockfile_version = 3\n[[tools.python]]\nversion = "3.13.18"\n[[tools.uv]]\nversion = "0.14.0"\n[[tools.rg]]\nversion = "15.2.0"\n'
PROJECT = '[project]\nname = "mcp-zammad"\n[dependency-groups]\ndev = ["ruff>=0.15,<0.16"]\n'
UV_LOCK = """version = 1
[[package]]
name = "mcp-zammad"
version = "2.0.0"
[package.metadata.requires-dev]
dev = [{ name = "ruff", specifier = ">=0.15,<0.16" }]
[[package]]
name = "ruff"
version = "0.15.2"
[[package]]
name = "mcp"
version = "2.4.1"
"""
WORKFLOW = "jobs:\n  check:\n    steps:\n      - uses: actions/checkout@" + "a" * 40 + " # v6\n"


def git(*args: str) -> str:
    """Run Git in a disposable fixture repo.

    Args:
        *args: Arguments to Git.
    Returns:
        Trimmed stdout text.
    Raises:
        subprocess.CalledProcessError: Git command failed.
    """
    return subprocess.check_output(["git", *args], text=True, stderr=subprocess.PIPE).strip()


def commit() -> str:
    """Commit all fixture inputs.

    Returns:
        Fixture commit SHA.
    """
    git("add", "-A")
    git("commit", "-qm", "fixture")
    return git("rev-parse", "HEAD")


def write(path: str, content: str) -> None:
    """Write a controlled fixture input.

    Args:
        path: Fixture-relative path.
        content: Text to write.
    """
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")


class RoutingFixture(unittest.TestCase):
    """Set up real committed inputs rather than mocking the classifier."""

    def setUp(self) -> None:
        """Initialize a local, disposable repo with separate runtime/dev pins."""
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        old = os.getcwd()
        os.chdir(directory.name)
        self.addCleanup(os.chdir, old)
        git("init", "-q", "-b", "main")
        git("config", "user.name", "CI fixture")
        git("config", "user.email", "ci@example.invalid")
        write("mise.toml", MISE)
        write("mise.lock", LOCK)
        write("pyproject.toml", PROJECT)
        write("uv.lock", UV_LOCK)
        for file in ("tests.yml", "security-scan.yml", "docker-publish.yml", "container-build.yml"):
            write(".github/workflows/" + file, WORKFLOW)
        self.base = commit()
