import unittest
from dataclasses import dataclass, field
from tempfile import TemporaryDirectory

from dbx_adf_migration_profiler.assessment import build_assessment, render_html, render_markdown, write_assessment


@dataclass
class Count:
    total: int
    supported: int
    unsupported: int


@dataclass
class Pipeline:
    pipeline_name: str
    activities: Count
    datasets: Count
    linked_services: Count


@dataclass
class Profile:
    factory_name: str
    pipelines: Count
    activities: Count
    linked_services: Count
    datasets: Count
    triggers: Count
    integration_runtimes: Count
    pipeline_details: list[Pipeline] = field(default_factory=list)
    unsupported_activity_types: list[str] = field(default_factory=list)
    unsupported_dataset_types: list[str] = field(default_factory=list)


class AssessmentTest(unittest.TestCase):
    def test_classifies_supported_and_unsupported_pipelines(self) -> None:
        profile = Profile(
            factory_name="sample",
            pipelines=Count(2, 2, 0),
            activities=Count(2, 1, 1),
            linked_services=Count(0, 0, 0),
            datasets=Count(0, 0, 0),
            triggers=Count(0, 0, 0),
            integration_runtimes=Count(0, 0, 0),
            pipeline_details=[
                Pipeline("supported", Count(1, 1, 0), Count(0, 0, 0), Count(0, 0, 0)),
                Pipeline("unsupported", Count(1, 0, 1), Count(0, 0, 0), Count(0, 0, 0)),
            ],
            unsupported_activity_types=["Wait"],
        )
        assessment = build_assessment(profile, "0.1.0")
        self.assertEqual(assessment["pipelines"][0]["status"], "supported_with_constraints")
        self.assertEqual(assessment["pipelines"][1]["status"], "manual_redesign")
        self.assertEqual(assessment["strategy"]["pilot_candidates"], ["supported"])
        self.assertEqual(assessment["strategy"]["requires_validation"], ["supported"])
        self.assertEqual(assessment["unsupported_activity_types"], ["Wait"])
        self.assertIn("does not translate", render_markdown(assessment))
        html = render_html(assessment)
        self.assertIn("ADF migration assessment", html)
        self.assertIn("Manual redesign", html)
        self.assertNotIn("<script", html)

    def test_writes_markdown_and_json(self) -> None:
        assessment = {
            "factory_name": "sample",
            "wkmigrate_version": "0.1.0",
            "pipelines": [],
            "unsupported_activity_types": [],
            "unsupported_dataset_types": [],
            "strategy": {"next_steps": ["Review evidence."]},
            "limitations": ["Read only."],
        }
        with TemporaryDirectory() as directory:
            outputs = write_assessment(assessment, directory)
            self.assertTrue(outputs["assessment_html"].endswith("assessment.html"))
            self.assertTrue(outputs["assessment_json"].endswith("assessment.json"))
            self.assertTrue(outputs["assessment_markdown"].endswith("assessment.md"))


if __name__ == "__main__":
    unittest.main()
