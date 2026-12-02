import json
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path

from dbx_adf_migration_profiler.collector import (
    _validate_generated_notebook,
    analyze_definitions,
    sanitize,
    write_findings,
)


class CollectorTest(unittest.TestCase):
    def test_sanitizes_credentials_but_preserves_structure(self) -> None:
        value = {
            "name": "service",
            "type": "AzureBlobStorage",
            "connectionString": "DefaultEndpointsProtocol=https;AccountKey=secret-value",
            "nested": {"client_secret": "also-secret", "authentication": {"type": "MSI"}},
        }
        sanitized = sanitize(value)
        self.assertEqual(sanitized["name"], "service")
        self.assertEqual(sanitized["nested"]["authentication"]["type"], "MSI")
        self.assertEqual(sanitized["connectionString"]["redacted"], True)
        self.assertEqual(sanitized["nested"]["client_secret"]["redacted"], True)
        self.assertNotIn("secret-value", json.dumps(sanitized))

    def test_analyzes_nested_activities_expressions_and_dependencies(self) -> None:
        definitions = {
            "pipelines": [
                {
                    "name": "factory/pipeline-a",
                    "properties": {
                        "parameters": {"items": {"type": "Array"}},
                        "activities": [
                            {
                                "name": "loop",
                                "type": "ForEach",
                                "typeProperties": {
                                    "items": {"type": "Expression", "value": "@pipeline().parameters.items"},
                                    "activities": [
                                        {
                                            "name": "web",
                                            "type": "WebActivity",
                                            "typeProperties": {"authentication": {"type": "MSI"}},
                                        }
                                    ],
                                },
                            }
                        ],
                    },
                }
            ],
            "datasets": [],
            "linked_services": [],
            "triggers": [],
            "integration_runtimes": [],
        }
        analysis = analyze_definitions(definitions)
        pipeline = analysis["pipelines"][0]
        self.assertEqual(pipeline["activity_count"], 2)
        self.assertEqual(pipeline["maximum_nesting_depth"], 1)
        self.assertIn("@pipeline().parameters.items", pipeline["expressions"])
        self.assertEqual(analysis["type_counts"]["authentication"]["MSI"], 1)

    def test_writes_findings_json(self) -> None:
        with TemporaryDirectory() as directory:
            path = write_findings({"schema_version": "2.0"}, directory)
            self.assertEqual(Path(path).name, "findings.json")
            self.assertEqual(json.loads(Path(path).read_text())["schema_version"], "2.0")

    def test_validates_generated_python_without_executing_it(self) -> None:
        valid = _validate_generated_notebook("spark.range(1)\n", "python")
        invalid = _validate_generated_notebook("invalid/name = 1\n", "python")
        self.assertEqual(valid["syntax_check"], "passed")
        self.assertEqual(valid["spark_reference_count"], 1)
        self.assertEqual(invalid["syntax_check"], "failed")
        self.assertEqual(invalid["syntax_error"]["line"], 1)


if __name__ == "__main__":
    unittest.main()
