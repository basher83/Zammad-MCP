"""Exercise the real Git/TOML classifier and aggregate without network or dependencies."""

import unittest
from itertools import product

from scripts.ci_gate import failures
from scripts.ci_route import classify, event_plan, full
from tests.ci_routing_support import LOCK, MISE, PROJECT, UV_LOCK, WORKFLOW, RoutingFixture, commit, git, write


class LocalToolsTest(RoutingFixture):
    """Verify the corresponding CI route using actual Git commits."""

    def test_local_tools(self) -> None:
        """Skip application checks on rg version/checksum changes."""
        write("mise.toml", MISE.replace("15.2.0", "16.0.0"))
        write("mise.lock", LOCK.replace("15.2.0", "16.0.0"))
        result = classify(self.base, commit())
        self.assertEqual(result["tools"], ["rg"])
        self.assertEqual(result["tests"], "none")
        self.assertFalse(result["docker"])
        self.assertEqual(result["audits"], [])

    def test_python_patch(self) -> None:
        """Test and audit only the changed pinned interpreter."""
        write("mise.toml", MISE.replace("3.13.18", "3.13.19"))
        write("mise.lock", LOCK.replace("3.13.18", "3.13.19"))
        result = classify(self.base, commit())
        self.assertEqual(result["versions"], ["3.13"])
        self.assertEqual(result["audits"], ["3.13"])
        self.assertFalse(result["docker"])


class DependencyRoutingTest(RoutingFixture):
    """Verify the corresponding CI route using actual Git commits."""

    def test_ruff_only(self) -> None:
        """Require Ruff and development audit for a Ruff-only lock update."""
        write("pyproject.toml", PROJECT.replace("0.15,<0.16", "0.17,<0.18"))
        write("uv.lock", UV_LOCK.replace("0.15,<0.16", "0.17,<0.18").replace("0.15.2", "0.17.8"))
        result = classify(self.base, commit())
        self.assertEqual(result["validate"], "ruff")
        self.assertEqual(result["tests"], "none")
        self.assertEqual(result["audits"], ["3.11", "3.12", "3.13"])
        self.assertFalse(result["docker"])
        self.assertEqual(result["audit_scope"], "dev")

    def test_mixed_ruff_and_runtime_lock(self) -> None:
        """Escalate runtime changes even when Ruff also changes."""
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
        """Reject new workflow steps as dependency pin bumps."""
        write(".github/workflows/tests.yml", WORKFLOW + "      - run: echo change\n")
        self.assertEqual(classify(self.base, commit())["tests"], "full")


class PathRoutingTest(RoutingFixture):
    """Verify the corresponding CI route using actual Git commits."""

    def test_mix_docker_and_docs(self) -> None:
        """Preserve the container check without unrelated Python testing."""
        write("Dockerfile", "FROM scratch\n")
        write("docs/guide.md", "# Guide\n")
        result = classify(self.base, commit())
        self.assertTrue(result["docker"])
        self.assertTrue(result["docs"])
        self.assertEqual(result["tests"], "none")

    def test_unrecognized_and_missing(self) -> None:
        """Fall back to full validation on unknown inputs and unavailable Git history."""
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
        """Reject a dev-only audit when Ruff is reachable outside that scope."""
        lock = UV_LOCK.replace('name = "mcp"', 'name = "mcp"\ndependencies = [{ name = "ruff" }]')
        write("uv.lock", lock)
        self.assertEqual(classify(self.base, commit())["tests"], "full")

    def test_invalid_tool_lock(self) -> None:
        """Select full validation for unreadable lock evidence."""
        write("mise.lock", "bad TOML")
        self.assertEqual(classify(self.base, commit())["tests"], "full")

    def test_different_action(self) -> None:
        """Reject changed action identities as pin bumps."""
        write(".github/workflows/tests.yml", WORKFLOW.replace("actions/checkout", "another/checkout"))
        self.assertEqual(classify(self.base, commit())["tests"], "full")


class MixedRequiredTest(RoutingFixture):
    """Preserve recognized checks alongside conservative application validation."""

    def test_runtime_and_local_tools_and_docs(self) -> None:
        """Require full application gates, rg smoke and documentation check together."""
        write("mcp_zammad/new.py", "print(1)\n")
        write("docs/guide.md", "# Guide\n")
        write("mise.toml", MISE.replace("15.2.0", "16.0.0"))
        write("mise.lock", LOCK.replace("15.2.0", "16.0.0"))
        result = classify(self.base, commit())
        self.assertEqual(result["tests"], "full")
        self.assertTrue(result["docs"])
        self.assertEqual(result["tools"], ["rg"])

    def test_unreadable_python_lock_and_local_tool(self) -> None:
        """Do not lose a proven local-tool check when another classifier fails."""
        write("uv.lock", "bad TOML")
        write("mise.toml", MISE.replace("15.2.0", "16.0.0"))
        write("mise.lock", LOCK.replace("15.2.0", "16.0.0"))
        result = classify(self.base, commit())
        self.assertEqual(result["tests"], "full")
        self.assertEqual(result["tools"], ["rg"])


class GateTest(unittest.TestCase):
    """Discriminate success, expected skip, unexpected skip, and failure."""

    def test_required_result(self) -> None:
        """Reject every failure state of each explicitly selected job independently."""
        candidate = full("fixture", tools={"rg"})
        jobs = ("route", "validate", "tests", "security", "docker", "local-tools")
        passed = {job: {"result": "success"} for job in jobs}
        self.assertEqual(failures(candidate, passed), [])
        for job, state in product(jobs, ("skipped", "failure", "cancelled", "missing")):
            with self.subTest(job=job, state=state):
                results = dict(passed)
                if state == "missing":
                    del results[job]
                else:
                    results[job] = {"result": state}
                self.assertTrue(failures(candidate, results))


class GateUnexpectedTest(unittest.TestCase):
    """Reject unexpected execution of unneeded jobs."""

    def test_unexpected_execution(self) -> None:
        """Reject wasteful execution of unselected jobs."""
        candidate = full("fixture", docker=False)
        results = {job: {"result": "success"} for job in ("route", "validate", "tests", "security", "docker")}
        results["local-tools"] = {"result": "skipped"}
        self.assertTrue(failures(candidate, results))
        results["docker"] = {"result": "skipped"}
        self.assertEqual(failures(candidate, results), [])
