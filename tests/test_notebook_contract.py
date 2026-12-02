import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).parents[1]
CREATE_NOTEBOOK = ROOT / "notebooks" / "create_sample_adfs.ipynb"
TEARDOWN_NOTEBOOK = ROOT / "notebooks" / "teardown_sample_adfs.ipynb"
PROFILE_NOTEBOOK = ROOT / "notebooks" / "profile_adf_migration.ipynb"
LIFECYCLE_JOB = ROOT / "resources" / "adf_fixture_lifecycle.job.yml"
PROFILER_JOB = ROOT / "resources" / "adf_profiler.job.yml"
BUNDLE = ROOT / "databricks.yml"
COLLECTOR = ROOT / "src" / "dbx_adf_migration_profiler" / "collector.py"
UUID_PATTERN = re.compile(r"\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b", re.IGNORECASE)


def notebook_source(path: Path) -> tuple[dict, list[str], str]:
    notebook = json.loads(path.read_text(encoding="utf-8"))
    cells = ["".join(cell["source"]) for cell in notebook["cells"] if cell["cell_type"] == "code"]
    return notebook, cells, "\n".join(cells)


class NotebookContractTest(unittest.TestCase):
    def test_fixture_lifecycle_job_requires_explicit_opt_in(self) -> None:
        source = LIFECYCLE_JOB.read_text(encoding="utf-8")
        self.assertIn("Explicit opt-in only", source)
        self.assertIn("- name: fixture_lifecycle_opt_in\n          default: \"\"", source)
        self.assertIn("- name: config_path\n          default: \"\"", source)
        self.assertIn('config_path: "{{job.parameters.config_path}}"', source)
        self.assertIn('confirm_create: "{{job.parameters.fixture_lifecycle_opt_in}}"', source)

    def test_profiler_job_uses_external_config_as_its_base_parameter(self) -> None:
        source = PROFILER_JOB.read_text(encoding="utf-8")
        base_parameters = source.split("base_parameters:", 1)[1].split("environment_key:", 1)[0]
        self.assertIn('config_path: ""', base_parameters)
        for duplicated_default in ("mode:", "history_days:", "model_endpoint:", "secret_scope:"):
            self.assertNotIn(duplicated_default, base_parameters)
        self.assertIn("- config/**", BUNDLE.read_text(encoding="utf-8"))

    def test_profile_notebook_remains_read_only(self) -> None:
        notebook, cells, source = notebook_source(PROFILE_NOTEBOOK)
        self.assertEqual(notebook["nbformat"], 4)
        self.assertIn("collect_findings(", source)
        self.assertIn("write_findings(", source)
        self.assertIn("generate_migration_plan(", source)
        self.assertIn("write_migration_plan(", source)
        self.assertIn("build_assessment(", source)
        self.assertIn("PIPELINE_DISPLAY", source)
        self.assertIn("json.dumps(value, sort_keys=True, default=str)", source)
        self.assertIn("displayHTML(HTML_SUMMARY)", source)
        self.assertIn('ASSESSMENT_OUTPUTS["assessment_html"]', source)
        self.assertIn('resolve_config("profile", config_path=CONFIG_PATH)', source)
        self.assertIn('widget_value("config_path"', source)
        self.assertIn("Databricks Git Folder", source)
        for prohibited in ("to_job(", "to_asset_bundle(", "create_sample_environment(", "delete_resource_group("):
            self.assertNotIn(prohibited, source)
        self.assertIsNone(UUID_PATTERN.search(source))
        for index, cell in enumerate(cells, start=1):
            compile(cell, f"{PROFILE_NOTEBOOK.name}:cell-{index}", "exec")

    def test_collector_allows_diagnostics_but_not_mutations(self) -> None:
        source = COLLECTOR.read_text(encoding="utf-8")
        self.assertIn("translate_pipeline", source)
        self.assertIn("prepare_workflow", source)
        for prohibited in (
            ".dump(",
            "to_asset_bundle(",
            "create_run(",
            ".create_or_update(",
            ".begin_start(",
            ".begin_stop(",
            ".delete(",
        ):
            self.assertNotIn(prohibited, source)

    def test_create_notebook_is_guarded_and_environment_neutral(self) -> None:
        notebook, cells, source = notebook_source(CREATE_NOTEBOOK)
        self.assertEqual(notebook["nbformat"], 4)
        self.assertIn('resolve_config("fixtures", config_path=CONFIG_PATH)', source)
        self.assertIn('CONFIRM_CREATE = widget_value("confirm_create", "")', source)
        self.assertIn("confirmation=CONFIRM_CREATE", source)
        self.assertIn('render_fixture_html(RESULT, operation="setup")', source)
        self.assertIn("AZURE_SUBSCRIPTION_ID", source)
        self.assertIsNone(UUID_PATTERN.search(source))
        for index, cell in enumerate(cells, start=1):
            compile(cell, f"{CREATE_NOTEBOOK.name}:cell-{index}", "exec")

    def test_teardown_notebook_is_guarded_and_environment_neutral(self) -> None:
        notebook, cells, source = notebook_source(TEARDOWN_NOTEBOOK)
        self.assertEqual(notebook["nbformat"], 4)
        self.assertIn('resolve_config("fixtures", config_path=CONFIG_PATH)', source)
        self.assertIn('CONFIRM_DELETE = widget_value("confirm_delete", "")', source)
        self.assertIn("confirmation=CONFIRM_DELETE", source)
        self.assertIn('render_fixture_html(RESULT, operation="teardown")', source)
        self.assertIn("AZURE_SUBSCRIPTION_ID", source)
        self.assertIsNone(UUID_PATTERN.search(source))
        for index, cell in enumerate(cells, start=1):
            compile(cell, f"{TEARDOWN_NOTEBOOK.name}:cell-{index}", "exec")


if __name__ == "__main__":
    unittest.main()
