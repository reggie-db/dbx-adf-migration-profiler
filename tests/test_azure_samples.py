import unittest
from datetime import UTC, datetime

from dbx_adf_migration_profiler.azure_samples import (
    CREATED_BY,
    PURPOSE,
    FixtureSafetyError,
    SampleEnvironmentConfig,
    build_sample_plan,
    create_sample_environment,
    teardown_sample_environment,
    write_fixture_artifacts,
)


class FakeAzureClient:
    def __init__(self) -> None:
        self.resource_group = None
        self.resources = []
        self.deleted = []
        self.writes = []

    def put_resource_group(self, name, body):
        self.resource_group = {"name": name, **body}
        self.writes.append(("resource_group", name))
        return self.resource_group

    def put_resource(self, resource_id, api_version, body):
        self.writes.append(("resource", resource_id, api_version, body))
        if "/pipelines/" not in resource_id:
            self.resources.append(
                {
                    "id": resource_id,
                    "name": resource_id.rsplit("/", 1)[-1],
                    "type": "Microsoft.DataFactory/factories",
                    "tags": body.get("tags"),
                }
            )
        return body

    def get_resource_group(self, name):
        if self.resource_group is None or self.resource_group["name"] != name:
            raise KeyError(name)
        return self.resource_group

    def list_top_level_resources(self, resource_group_name):
        return list(self.resources)

    def delete_resource_group(self, name):
        self.deleted.append(name)


class AzureSamplePlanTest(unittest.TestCase):
    def setUp(self) -> None:
        self.config = SampleEnvironmentConfig(
            subscription_id="00000000-0000-0000-0000-000000000000",
            location="eastus",
            run_id="test-123",
        )

    def test_builds_three_generic_scenarios_with_required_tags(self) -> None:
        plan = build_sample_plan(self.config, now=datetime(2026, 1, 1, tzinfo=UTC))
        self.assertEqual([item["scenario"] for item in plan["factories"]], ["supported", "constrained", "unsupported"])
        self.assertEqual(plan["tags"]["created-by"], CREATED_BY)
        self.assertEqual(plan["tags"]["run-id"], "test-123")
        self.assertEqual(plan["tags"]["purpose"], PURPOSE)
        self.assertIn("expires-at", plan["tags"])

        activities = {
            item["scenario"]: item["pipeline_properties"]["activities"][0]
            for item in plan["factories"]
        }
        self.assertEqual(activities["supported"]["type"], "SetVariable")
        self.assertEqual(activities["constrained"]["type"], "ForEach")
        self.assertEqual(activities["unsupported"]["type"], "Wait")

    def test_create_requires_exact_confirmation_before_writes(self) -> None:
        client = FakeAzureClient()
        with self.assertRaises(FixtureSafetyError):
            create_sample_environment(client, self.config, confirmation="yes")
        self.assertEqual(client.writes, [])

    def test_create_and_teardown_matching_fixture(self) -> None:
        client = FakeAzureClient()
        manifest = create_sample_environment(client, self.config, confirmation="CREATE")
        result = teardown_sample_environment(client, self.config, confirmation="DELETE")
        self.assertEqual(len(manifest["factories"]), 3)
        self.assertEqual(result["verified_resource_count"], 3)
        self.assertEqual(client.deleted, [self.config.resource_group_name])

    def test_writes_offline_templates_for_each_scenario(self) -> None:
        client = FakeAzureClient()
        manifest = create_sample_environment(client, self.config, confirmation="CREATE")
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as directory:
            result = write_fixture_artifacts(manifest, self.config, directory)
            self.assertEqual(set(result["arm_template_paths"]), {"supported", "constrained", "unsupported"})
            for path in result["arm_template_paths"].values():
                self.assertTrue(path.endswith(".json"))

    def test_teardown_requires_exact_confirmation(self) -> None:
        client = FakeAzureClient()
        create_sample_environment(client, self.config, confirmation="CREATE")
        with self.assertRaises(FixtureSafetyError):
            teardown_sample_environment(client, self.config, confirmation="delete")
        self.assertEqual(client.deleted, [])

    def test_teardown_refuses_mismatched_resource_tags(self) -> None:
        client = FakeAzureClient()
        create_sample_environment(client, self.config, confirmation="CREATE")
        client.resources[0]["tags"]["run-id"] = "other-run"
        with self.assertRaisesRegex(FixtureSafetyError, "mismatched tags"):
            teardown_sample_environment(client, self.config, confirmation="DELETE")
        self.assertEqual(client.deleted, [])

    def test_teardown_refuses_unrelated_resource_type(self) -> None:
        client = FakeAzureClient()
        create_sample_environment(client, self.config, confirmation="CREATE")
        client.resources.append(
            {
                "id": "/subscriptions/example/resourceGroups/example/providers/Microsoft.Storage/storageAccounts/shared",
                "type": "Microsoft.Storage/storageAccounts",
                "tags": self.config.tags(),
            }
        )
        with self.assertRaisesRegex(FixtureSafetyError, "unexpected type"):
            teardown_sample_environment(client, self.config, confirmation="DELETE")
        self.assertEqual(client.deleted, [])


if __name__ == "__main__":
    unittest.main()
