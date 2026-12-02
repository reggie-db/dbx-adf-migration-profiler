import unittest
from tempfile import TemporaryDirectory

from dbx_adf_migration_profiler.assessment import build_assessment, render_html, render_markdown, write_assessment
from dbx_adf_migration_profiler.planner import PlanResult


def sample_findings() -> dict:
    return {
        "generated_at": "2026-12-02T00:00:00+00:00",
        "summary": {"factory_name": "sample"},
        "tools": {"wkmigrate": {"version": "0.1.0"}},
        "inventory": {"pipelines": 2, "datasets": 0},
        "static_analysis": {
            "pipelines": [
                {
                    "name": "supported",
                    "activity_count": 1,
                    "maximum_nesting_depth": 0,
                    "expressions": [],
                    "activities": [{"type": "SetVariable", "depends_on": []}],
                },
                {
                    "name": "unsupported",
                    "activity_count": 1,
                    "maximum_nesting_depth": 0,
                    "expressions": [],
                    "activities": [{"type": "Wait", "depends_on": []}],
                },
            ]
        },
        "wkmigrate": {
            "profile": {
                "factory_name": "sample",
                "pipeline_details": [
                    {"pipeline_name": "supported"},
                    {"pipeline_name": "unsupported"},
                ],
            },
            "capabilities": {
                "observed": {
                    "activities": {"supported": ["SetVariable"], "unsupported": ["Wait"]}
                }
            },
            "pipelines": [
                {
                    "pipeline_name": "supported",
                    "translation_status": "completed",
                    "preparation": {"status": "completed"},
                    "not_translatable": [],
                },
                {
                    "pipeline_name": "unsupported",
                    "translation_status": "completed",
                    "preparation": {"status": "failed"},
                    "not_translatable": [],
                },
            ],
        },
        "collection_errors": [],
    }


class AssessmentTest(unittest.TestCase):
    def test_classifies_supported_and_unsupported_pipelines(self) -> None:
        plan = PlanResult(
            markdown="# Plan\n",
            model="databricks-gpt-oss-120b",
            chunk_count=1,
            generated_at="2026-12-02T00:00:00+00:00",
        )
        assessment = build_assessment(sample_findings(), plan)
        self.assertEqual(assessment["pipelines"][0]["status"], "supported_with_constraints")
        self.assertEqual(assessment["pipelines"][1]["status"], "manual_redesign")
        self.assertEqual(assessment["strategy"]["pilot_candidates"], ["supported"])
        self.assertEqual(assessment["llm_plan"]["model"], "databricks-gpt-oss-120b")
        markdown = render_markdown(assessment)
        self.assertIn("findings.json", markdown)
        self.assertIn("migration-plan.md", markdown)
        html = render_html(assessment, plan.markdown)
        self.assertIn("ADF migration assessment", html)
        self.assertIn("complete sanitized machine-readable evidence", html)
        self.assertNotIn("<script", html)

    def test_writes_report_index_outputs(self) -> None:
        assessment = build_assessment(sample_findings())
        with TemporaryDirectory() as directory:
            outputs = write_assessment(assessment, directory, migration_plan="# Plan\n")
            self.assertTrue(outputs["assessment_html"].endswith("assessment.html"))
            self.assertTrue(outputs["assessment_json"].endswith("assessment.json"))
            self.assertTrue(outputs["assessment_markdown"].endswith("assessment.md"))


if __name__ == "__main__":
    unittest.main()
