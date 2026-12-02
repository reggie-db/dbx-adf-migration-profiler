import unittest
from datetime import UTC, datetime

from dbx_adf_migration_profiler.azure_samples import (
    CREATED_BY,
    PURPOSE,
    FixtureSafetyError,
    SampleEnvironmentConfig,
    StaticTokenCredential,
    _offline_fixture_resources,
    build_sample_plan,
    create_sample_environment,
    render_fixture_html,
    teardown_sample_environment,
    write_fixture_artifacts,
)


class FakeAzureClient:
    def __init__(self) -> None:
        self.resource_group = None
        self.resources = []
        self.deleted = []
        self.deleted_resources = []
        self.writes = []

    def put_resource_group(self, name, body):
        self.resource_group = {"name": name, **body}
        self.writes.append(("resource_group", name))
        return self.resource_group

    def put_resource(self, resource_id, api_version, body):
        self.writes.append(("resource", resource_id, api_version, body))
        child_resource_markers = (
            "/pipelines/",
            "/linkedservices/",
            "/datasets/",
            "/triggers/",
            "/integrationruntimes/",
        )
        if not any(marker in resource_id for marker in child_resource_markers):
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

    def delete_resource(self, resource_id, api_version):
        self.deleted_resources.append((resource_id, api_version))
        self.resources = [resource for resource in self.resources if resource["id"] != resource_id]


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
        integration_runtime_names = [
            resource["name"].split("/", 1)[-1]
            for factory in plan["factories"]
            for resource in _offline_fixture_resources(factory)
            if resource["type"].endswith("/integrationruntimes")
        ]
        self.assertTrue(integration_runtime_names)
        self.assertTrue(all("_" not in name for name in integration_runtime_names))

    def test_static_token_credential_strips_secret_store_newlines(self) -> None:
        credential = StaticTokenCredential("  token-value\n")
        self.assertEqual(credential.get_token().token, "token-value")

    def test_create_requires_exact_confirmation_before_writes(self) -> None:
        client = FakeAzureClient()
        with self.assertRaises(FixtureSafetyError):
            create_sample_environment(client, self.config, confirmation="yes")
        self.assertEqual(client.writes, [])

    def test_create_and_teardown_matching_fixture(self) -> None:
        client = FakeAzureClient()
        manifest = create_sample_environment(client, self.config, confirmation="CREATE")
        supported_writes = [
            write[1]
            for write in client.writes
            if write[0] == "resource" and "supported" in write[1]
        ]
        self.assertLess(
            next(index for index, resource_id in enumerate(supported_writes) if "/linkedservices/" in resource_id),
            next(index for index, resource_id in enumerate(supported_writes) if "/datasets/" in resource_id),
        )
        self.assertLess(
            next(index for index, resource_id in enumerate(supported_writes) if "/datasets/" in resource_id),
            next(index for index, resource_id in enumerate(supported_writes) if "/pipelines/" in resource_id),
        )
        self.assertLess(
            next(index for index, resource_id in enumerate(supported_writes) if "/pipelines/" in resource_id),
            next(index for index, resource_id in enumerate(supported_writes) if "/triggers/" in resource_id),
        )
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

    def test_existing_resource_group_mode_deletes_only_owned_fixtures(self) -> None:
        config = SampleEnvironmentConfig(
            subscription_id=self.config.subscription_id,
            location=self.config.location,
            run_id=self.config.run_id,
            existing_resource_group_name="existing-test-rg",
        )
        client = FakeAzureClient()
        client.resource_group = {"name": config.resource_group_name, "location": config.location, "tags": {}}
        client.resources.append(
            {
                "id": "/subscriptions/example/resourceGroups/existing-test-rg/providers/Microsoft.Storage/storageAccounts/shared",
                "type": "Microsoft.Storage/storageAccounts",
                "tags": {},
            }
        )

        create_sample_environment(client, config, confirmation="CREATE")
        result = teardown_sample_environment(client, config, confirmation="DELETE")

        self.assertEqual(result["resource_group_mode"], "existing")
        self.assertFalse(result["resource_group_deleted"])
        self.assertEqual(len(client.deleted_resources), 3)
        self.assertEqual(client.deleted, [])
        self.assertEqual(len(client.resources), 1)

    def test_existing_resource_group_teardown_cleans_partial_fixture_creation(self) -> None:
        config = SampleEnvironmentConfig(
            subscription_id=self.config.subscription_id,
            location=self.config.location,
            run_id=self.config.run_id,
            existing_resource_group_name="existing-test-rg",
        )
        client = FakeAzureClient()
        client.resource_group = {"name": config.resource_group_name, "location": config.location, "tags": {}}
        create_sample_environment(client, config, confirmation="CREATE")
        client.resources = client.resources[:1]

        result = teardown_sample_environment(client, config, confirmation="DELETE")

        self.assertEqual(result["verified_resource_count"], 1)
        self.assertEqual(len(client.deleted_resources), 1)
        self.assertEqual(client.resources, [])

    def test_missing_resource_group_teardown_is_idempotent(self) -> None:
        client = FakeAzureClient()
        result = teardown_sample_environment(client, self.config, confirmation="DELETE")
        self.assertEqual(result["status"], "resource_group_absent")
        self.assertFalse(result["deleted"])

    def test_fixture_html_is_non_secret_and_operation_specific(self) -> None:
        setup_html = render_fixture_html(
            {"factories": [{}, {}, {}], "resource_group_mode": "existing", "run_id": "test-123"},
            operation="setup",
        )
        teardown_html = render_fixture_html(
            {"deleted": True, "verified_resource_count": 3, "resource_group_deleted": False, "run_id": "test-123"},
            operation="teardown",
        )
        self.assertIn("Created 3 disposable factories", setup_html)
        self.assertIn("Resource group deleted: no", teardown_html)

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
