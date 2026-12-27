"""Exercise the real Git/TOML classifier and aggregate without network or dependencies."""

import unittest

from scripts.ci_gate import failures
from scripts.ci_route import classify, event_plan, full
from tests.ci_routing_support import LOCK, MISE, PROJECT, UV_LOCK, WORKFLOW, RoutingFixture, commit, git, write


class LocalToolsTest(RoutingFixture):
    """Verify the corresponding CI route using actual Git commits."""

    def test_local_tools(self) -> None:
        """rg versions/checksums only do not exercise application jobs."""
        write("mise.toml", MISE.replace("15.2.0", "16.0.0"))
        write("mise.lock", LOCK.replace("15.2.0", "16.0.0"))
        result = classify(self.base, commit())
        self.assertEqual(result["tools"], ["rg"])
        self.assertEqual(result["tests"], "none")
        self.assertFalse(result["docker"])
        self.assertEqual(result["audits"], [])

    def test_python_patch(self) -> None:
        """Only the changed, exactly pinned interpreter is tested and audited."""
        write("mise.toml", MISE.replace("3.13.18", "3.13.19"))
        write("mise.lock", LOCK.replace("3.13.18", "3.13.19"))
        result = classify(self.base, commit())
        self.assertEqual(result["versions"], ["3.13"])
        self.assertEqual(result["audits"], ["3.13"])
        self.assertFalse(result["docker"])


class DependencyRoutingTest(RoutingFixture):
    """Verify the corresponding CI route using actual Git commits."""

    def test_ruff_only(self) -> None:
        """A Ruff-only lock update gets Ruff and development dependency audit."""
        write("pyproject.toml", PROJECT.replace("0.15,<0.16", "0.17,<0.18"))
        write("uv.lock", UV_LOCK.replace("0.15,<0.16", "0.17,<0.18").replace("0.15.2", "0.17.8"))
        result = classify(self.base, commit())
        self.assertEqual(result["validate"], "ruff")
        self.assertEqual(result["tests"], "none")
        self.assertEqual(result["audits"], ["3.11", "3.12", "3.13"])
        self.assertFalse(result["docker"])
        self.assertEqual(result["audit_scope"], "dev")

    def test_mixed_ruff_and_runtime_lock(self) -> None:
        """An actual runtime change escalates even if Ruff is also changed."""
        write("uv.lock", UV_LOCK.replace("0.15.2", "0.17.8").replace("2.4.1", "2.4.2"))
        result = classify(self.base, commit())
        self.assertEqual(result["tests"], "full")
        self.assertTrue(result["docker"])


class WorkflowRoutingTest(RoutingFixture):
    """Verify the corresponding CI route using actual Git commits."""

    def test_action_pins(self) -> None:
        """Exercise changed action owners, not the application matrix."""
        for file in ("tests.yml", "security-scan.yml", "container-build.yml"):
            write(".github/workflows/" + file, WORKFLOW.replace("a" * 40, "b" * 40).replace("v6", "v7"))
        result = classify(self.base, commit())
        self.assertEqual(result["tests"], "smoke")
        self.assertTrue(result["bandit"])
        self.assertTrue(result["docker"])
        self.assertEqual(result["audits"], ["3.13"])

    def test_workflow_edit_full(self) -> None:
        """A new workflow step is not a dependency pin bump."""
        write(".github/workflows/tests.yml", WORKFLOW + "      - run: echo change\n")
        self.assertEqual(classify(self.base, commit())["tests"], "full")


class PathRoutingTest(RoutingFixture):
    """Verify the corresponding CI route using actual Git commits."""

    def test_mix_docker_and_docs(self) -> None:
        """A union preserves the container check without unrelated Python testing."""
        write("Dockerfile", "FROM scratch\n")
        write("docs/guide.md", "# Guide\n")
        result = classify(self.base, commit())
        self.assertTrue(result["docker"])
        self.assertTrue(result["docs"])
        self.assertEqual(result["tests"], "none")

    def test_unrecognized_and_missing(self) -> None:
        """Unknown runtime inputs and unavailable Git history fail to full."""
        write("mcp_zammad/new.py", "print(1)\n")
        head = commit()
        self.assertEqual(classify(self.base, head)["tests"], "full")
        self.assertEqual(classify("missing", head)["tests"], "full")


class MergeTreeTest(RoutingFixture):
    """Verify the corresponding CI route using actual Git commits."""

    def test_merge_tree(self) -> None:
        """Use the first parent of the actual tested merge and verify second parent."""
        git("checkout", "-qb", "pr")
        write("Dockerfile", "FROM scratch\n")
        pr_head = commit()
        git("checkout", "-q", "main")
        git("merge", "--no-ff", "-qm", "merge", "pr")
        head = git("rev-parse", "HEAD")
        self.assertTrue(event_plan("pull_request", "", head, pr_head)["docker"])
        self.assertEqual(event_plan("pull_request", "", head, pr_head)["tests"], "none")
        self.assertEqual(event_plan("pull_request", "", head, self.base)["tests"], "full")


class AdditionalNegativeTest(RoutingFixture):
    """Narrow routing requires positive evidence, not just expected filenames."""

    def test_non_dev_ruff_reference(self) -> None:
        """Ruff reachable outside the root dev scope cannot use a dev-only audit."""
        lock = UV_LOCK.replace('name = "mcp"', 'name = "mcp"\ndependencies = [{ name = "ruff" }]')
        write("uv.lock", lock)
        self.assertEqual(classify(self.base, commit())["tests"], "full")

    def test_invalid_tool_lock(self) -> None:
        """Unreadable lock evidence selects the full fallback."""
        write("mise.lock", "bad TOML")
        self.assertEqual(classify(self.base, commit())["tests"], "full")

    def test_different_action(self) -> None:
        """Changing the action identity is not a pin bump."""
        write(".github/workflows/tests.yml", WORKFLOW.replace("actions/checkout", "another/checkout"))
        self.assertEqual(classify(self.base, commit())["tests"], "full")


class GateTest(unittest.TestCase):
    """Discriminate success, expected skip, unexpected skip, and failure."""

    def test_required_result(self) -> None:
        """Every selected job is independently required; no skipped-green bypass."""
        candidate = full("fixture")
        results = {job: {"result": "success"} for job in ("route", "validate", "tests", "security", "docker")}
        results["local-tools"] = {"result": "skipped"}
        self.assertEqual(failures(candidate, results), [])
        for state in ("skipped", "failure", "cancelled"):
            results["docker"] = {"result": state}
            self.assertTrue(failures(candidate, results))
        del results["docker"]
        self.assertTrue(failures(candidate, results))


class GateUnexpectedTest(unittest.TestCase):
    """Unneeded jobs must not silently execute."""

    def test_unexpected_execution(self) -> None:
        """Unselected jobs must not waste runner time and silently pass."""
        candidate = full("fixture", docker=False)
        results = {job: {"result": "success"} for job in ("route", "validate", "tests", "security", "docker")}
        results["local-tools"] = {"result": "skipped"}
        self.assertTrue(failures(candidate, results))
        results["docker"] = {"result": "skipped"}
        self.assertEqual(failures(candidate, results), [])
