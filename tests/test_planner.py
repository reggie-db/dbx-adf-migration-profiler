import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from dbx_adf_migration_profiler.planner import (
    DEFAULT_MODEL_CANDIDATES,
    PlanResult,
    REQUIRED_PLAN_HEADINGS,
    _query_model,
    _plan_contract_violations,
    _prepare_plan_evidence,
    iter_evidence_chunks,
    resolve_model,
    write_migration_plan,
)


class FakeEndpoint:
    def __init__(self, name: str) -> None:
        self.name = name


class FakeServingEndpoints:
    def list(self):
        return [FakeEndpoint("databricks-meta-llama-3-3-70b-instruct"), FakeEndpoint(DEFAULT_MODEL_CANDIDATES[0])]


class FakeClient:
    serving_endpoints = FakeServingEndpoints()


class LegacyServingEndpoints:
    def __init__(self) -> None:
        self.calls = []

    def query(self, *, name, messages, max_tokens, temperature):
        self.calls.append(
            {
                "name": name,
                "messages": messages,
                "max_tokens": max_tokens,
                "temperature": temperature,
            }
        )
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="# ADF Migration Implementation Plan"))]
        )


class LegacyClient:
    def __init__(self) -> None:
        self.serving_endpoints = LegacyServingEndpoints()


class PlannerTest(unittest.TestCase):
    def test_queries_model_when_sdk_does_not_support_usage_context(self) -> None:
        client = LegacyClient()

        content = _query_model(client, "databricks-gpt-oss-120b", "Build the plan", max_tokens=1024)

        self.assertEqual(content, "# ADF Migration Implementation Plan")
        self.assertEqual(len(client.serving_endpoints.calls), 1)
        self.assertEqual(client.serving_endpoints.calls[0]["name"], "databricks-gpt-oss-120b")

    def test_resolves_override_or_strongest_available_open_weight_model(self) -> None:
        self.assertEqual(resolve_model("databricks-gpt-5-2", FakeClient()), "databricks-gpt-5-2")
        self.assertEqual(resolve_model("", FakeClient()), "databricks-gpt-oss-120b")

    def test_chunks_preserve_all_top_level_evidence(self) -> None:
        findings = {"definitions": [{"name": f"pipeline-{index}", "code": "x" * 500} for index in range(100)]}
        chunks = list(iter_evidence_chunks(findings, max_characters=20_000))
        combined = "\n".join(chunks)
        self.assertGreater(len(chunks), 1)
        self.assertIn("pipeline-0", combined)
        self.assertIn("pipeline-99", combined)

    def test_plan_evidence_is_tool_agnostic(self) -> None:
        evidence = _prepare_plan_evidence(
            {
                "wkmigrate": {"pipeline": "p"},
                "tools": {"wkmigrate": {"version": "1"}},
                "path": "/wkmigrate/generated",
                "nested": {"CREATED_BY_WKMIGRATE": True},
                "history_window_days": 30,
                "trigger": {"frequency": "Day"},
            }
        )
        encoded = json.dumps(evidence).casefold()
        self.assertNotIn("wkmigrate", encoded)
        self.assertNotRegex(encoded, r"\b(?:day|days|week|weeks|month|months)\b")
        self.assertNotIn("history_window_days", encoded)
        self.assertIn("translation_diagnostics", evidence)
        self.assertIn("CREATED_BY_translation-diagnostic", evidence["nested"])

    def test_plan_contract_requires_agent_format_without_schedule_language(self) -> None:
        headings = [heading.replace("Non-Goals", "Non‑Goals") for heading in REQUIRED_PLAN_HEADINGS]
        markdown = "\n\n".join(headings)
        markdown += "\n\n### WP‑01: Build pipeline module\n- Depends on: none\n- [ ] Implement module"
        self.assertEqual(_plan_contract_violations(markdown), [])

    def test_plan_contract_rejects_timeline_and_diagnostic_library_language(self) -> None:
        markdown = "\n\n".join(REQUIRED_PLAN_HEADINGS)
        markdown += "\n\n### WP-01: Work\n- [ ] Implement\n- Expected effort: 2 weeks\n- Use wkmigrate"
        violations = _plan_contract_violations(markdown)
        self.assertIn("diagnostic library name", violations)
        self.assertIn("effort estimate language", violations)
        self.assertIn("duration language", violations)

    def test_plan_contract_rejects_legacy_storage_and_compute_assumptions(self) -> None:
        markdown = "\n\n".join(REQUIRED_PLAN_HEADINGS)
        markdown += "\n\n### WP-01: Work\n- [ ] Implement\n- Use a WASBS mount point and the default cluster"
        violations = _plan_contract_violations(markdown)
        self.assertIn("legacy DBFS mount recommendation", violations)
        self.assertIn("default cluster assumption", violations)

    def test_plan_contract_rejects_platform_mutation_tasks_and_commands(self) -> None:
        markdown = "\n\n".join(REQUIRED_PLAN_HEADINGS)
        markdown += (
            "\n\n### WP-01: Work\n- [ ] Create secret scope translation-diagnostic_credentials_scope\n"
            "- Validate with `databricks jobs create --json job.json`\n"
            "1. Provision a workspace for the migration.\n"
            "| Blocker | Required action |\n"
            "| --- | --- |\n"
            "| Missing target | Discover or provision a workspace. |"
        )
        violations = _plan_contract_violations(markdown)
        self.assertIn("mutating platform command", violations)
        self.assertIn("unapproved cloud resource task", violations)
        self.assertIn("diagnostic-derived target identifier", violations)

    def test_plan_contract_rejects_invented_dry_run_commands(self) -> None:
        markdown = "\n\n".join(REQUIRED_PLAN_HEADINGS)
        markdown += (
            "\n\n### WP-01: Validate artifacts\n"
            "- [ ] Run `databricks jobs submit --dry-run` if available."
        )

        self.assertIn("hypothetical validation command", _plan_contract_violations(markdown))

    def test_plan_contract_allows_resource_creation_as_an_approval_blocker(self) -> None:
        markdown = "\n\n".join(REQUIRED_PLAN_HEADINGS)
        markdown += (
            "\n\n### WP-01: Define configuration contract\n"
            "- [ ] Add a repository-only configuration schema and validation tests.\n"
            "\n| Open decision | Required validation |\n"
            "| --- | --- |\n"
            "| Approval to create secret scope | Organizational policy requires a separate approved change request. |"
        )

        self.assertNotIn("unapproved cloud resource task", _plan_contract_violations(markdown))

    def test_writes_plan_and_non_secret_metadata(self) -> None:
        result = PlanResult("# Strategy\n", "databricks-gpt-oss-120b", 2, "2026-12-02T00:00:00+00:00")
        with TemporaryDirectory() as directory:
            outputs = write_migration_plan(result, directory)
            self.assertEqual(Path(outputs["migration_plan"]).read_text(), "# Strategy\n")
            metadata = json.loads(Path(outputs["migration_plan_metadata"]).read_text())
            self.assertEqual(metadata["model"], "databricks-gpt-oss-120b")
            self.assertEqual(metadata["chunk_count"], 2)
            self.assertEqual(metadata["generation_passes"], 2)


if __name__ == "__main__":
    unittest.main()
