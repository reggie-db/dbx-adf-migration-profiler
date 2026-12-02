"""Create and remove isolated Azure Data Factory assessment fixtures."""

from __future__ import annotations

import json
import os
import re
import hashlib
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from html import escape
from pathlib import Path
from typing import Any, Protocol


CREATED_BY = "dbx-adf-migration-profiler"
PURPOSE = "adf-migration-assessment-fixture"
DEFAULT_RESOURCE_GROUP_PREFIX = "dbx-adf-profiler"
RESOURCE_GROUP_API_VERSION = "2022-09-01"
RESOURCE_API_VERSION = "2021-04-01"
DATA_FACTORY_API_VERSION = "2018-06-01"
MANAGEMENT_SCOPE = "https://management.azure.com/.default"


class FixtureSafetyError(RuntimeError):
    """Raised when a fixture operation cannot prove that it is safe."""


@dataclass(frozen=True, slots=True)
class StaticToken:
    """Minimal token response compatible with Azure credential consumers."""

    token: str


@dataclass(frozen=True, slots=True)
class StaticTokenCredential:
    """Credential wrapper for a short-lived token loaded from a secret store."""

    access_token: str

    def get_token(self, *_scopes: str, **_kwargs: Any) -> StaticToken:
        access_token = self.access_token.strip()
        if not access_token:
            raise ValueError("access_token is required")
        return StaticToken(access_token)


class AzureFixtureClient(Protocol):
    def put_resource_group(self, name: str, body: dict[str, Any]) -> dict[str, Any]: ...

    def put_resource(self, resource_id: str, api_version: str, body: dict[str, Any]) -> dict[str, Any]: ...

    def get_resource_group(self, name: str) -> dict[str, Any]: ...

    def list_top_level_resources(self, resource_group_name: str) -> list[dict[str, Any]]: ...

    def delete_resource(self, resource_id: str, api_version: str) -> None: ...

    def delete_resource_group(self, name: str) -> None: ...


@dataclass(frozen=True, slots=True)
class SampleEnvironmentConfig:
    """Non-secret configuration for one disposable fixture run."""

    subscription_id: str
    location: str
    run_id: str
    resource_group_prefix: str = DEFAULT_RESOURCE_GROUP_PREFIX
    existing_resource_group_name: str = ""
    expires_hours: int = 8

    def __post_init__(self) -> None:
        if not self.subscription_id.strip():
            raise ValueError("subscription_id is required")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{2,31}", self.run_id):
            raise ValueError("run_id must be 3-32 lowercase letters, numbers, or hyphens")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{2,39}", self.resource_group_prefix):
            raise ValueError("resource_group_prefix must be 3-40 lowercase letters, numbers, or hyphens")
        if self.existing_resource_group_name and not re.fullmatch(
            r"[A-Za-z0-9._()\-]{1,90}", self.existing_resource_group_name
        ):
            raise ValueError("existing_resource_group_name contains unsupported characters")
        if not self.location.strip():
            raise ValueError("location is required")
        if not 1 <= self.expires_hours <= 72:
            raise ValueError("expires_hours must be between 1 and 72")

    @property
    def resource_group_name(self) -> str:
        return self.existing_resource_group_name or f"{self.resource_group_prefix}-{self.run_id}"

    @property
    def uses_existing_resource_group(self) -> bool:
        return bool(self.existing_resource_group_name)

    def tags(self, *, now: datetime | None = None) -> dict[str, str]:
        created_at = now or datetime.now(UTC)
        expires_at = created_at + timedelta(hours=self.expires_hours)
        return {
            "created-by": CREATED_BY,
            "run-id": self.run_id,
            "purpose": PURPOSE,
            "expires-at": expires_at.isoformat(timespec="seconds"),
        }


def load_dotenv(path: str | Path = ".env") -> None:
    """Load simple KEY=VALUE entries without overriding existing variables."""

    dotenv_path = Path(path)
    if not dotenv_path.is_file():
        return
    for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            os.environ.setdefault(key, value.strip().strip('"').strip("'"))


def build_sample_plan(config: SampleEnvironmentConfig, *, now: datetime | None = None) -> dict[str, Any]:
    """Build deterministic generic ADF resources for three assessment outcomes."""

    tags = config.tags(now=now)
    factories = [
        _factory_plan(
            config,
            "supported",
            tags,
            {
                "variables": {"status": {"type": "String", "defaultValue": "pending"}},
                "activities": [
                    {
                        "name": "set_status",
                        "type": "SetVariable",
                        "typeProperties": {"variableName": "status", "value": "ready"},
                    },
                    {
                        "name": "copy_landing_to_curated",
                        "type": "Copy",
                        "dependsOn": [
                            {
                                "activity": "set_status",
                                "dependencyConditions": ["Succeeded"],
                            }
                        ],
                        "policy": {
                            "timeout": "0.01:00:00",
                            "retry": 2,
                            "retryIntervalInSeconds": 30,
                        },
                        "inputs": [
                            {"referenceName": "landing_delimited", "type": "DatasetReference"}
                        ],
                        "outputs": [
                            {"referenceName": "curated_parquet", "type": "DatasetReference"}
                        ],
                        "typeProperties": {
                            "source": {"type": "DelimitedTextSource"},
                            "sink": {"type": "ParquetSink"},
                            "translator": {
                                "type": "TabularTranslator",
                                "mappings": [
                                    {
                                        "source": {"name": "value", "type": "String"},
                                        "sink": {"name": "value", "type": "String"},
                                    }
                                ],
                            },
                            "enableStaging": False,
                        },
                    }
                ],
            },
        ),
        _factory_plan(
            config,
            "constrained",
            tags,
            {
                "parameters": {"items": {"type": "Array", "defaultValue": ["one", "two"]}},
                "activities": [
                    {
                        "name": "for_each_item",
                        "type": "ForEach",
                        "typeProperties": {
                            "items": {"value": "@pipeline().parameters.items", "type": "Expression"},
                            "isSequential": False,
                            "batchCount": 3,
                            "activities": [
                                {
                                    "name": "call_service_with_managed_identity",
                                    "type": "WebActivity",
                                    "typeProperties": {
                                        "method": "GET",
                                        "url": "https://example.invalid/health",
                                        "authentication": {
                                            "type": "MSI",
                                            "resource": "https://management.azure.com/",
                                        },
                                    },
                                }
                            ],
                        },
                    }
                ],
            },
        ),
        _factory_plan(
            config,
            "unsupported",
            tags,
            {
                "activities": [
                    {
                        "name": "unsupported_wait_activity",
                        "type": "Wait",
                        "typeProperties": {"waitTimeInSeconds": 1},
                    }
                ]
            },
        ),
    ]
    return {
        "run_id": config.run_id,
        "location": config.location,
        "resource_group_name": config.resource_group_name,
        "tags": tags,
        "factories": factories,
    }


def create_sample_environment(
    client: AzureFixtureClient,
    config: SampleEnvironmentConfig,
    *,
    confirmation: str,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Create three definition-only ADF fixtures in a dedicated or existing resource group."""

    if confirmation != "CREATE":
        raise FixtureSafetyError('Sample creation requires confirmation="CREATE"')

    plan = build_sample_plan(config, now=now)
    if config.uses_existing_resource_group:
        client.get_resource_group(config.resource_group_name)
    else:
        client.put_resource_group(
            config.resource_group_name,
            {"location": config.location, "tags": plan["tags"]},
        )
    for factory in plan["factories"]:
        client.put_resource(
            factory["resource_id"],
            DATA_FACTORY_API_VERSION,
            {"location": config.location, "tags": plan["tags"], "properties": {}},
        )
        definition_resources = sorted(
            _offline_fixture_resources(factory),
            key=lambda resource: _resource_creation_priority(str(resource["type"])),
        )
        for resource in definition_resources:
            resource_type = str(resource["type"]).rsplit("/", 1)[-1]
            if resource_type == "triggers":
                continue
            resource_name = str(resource["name"]).split("/", 1)[-1]
            client.put_resource(
                f"{factory['resource_id']}/{resource_type}/{_quote(resource_name)}",
                str(resource["apiVersion"]),
                {"properties": resource["properties"]},
            )
        client.put_resource(
            factory["pipeline_resource_id"],
            DATA_FACTORY_API_VERSION,
            {"properties": factory["pipeline_properties"]},
        )
        for resource in definition_resources:
            resource_type = str(resource["type"]).rsplit("/", 1)[-1]
            if resource_type != "triggers":
                continue
            resource_name = str(resource["name"]).split("/", 1)[-1]
            client.put_resource(
                f"{factory['resource_id']}/{resource_type}/{_quote(resource_name)}",
                str(resource["apiVersion"]),
                {"properties": resource["properties"]},
            )

    return {
        "run_id": plan["run_id"],
        "location": plan["location"],
        "resource_group_name": plan["resource_group_name"],
        "resource_group_mode": "existing" if config.uses_existing_resource_group else "dedicated",
        "tags": plan["tags"],
        "factories": [
            {"name": item["name"], "scenario": item["scenario"], "pipeline_name": item["pipeline_name"]}
            for item in plan["factories"]
        ],
    }


def teardown_sample_environment(
    client: AzureFixtureClient,
    config: SampleEnvironmentConfig,
    *,
    confirmation: str,
) -> dict[str, Any]:
    """Delete owned fixtures after proving their identity and ownership."""

    if confirmation != "DELETE":
        raise FixtureSafetyError('Sample teardown requires confirmation="DELETE"')

    try:
        resource_group = client.get_resource_group(config.resource_group_name)
    except (KeyError, RuntimeError) as exc:
        if _is_missing_resource_group_error(exc):
            return {
                "run_id": config.run_id,
                "resource_group_name": config.resource_group_name,
                "resource_group_mode": "existing" if config.uses_existing_resource_group else "dedicated",
                "deleted": False,
                "verified_resource_count": 0,
                "status": "resource_group_absent",
            }
        raise

    if not config.uses_existing_resource_group:
        _assert_matching_tags(resource_group.get("tags"), config.run_id, config.resource_group_name)

    mismatches: list[str] = []
    resources = client.list_top_level_resources(config.resource_group_name)
    expected_resources = {
        item["resource_id"].casefold(): item for item in build_sample_plan(config)["factories"]
    }
    fixture_resources = []
    for resource in resources:
        resource_id = str(resource.get("id") or resource.get("name") or "unknown-resource")
        if config.uses_existing_resource_group and resource_id.casefold() not in expected_resources:
            continue
        fixture_resources.append(resource)
        resource_type = str(resource.get("type") or "")
        if resource_type.casefold() != "microsoft.datafactory/factories":
            mismatches.append(f"{resource_id} has unexpected type {resource_type or 'unknown'}")
            continue
        try:
            _assert_matching_tags(resource.get("tags"), config.run_id, resource_id)
        except FixtureSafetyError as exc:
            mismatches.append(str(exc))

    if mismatches:
        raise FixtureSafetyError("Refusing teardown: " + "; ".join(mismatches))

    if config.uses_existing_resource_group:
        for resource in fixture_resources:
            client.delete_resource(str(resource["id"]), DATA_FACTORY_API_VERSION)
    else:
        client.delete_resource_group(config.resource_group_name)
    return {
        "run_id": config.run_id,
        "resource_group_name": config.resource_group_name,
        "resource_group_mode": "existing" if config.uses_existing_resource_group else "dedicated",
        "deleted": True,
        "verified_resource_count": len(fixture_resources),
        "resource_group_deleted": not config.uses_existing_resource_group,
    }


def write_manifest(manifest: dict[str, Any], output_path: str | Path) -> Path:
    """Write a non-secret fixture manifest for the teardown notebook."""

    path = Path(output_path).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def write_fixture_artifacts(
    manifest: dict[str, Any],
    config: SampleEnvironmentConfig,
    output_directory: str | Path,
) -> dict[str, Any]:
    """Persist a non-secret manifest and one offline ARM template per scenario."""

    output_path = Path(output_directory).expanduser()
    output_path.mkdir(parents=True, exist_ok=True)
    plan = build_sample_plan(config)
    templates: dict[str, str] = {}
    for factory in plan["factories"]:
        template_path = output_path / f"arm-{factory['scenario']}.json"
        template = {
            "$schema": "https://schema.management.azure.com/schemas/2019-04-01/deploymentTemplate.json#",
            "contentVersion": "1.0.0.0",
            "resources": [
                {
                    "type": "Microsoft.DataFactory/factories",
                    "apiVersion": DATA_FACTORY_API_VERSION,
                    "name": factory["name"],
                    "location": config.location,
                    "properties": {},
                },
                {
                    "type": "Microsoft.DataFactory/factories/pipelines",
                    "apiVersion": DATA_FACTORY_API_VERSION,
                    "name": f"{factory['name']}/{factory['pipeline_name']}",
                    "properties": factory["pipeline_properties"],
                },
                *_offline_fixture_resources(factory),
            ],
        }
        template_path.write_text(json.dumps(template, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        templates[factory["scenario"]] = str(template_path)

    completed_manifest = {**manifest, "arm_template_paths": templates}
    manifest_path = write_manifest(completed_manifest, output_path / f"adf-fixture-{config.run_id}.json")
    return {**completed_manifest, "manifest_path": str(manifest_path)}


def render_fixture_html(result: dict[str, Any], *, operation: str) -> str:
    """Render a compact, non-secret fixture operation receipt."""

    title = "ADF fixture setup" if operation == "setup" else "ADF fixture teardown"
    if operation == "setup":
        status = f"Created {len(result.get('factories') or [])} disposable factories"
        details = [
            f"Mode: {result.get('resource_group_mode', 'dedicated')}",
            f"Run ID: {result.get('run_id', '')}",
            "No pipelines or triggers were started.",
        ]
    else:
        status = "Fixture cleanup completed" if result.get("deleted") else "No fixture resources required cleanup"
        details = [
            f"Verified resources: {result.get('verified_resource_count', 0)}",
            f"Resource group deleted: {'yes' if result.get('resource_group_deleted') else 'no'}",
            f"Run ID: {result.get('run_id', '')}",
        ]
    items = "".join(f"<li>{escape(str(item))}</li>" for item in details)
    return f"""
<div style="color:var(--foreground,#111827);background:var(--surface,#f9fafb);border:1px solid var(--border,#d1d5db);border-radius:8px;padding:16px;max-width:760px;font-family:Arial,sans-serif">
  <h2 style="margin:0 48px 4px 0">{escape(title)}</h2>
  <p style="margin:0;color:var(--muted-foreground,#6b7280)">{escape(status)}</p>
  <ul style="margin:12px 0 0;padding-left:20px">{items}</ul>
</div>
""".strip()


class AzureRestClient:
    """Small Azure Resource Manager client backed by an Azure Identity credential."""

    def __init__(self, subscription_id: str, credential: Any) -> None:
        self.subscription_id = subscription_id
        self.credential = credential
        self.base_url = "https://management.azure.com"

    def put_resource_group(self, name: str, body: dict[str, Any]) -> dict[str, Any]:
        resource_id = f"/subscriptions/{self.subscription_id}/resourcegroups/{_quote(name)}"
        return self._request("PUT", resource_id, RESOURCE_GROUP_API_VERSION, body)

    def put_resource(self, resource_id: str, api_version: str, body: dict[str, Any]) -> dict[str, Any]:
        return self._request("PUT", resource_id, api_version, body)

    def get_resource_group(self, name: str) -> dict[str, Any]:
        resource_id = f"/subscriptions/{self.subscription_id}/resourcegroups/{_quote(name)}"
        return self._request("GET", resource_id, RESOURCE_GROUP_API_VERSION)

    def list_top_level_resources(self, resource_group_name: str) -> list[dict[str, Any]]:
        resource_id = (
            f"/subscriptions/{self.subscription_id}/resourceGroups/{_quote(resource_group_name)}/resources"
        )
        response = self._request("GET", resource_id, RESOURCE_API_VERSION)
        return list(response.get("value") or [])

    def delete_resource_group(self, name: str) -> None:
        resource_id = f"/subscriptions/{self.subscription_id}/resourcegroups/{_quote(name)}"
        self._request("DELETE", resource_id, RESOURCE_GROUP_API_VERSION)

    def delete_resource(self, resource_id: str, api_version: str) -> None:
        self._request("DELETE", resource_id, api_version)

    def _request(
        self,
        method: str,
        resource_id: str,
        api_version: str,
        body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        token = self.credential.get_token(MANAGEMENT_SCOPE).token
        url = f"{self.base_url}{resource_id}?api-version={urllib.parse.quote(api_version)}"
        data = None if body is None else json.dumps(body).encode("utf-8")
        request = urllib.request.Request(
            url,
            data=data,
            method=method,
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                payload = response.read()
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Azure ARM {method} failed with HTTP {exc.code}: {detail}") from exc
        if not payload:
            return {}
        return json.loads(payload.decode("utf-8"))


def default_azure_rest_client(subscription_id: str) -> AzureRestClient:
    """Create a REST client using DefaultAzureCredential loaded at runtime."""

    try:
        from azure.identity import DefaultAzureCredential
    except ImportError as exc:
        raise RuntimeError(
            "azure-identity is required for live fixture operations; attach it to the notebook environment"
        ) from exc
    return AzureRestClient(subscription_id, DefaultAzureCredential())


def _factory_plan(
    config: SampleEnvironmentConfig,
    scenario: str,
    tags: dict[str, str],
    pipeline_properties: dict[str, Any],
) -> dict[str, Any]:
    factory_name = _factory_name(config, scenario)
    pipeline_name = f"{scenario}_assessment_pipeline"
    factory_resource_id = (
        f"/subscriptions/{config.subscription_id}/resourceGroups/{_quote(config.resource_group_name)}"
        f"/providers/Microsoft.DataFactory/factories/{_quote(factory_name)}"
    )
    return {
        "name": factory_name,
        "scenario": scenario,
        "tags": tags,
        "resource_id": factory_resource_id,
        "pipeline_name": pipeline_name,
        "pipeline_resource_id": f"{factory_resource_id}/pipelines/{_quote(pipeline_name)}",
        "pipeline_properties": pipeline_properties,
    }


def _offline_fixture_resources(factory: dict[str, Any]) -> list[dict[str, Any]]:
    """Build richer definition-only resources for profiler and LLM validation."""

    factory_name = factory["name"]
    pipeline_name = factory["pipeline_name"]
    scenario = factory["scenario"]
    if scenario == "supported":
        return [
            {
                "type": "Microsoft.DataFactory/factories/linkedservices",
                "apiVersion": DATA_FACTORY_API_VERSION,
                "name": f"{factory_name}/fixture_blob_storage",
                "properties": {
                    "type": "AzureBlobStorage",
                    "annotations": ["fixture", "credential-bearing"],
                    "typeProperties": {
                        "connectionString": "DefaultEndpointsProtocol=https;AccountName=fixture;AccountKey=never-real;EndpointSuffix=core.windows.net;"
                    },
                },
            },
            {
                "type": "Microsoft.DataFactory/factories/datasets",
                "apiVersion": DATA_FACTORY_API_VERSION,
                "name": f"{factory_name}/landing_delimited",
                "properties": {
                    "type": "DelimitedText",
                    "linkedServiceName": {
                        "referenceName": "fixture_blob_storage",
                        "type": "LinkedServiceReference",
                    },
                    "parameters": {"folder": {"type": "String", "defaultValue": "landing"}},
                    "typeProperties": {
                        "location": {
                            "type": "AzureBlobStorageLocation",
                            "container": "fixture",
                            "folderPath": "landing",
                            "fileName": "input.csv",
                        },
                        "columnDelimiter": ",",
                        "firstRowAsHeader": True,
                    },
                },
            },
            {
                "type": "Microsoft.DataFactory/factories/datasets",
                "apiVersion": DATA_FACTORY_API_VERSION,
                "name": f"{factory_name}/curated_parquet",
                "properties": {
                    "type": "Parquet",
                    "linkedServiceName": {
                        "referenceName": "fixture_blob_storage",
                        "type": "LinkedServiceReference",
                    },
                    "typeProperties": {
                        "location": {
                            "type": "AzureBlobStorageLocation",
                            "container": "fixture",
                            "folderPath": "curated",
                            "fileName": "output.parquet",
                        }
                    },
                },
            },
            {
                "type": "Microsoft.DataFactory/factories/triggers",
                "apiVersion": DATA_FACTORY_API_VERSION,
                "name": f"{factory_name}/daily_schedule",
                "properties": {
                    "type": "ScheduleTrigger",
                    "pipelines": [
                        {
                            "pipelineReference": {
                                "referenceName": pipeline_name,
                                "type": "PipelineReference",
                            },
                            "parameters": {},
                        }
                    ],
                    "typeProperties": {
                        "recurrence": {
                            "frequency": "Day",
                            "interval": 1,
                            "startTime": "2026-01-01T00:00:00Z",
                            "timeZone": "UTC",
                        }
                    },
                },
            },
            {
                "type": "Microsoft.DataFactory/factories/integrationruntimes",
                "apiVersion": DATA_FACTORY_API_VERSION,
                "name": f"{factory_name}/auto_resolve_ir",
                "properties": {
                    "type": "Managed",
                    "typeProperties": {"computeProperties": {"location": "AutoResolve"}},
                },
            },
        ]
    if scenario == "constrained":
        return [
            {
                "type": "Microsoft.DataFactory/factories/triggers",
                "apiVersion": DATA_FACTORY_API_VERSION,
                "name": f"{factory_name}/frequent_schedule",
                "properties": {
                    "type": "ScheduleTrigger",
                    "pipelines": [
                        {
                            "pipelineReference": {
                                "referenceName": pipeline_name,
                                "type": "PipelineReference",
                            },
                            "parameters": {"items": ["one", "two"]},
                        }
                    ],
                    "typeProperties": {
                        "recurrence": {
                            "frequency": "Minute",
                            "interval": 15,
                            "startTime": "2026-01-01T00:00:00Z",
                            "timeZone": "UTC",
                        }
                    },
                },
            }
        ]
    return [
        {
            "type": "Microsoft.DataFactory/factories/linkedservices",
            "apiVersion": DATA_FACTORY_API_VERSION,
            "name": f"{factory_name}/unsupported_rest_service",
            "properties": {
                "type": "RestService",
                "typeProperties": {
                    "url": "https://example.invalid/api",
                    "authenticationType": "Anonymous",
                },
            },
        },
        {
            "type": "Microsoft.DataFactory/factories/datasets",
            "apiVersion": DATA_FACTORY_API_VERSION,
            "name": f"{factory_name}/unsupported_excel",
            "properties": {
                "type": "Excel",
                "linkedServiceName": {
                    "referenceName": "unsupported_rest_service",
                    "type": "LinkedServiceReference",
                },
                "typeProperties": {"sheetName": "Sheet1"},
            },
        },
        {
            "type": "Microsoft.DataFactory/factories/integrationruntimes",
            "apiVersion": DATA_FACTORY_API_VERSION,
            "name": f"{factory_name}/self_hosted_ir",
            "properties": {"type": "SelfHosted", "typeProperties": {}},
        },
    ]


def _factory_name(config: SampleEnvironmentConfig, scenario: str) -> str:
    uniqueness = hashlib.sha256(
        f"{config.subscription_id}:{config.run_id}:{scenario}".encode("utf-8")
    ).hexdigest()[:8]
    base = f"adf-{config.run_id}-{scenario}-{uniqueness}"
    return base[:63].rstrip("-")


def _resource_creation_priority(resource_type: str) -> int:
    child_type = resource_type.rsplit("/", 1)[-1].casefold()
    return {
        "linkedservices": 0,
        "integrationruntimes": 1,
        "datasets": 2,
        "credentials": 3,
        "dataflows": 4,
        "triggers": 6,
    }.get(child_type, 5)


def _assert_matching_tags(tags: Any, run_id: str, resource_id: str) -> None:
    if not isinstance(tags, dict):
        raise FixtureSafetyError(f"{resource_id} has no ownership tags")
    expected = {"created-by": CREATED_BY, "run-id": run_id, "purpose": PURPOSE}
    mismatched = [key for key, value in expected.items() if tags.get(key) != value]
    if mismatched:
        raise FixtureSafetyError(f"{resource_id} has mismatched tags: {', '.join(mismatched)}")


def _is_missing_resource_group_error(exc: Exception) -> bool:
    if isinstance(exc, KeyError):
        return True
    message = str(exc)
    return "ResourceGroupNotFound" in message or "HTTP 404" in message


def _quote(value: str) -> str:
    return urllib.parse.quote(value, safe="")
