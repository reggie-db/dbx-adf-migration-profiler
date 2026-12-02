"""Comprehensive, read-only Azure Data Factory migration evidence collection."""

from __future__ import annotations

import copy
import json
import re
import warnings
from collections import Counter, defaultdict
from dataclasses import asdict, is_dataclass
from datetime import UTC, datetime, timedelta
from enum import Enum
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping


SCHEMA_VERSION = "2.0"
SENSITIVE_KEYS = {
    "access_key",
    "access_token",
    "account_key",
    "api_key",
    "client_secret",
    "connection_string",
    "connectionstring",
    "password",
    "private_key",
    "sas_token",
    "secret_access_key",
    "secure_string",
    "shared_access_key",
    "token",
}
SECRET_TEXT_PATTERNS = (
    re.compile(r"(?i)(AccountKey|SharedAccessKey|Password|ClientSecret)=([^;\s]+)"),
    re.compile(r"(?i)([?&](?:sig|se|sp|sv|token|key)=)([^&\s]+)"),
)
RESOURCE_KIND_BY_SUFFIX = {
    "factories": "factories",
    "pipelines": "pipelines",
    "datasets": "datasets",
    "linkedservices": "linked_services",
    "triggers": "triggers",
    "integrationruntimes": "integration_runtimes",
    "dataflows": "data_flows",
    "credentials": "credentials",
    "globalparameters": "global_parameters",
    "managedvirtualnetworks": "managed_virtual_networks",
    "managedprivateendpoints": "managed_private_endpoints",
}
GIT_DIRECTORY_KINDS = {
    "factory": "factories",
    "factories": "factories",
    "pipeline": "pipelines",
    "pipelines": "pipelines",
    "dataset": "datasets",
    "datasets": "datasets",
    "linkedservice": "linked_services",
    "linkedservices": "linked_services",
    "linked_service": "linked_services",
    "linked_services": "linked_services",
    "trigger": "triggers",
    "triggers": "triggers",
    "integrationruntime": "integration_runtimes",
    "integrationruntimes": "integration_runtimes",
    "integration_runtime": "integration_runtimes",
    "integration_runtimes": "integration_runtimes",
    "dataflow": "data_flows",
    "dataflows": "data_flows",
    "data_flow": "data_flows",
    "data_flows": "data_flows",
    "credential": "credentials",
    "credentials": "credentials",
    "globalparameter": "global_parameters",
    "globalparameters": "global_parameters",
    "global_parameter": "global_parameters",
    "global_parameters": "global_parameters",
}
NESTED_ACTIVITY_KEYS = (
    "activities",
    "ifTrueActivities",
    "ifFalseActivities",
    "if_true_activities",
    "if_false_activities",
)


def to_plain(value: Any) -> Any:
    """Convert SDK objects, dataclasses, enums, and datetime values to JSON-safe data."""

    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat()
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Path):
        return str(value)
    if is_dataclass(value):
        return {key: to_plain(item) for key, item in asdict(value).items()}
    if hasattr(value, "as_dict") and callable(value.as_dict):
        return to_plain(value.as_dict())
    if isinstance(value, Mapping):
        return {str(key): to_plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [to_plain(item) for item in value]
    if hasattr(value, "__dict__"):
        return {
            str(key): to_plain(item)
            for key, item in vars(value).items()
            if not str(key).startswith("_")
        }
    return repr(value)


def sanitize(value: Any, *, key: str = "") -> Any:
    """Remove credential material while retaining migration-relevant structure."""

    normalized_key = re.sub(r"[^a-z0-9]+", "_", key.casefold()).strip("_")
    if normalized_key in SENSITIVE_KEYS or normalized_key.endswith(("_password", "_secret", "_token")):
        return {"redacted": True, "value_type": type(value).__name__}

    plain = to_plain(value)
    if isinstance(plain, str):
        sanitized_text = plain
        sanitized_text = SECRET_TEXT_PATTERNS[0].sub(lambda match: f"{match.group(1)}=[REDACTED]", sanitized_text)
        sanitized_text = SECRET_TEXT_PATTERNS[1].sub(lambda match: f"{match.group(1)}[REDACTED]", sanitized_text)
        return sanitized_text
    if isinstance(plain, list):
        return [sanitize(item) for item in plain]
    if isinstance(plain, dict):
        return {str(child_key): sanitize(item, key=str(child_key)) for child_key, item in plain.items()}
    return plain


def collect_findings(
    *,
    mode: str,
    arm_template_path: str = "",
    git_export_path: str = "",
    tenant_id: str = "",
    client_id: str = "",
    client_secret: str = "",
    subscription_id: str = "",
    resource_group_name: str = "",
    factory_name: str = "",
    history_days: int = 30,
    max_pipeline_runs: int = 200,
    max_activity_runs: int = 1000,
) -> dict[str, Any]:
    """Collect source definitions, SDK metadata, wkmigrate diagnostics, and runtime evidence."""

    if mode not in {"factory", "arm_template", "git_export"}:
        raise ValueError("mode must be one of: factory, arm_template, git_export")
    if not 0 <= history_days <= 365:
        raise ValueError("history_days must be between 0 and 365")
    if not 1 <= max_pipeline_runs <= 5000:
        raise ValueError("max_pipeline_runs must be between 1 and 5000")
    if not 0 <= max_activity_runs <= 20000:
        raise ValueError("max_activity_runs must be between 0 and 20000")

    profile, installed_version, definitions, sdk_evidence, collection_errors = _collect_source(
        mode=mode,
        arm_template_path=arm_template_path,
        git_export_path=git_export_path,
        tenant_id=tenant_id,
        client_id=client_id,
        client_secret=client_secret,
        subscription_id=subscription_id,
        resource_group_name=resource_group_name,
        factory_name=factory_name,
        history_days=history_days,
        max_pipeline_runs=max_pipeline_runs,
        max_activity_runs=max_activity_runs,
    )
    profile_plain = sanitize(profile)
    static_analysis = analyze_definitions(definitions)
    diagnostics, diagnostic_errors = run_wkmigrate_diagnostics(definitions)
    collection_errors.extend(diagnostic_errors)

    findings = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(UTC).isoformat(),
        "source": {
            "mode": mode,
            "factory_name": profile_plain.get("factory_name", factory_name or "Unknown"),
            "arm_template_path": str(Path(arm_template_path).name) if arm_template_path else "",
            "git_export_path": str(Path(git_export_path).name) if git_export_path else "",
        },
        "tools": {
            "wkmigrate": {
                "version": installed_version,
                "pinned_commit": "68ffd0d0981369b356d56d6697b91032e51571b0",
            },
            "azure_mgmt_datafactory": {"version": _package_version("azure-mgmt-datafactory")},
            "databricks_sdk": {"version": _package_version("databricks-sdk")},
        },
        "inventory": {kind: len(items) for kind, items in definitions.items()},
        "definitions": sanitize(definitions),
        "static_analysis": sanitize(static_analysis),
        "wkmigrate": {
            "profile": profile_plain,
            "capabilities": diagnostics["capabilities"],
            "pipelines": diagnostics["pipelines"],
        },
        "azure_sdk": sanitize(sdk_evidence),
        "collection_errors": sanitize(collection_errors),
        "safety": {
            "source_mutations": False,
            "target_workspace_mutations": False,
            "diagnostic_translation_in_memory": True,
            "prepared_artifacts_persisted": False,
            "credential_values_persisted": False,
            "redaction": "Credential-shaped fields and secret-bearing strings are replaced before persistence.",
        },
    }
    findings["summary"] = summarize_findings(findings)
    return findings


def write_findings(findings: dict[str, Any], output_directory: str | Path) -> str:
    """Write the complete sanitized evidence package to findings.json."""

    output_path = Path(output_directory).expanduser()
    output_path.mkdir(parents=True, exist_ok=True)
    findings_path = output_path / "findings.json"
    findings_path.write_text(json.dumps(findings, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return str(findings_path)


def analyze_definitions(definitions: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """Derive migration-relevant structure from complete ADF definitions."""

    linked_service_types = Counter()
    dataset_types = Counter()
    trigger_types = Counter()
    integration_runtime_types = Counter()
    activity_types = Counter()
    authentication_types = Counter()
    expression_functions = Counter()
    referenced_pipelines: dict[str, list[str]] = defaultdict(list)
    referenced_datasets: dict[str, list[str]] = defaultdict(list)
    referenced_linked_services: dict[str, list[str]] = defaultdict(list)
    pipeline_summaries: list[dict[str, Any]] = []

    for linked_service in definitions.get("linked_services", []):
        linked_service_types[_definition_type(linked_service)] += 1
        for auth_type in _authentication_types(linked_service):
            authentication_types[auth_type] += 1

    for dataset in definitions.get("datasets", []):
        dataset_types[_definition_type(dataset)] += 1
        linked_service_name = _reference_name(_properties(dataset).get("linkedServiceName")) or _reference_name(
            _properties(dataset).get("linked_service_name")
        )
        if linked_service_name:
            referenced_linked_services[_definition_name(dataset)].append(linked_service_name)

    for trigger in definitions.get("triggers", []):
        trigger_types[_definition_type(trigger)] += 1

    for integration_runtime in definitions.get("integration_runtimes", []):
        integration_runtime_types[_definition_type(integration_runtime)] += 1

    for pipeline in definitions.get("pipelines", []):
        properties = _properties(pipeline)
        activities = list(iter_activities(properties.get("activities") or []))
        expressions = _find_expressions(properties)
        for expression in expressions:
            for function_name in re.findall(r"@([A-Za-z][A-Za-z0-9_]*)\s*\(", expression):
                expression_functions[function_name] += 1
        activity_rows = []
        for depth, activity in activities:
            activity_type = str(activity.get("type") or "Unknown")
            activity_name = str(activity.get("name") or "Unnamed")
            activity_types[activity_type] += 1
            activity_type_properties = activity.get("typeProperties") or activity.get("type_properties") or {}
            activity_authentication = activity_type_properties.get("authentication")
            if isinstance(activity_authentication, dict) and activity_authentication.get("type"):
                authentication_types[str(activity_authentication["type"])] += 1
            input_names = _reference_names(activity.get("inputs"))
            output_names = _reference_names(activity.get("outputs"))
            execute_pipeline_reference = _reference_name(
                (activity.get("typeProperties") or activity.get("type_properties") or {}).get("pipeline")
            )
            pipeline_name = _definition_name(pipeline)
            if execute_pipeline_reference:
                referenced_pipelines[pipeline_name].append(execute_pipeline_reference)
            for dataset_name in [*input_names, *output_names]:
                referenced_datasets[pipeline_name].append(dataset_name)
            activity_rows.append(
                {
                    "name": activity_name,
                    "type": activity_type,
                    "depth": depth,
                    "depends_on": sanitize(activity.get("dependsOn") or activity.get("depends_on") or []),
                    "inputs": input_names,
                    "outputs": output_names,
                    "policy": sanitize(activity.get("policy") or {}),
                    "definition": sanitize(activity),
                }
            )

        pipeline_summaries.append(
            {
                "name": _definition_name(pipeline),
                "folder": sanitize(properties.get("folder") or {}),
                "annotations": sanitize(properties.get("annotations") or []),
                "parameters": sanitize(properties.get("parameters") or {}),
                "variables": sanitize(properties.get("variables") or {}),
                "concurrency": properties.get("concurrency"),
                "activity_count": len(activity_rows),
                "maximum_nesting_depth": max((row["depth"] for row in activity_rows), default=0),
                "expressions": expressions,
                "activities": activity_rows,
            }
        )

    return {
        "pipelines": pipeline_summaries,
        "type_counts": {
            "activities": dict(sorted(activity_types.items())),
            "datasets": dict(sorted(dataset_types.items())),
            "linked_services": dict(sorted(linked_service_types.items())),
            "triggers": dict(sorted(trigger_types.items())),
            "integration_runtimes": dict(sorted(integration_runtime_types.items())),
            "authentication": dict(sorted(authentication_types.items())),
            "expression_functions": dict(sorted(expression_functions.items())),
        },
        "dependencies": {
            "pipeline_to_pipeline": {key: sorted(set(value)) for key, value in referenced_pipelines.items()},
            "pipeline_to_dataset": {key: sorted(set(value)) for key, value in referenced_datasets.items()},
            "dataset_to_linked_service": {
                key: sorted(set(value)) for key, value in referenced_linked_services.items()
            },
        },
        "migration_signals": {
            "self_hosted_integration_runtimes": [
                _definition_name(item)
                for item in definitions.get("integration_runtimes", [])
                if "selfhosted" in _definition_type(item).replace("-", "").casefold()
            ],
            "credential_bearing_linked_services": [
                _definition_name(item)
                for item in definitions.get("linked_services", [])
                if _contains_sensitive_key(item)
            ],
            "pipelines_with_nested_control_flow": [
                row["name"] for row in pipeline_summaries if row["maximum_nesting_depth"] > 0
            ],
            "pipelines_with_expressions": [row["name"] for row in pipeline_summaries if row["expressions"]],
        },
    }


def run_wkmigrate_diagnostics(
    definitions: dict[str, list[dict[str, Any]]],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Run wkmigrate profile-adjacent phases in memory and capture diagnostics only."""

    errors: list[dict[str, Any]] = []
    try:
        from wkmigrate.definition_stores.pipeline_adapter import PipelineAdapter
        from wkmigrate.enums.source_property_case import SourcePropertyCase
        from wkmigrate.preparers.preparer import prepare_workflow
        from wkmigrate.profiler import (
            SUPPORTED_ACTIVITY_TYPES,
            SUPPORTED_DATASET_TYPES,
            SUPPORTED_LINKED_SERVICE_TYPES,
        )
        from wkmigrate.translators.pipeline_translators.pipeline_translator import translate_pipeline
        from wkmigrate.utils import normalize_arm_pipeline, recursive_camel_to_snake
    except ImportError as exc:
        raise RuntimeError("wkmigrate is required for diagnostic collection") from exc

    normalized_datasets = {
        _definition_name(item): _flatten_resource_type_properties(
            recursive_camel_to_snake(copy.deepcopy(item))
        )
        for item in definitions.get("datasets", [])
    }
    normalized_linked_services = {
        _definition_name(item): _flatten_resource_type_properties(
            recursive_camel_to_snake(copy.deepcopy(item))
        )
        for item in definitions.get("linked_services", [])
    }

    def get_dataset(name: str) -> dict[str, Any]:
        if name not in normalized_datasets:
            raise ValueError(f'Dataset "{name}" was referenced but not collected')
        dataset = copy.deepcopy(normalized_datasets[name])
        properties = dataset.get("properties") or {}
        linked_service_reference = properties.get("linked_service_name") or {}
        linked_service_name = linked_service_reference.get("reference_name")
        if linked_service_name:
            dataset["linked_service_definition"] = get_linked_service(str(linked_service_name))
        return dataset

    def get_linked_service(name: str) -> dict[str, Any]:
        if name not in normalized_linked_services:
            raise ValueError(f'Linked service "{name}" was referenced but not collected')
        return copy.deepcopy(normalized_linked_services[name])

    adapter = PipelineAdapter(
        get_dataset=get_dataset,
        get_linked_service=get_linked_service,
        source_property_case=SourcePropertyCase.SNAKE,
    )
    pipeline_results = []
    for source_pipeline in definitions.get("pipelines", []):
        pipeline_name = _definition_name(source_pipeline)
        try:
            normalized = recursive_camel_to_snake(copy.deepcopy(source_pipeline))
            normalized = normalize_arm_pipeline(normalized)
            normalized["activities"] = [
                _normalize_nested_activity(item) for item in normalized.get("activities") or []
            ]
            trigger = _trigger_for_pipeline(definitions.get("triggers", []), pipeline_name)
            normalized_trigger = _normalize_trigger_for_translation(
                recursive_camel_to_snake(copy.deepcopy(trigger))
            ) if trigger else None
            enriched = adapter.adapt(normalized, normalized_trigger)
            translated = translate_pipeline(enriched)
            translated_plain = sanitize(translated)
            unsupported_placeholders = _find_string_paths(translated_plain, "/UNSUPPORTED_ADF_ACTIVITY")
            preparation = _prepare_diagnostic_preview(prepare_workflow, translated)
            pipeline_results.append(
                {
                    "pipeline_name": pipeline_name,
                    "translation_status": "completed",
                    "translation": translated_plain,
                    "unsupported_value_count": _count_key(translated_plain, "message"),
                    "unsupported_placeholders": unsupported_placeholders,
                    "not_translatable": translated_plain.get("not_translatable", []),
                    "preparation": preparation,
                }
            )
        except Exception as exc:
            error = {
                "phase": "wkmigrate_translate_prepare",
                "pipeline_name": pipeline_name,
                "error_type": type(exc).__name__,
                "message": str(exc),
            }
            errors.append(error)
            pipeline_results.append(
                {
                    "pipeline_name": pipeline_name,
                    "translation_status": "failed",
                    "error": error,
                }
            )

    observed_activity_types = set(_observed_activity_types(definitions))
    observed_dataset_types = {_definition_type(item) for item in definitions.get("datasets", [])}
    observed_linked_service_types = {
        _definition_type(item) for item in definitions.get("linked_services", [])
    }
    capabilities = {
        "supported_activity_types": sorted(SUPPORTED_ACTIVITY_TYPES),
        "supported_dataset_types": sorted(SUPPORTED_DATASET_TYPES),
        "supported_linked_service_types": sorted(SUPPORTED_LINKED_SERVICE_TYPES),
        "observed": {
            "activities": _classify_types(observed_activity_types, set(SUPPORTED_ACTIVITY_TYPES)),
            "datasets": _classify_types(observed_dataset_types, set(SUPPORTED_DATASET_TYPES)),
            "linked_services": _classify_types(
                observed_linked_service_types, set(SUPPORTED_LINKED_SERVICE_TYPES)
            ),
        },
    }
    return {"capabilities": capabilities, "pipelines": pipeline_results}, errors


def summarize_findings(findings: dict[str, Any]) -> dict[str, Any]:
    """Create deterministic headline metrics for displays and LLM grounding."""

    profile = findings.get("wkmigrate", {}).get("profile", {})
    diagnostic_pipelines = findings.get("wkmigrate", {}).get("pipelines", [])
    failed_diagnostics = [
        item["pipeline_name"] for item in diagnostic_pipelines if item.get("translation_status") != "completed"
    ]
    unsupported = findings.get("wkmigrate", {}).get("capabilities", {}).get("observed", {})
    runtime_history = findings.get("azure_sdk", {}).get("runtime_history", {})
    return {
        "factory_name": profile.get("factory_name") or findings.get("source", {}).get("factory_name") or "Unknown",
        "pipeline_count": findings.get("inventory", {}).get("pipelines", 0),
        "activity_count": sum(
            findings.get("static_analysis", {}).get("type_counts", {}).get("activities", {}).values()
        ),
        "unsupported_activity_types": unsupported.get("activities", {}).get("unsupported", []),
        "unsupported_dataset_types": unsupported.get("datasets", {}).get("unsupported", []),
        "unsupported_linked_service_types": unsupported.get("linked_services", {}).get("unsupported", []),
        "diagnostic_failures": failed_diagnostics,
        "pipeline_run_count": runtime_history.get("pipeline_run_count", 0),
        "activity_run_count": runtime_history.get("activity_run_count", 0),
        "collection_error_count": len(findings.get("collection_errors", [])),
    }


def iter_activities(activities: Iterable[dict[str, Any]], depth: int = 0) -> Iterable[tuple[int, dict[str, Any]]]:
    """Yield every activity, including nested control-flow branches."""

    for activity in activities:
        if not isinstance(activity, dict):
            continue
        yield depth, activity
        type_properties = activity.get("typeProperties") or activity.get("type_properties") or {}
        for nested_key in NESTED_ACTIVITY_KEYS:
            nested = type_properties.get(nested_key)
            if isinstance(nested, list):
                yield from iter_activities(nested, depth + 1)


def _collect_source(**settings: Any) -> tuple[Any, str, dict[str, list[dict[str, Any]]], dict[str, Any], list[dict[str, Any]]]:
    from wkmigrate.clients.factory_client import FactoryClient
    from wkmigrate.profiler import profile_factory

    mode = settings["mode"]
    errors: list[dict[str, Any]] = []
    sdk_evidence: dict[str, Any] = {"available": mode == "factory"}
    if mode == "arm_template":
        path = Path(settings["arm_template_path"])
        if not path.is_file():
            raise ValueError("arm_template_path must point to an ARM template JSON file")
        template = json.loads(path.read_text(encoding="utf-8"))
        profile = profile_factory(template=template, factory_name=settings["factory_name"] or None)
        definitions = _definitions_from_arm(template)
    elif mode == "git_export":
        path = Path(settings["git_export_path"])
        if not path.is_dir():
            raise ValueError("git_export_path must point to an ADF Git export directory")
        profile = profile_factory(template_path=path, factory_name=settings["factory_name"] or None)
        definitions = _definitions_from_git(path)
    else:
        required = {
            name: settings[name]
            for name in (
                "tenant_id",
                "client_id",
                "client_secret",
                "subscription_id",
                "resource_group_name",
                "factory_name",
            )
        }
        missing = sorted(name for name, value in required.items() if not value)
        if missing:
            raise ValueError(f"factory mode is missing required settings: {', '.join(missing)}")
        client = FactoryClient(**required)
        profile = profile_factory(client=client)
        definitions, sdk_evidence, errors = _definitions_from_factory(
            client,
            history_days=settings["history_days"],
            max_pipeline_runs=settings["max_pipeline_runs"],
            max_activity_runs=settings["max_activity_runs"],
        )
    return profile, _package_version("wkmigrate"), definitions, sdk_evidence, errors


def _definitions_from_arm(template: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    definitions = _empty_definitions()

    def visit(resources: Iterable[dict[str, Any]]) -> None:
        for resource in resources:
            if not isinstance(resource, dict):
                continue
            resource_type = str(resource.get("type") or "").replace("_", "").casefold()
            suffix = resource_type.rsplit("/", 1)[-1]
            kind = RESOURCE_KIND_BY_SUFFIX.get(suffix)
            if kind:
                definitions[kind].append(copy.deepcopy(resource))
            nested_resources = resource.get("resources")
            if isinstance(nested_resources, list):
                visit(nested_resources)

    visit(template.get("resources") or [])
    return definitions


def _definitions_from_git(root: Path) -> dict[str, list[dict[str, Any]]]:
    definitions = _empty_definitions()
    seen_paths: set[Path] = set()
    for path in sorted(root.rglob("*.json")):
        parent_key = re.sub(r"[^a-z0-9]+", "", path.parent.name.casefold())
        kind = GIT_DIRECTORY_KINDS.get(parent_key)
        if not kind:
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        rows = payload if isinstance(payload, list) else [payload]
        definitions[kind].extend(copy.deepcopy(row) for row in rows if isinstance(row, dict))
        seen_paths.add(path)
    if not definitions["pipelines"]:
        raise ValueError(f"No pipeline JSON definitions were found under {root}")
    return definitions


def _definitions_from_factory(
    client: Any,
    *,
    history_days: int,
    max_pipeline_runs: int,
    max_activity_runs: int,
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, Any], list[dict[str, Any]]]:
    definitions = _empty_definitions()
    errors: list[dict[str, Any]] = []
    management_client = client.management_client
    resource_group_name = client.resource_group_name
    factory_name = client.factory_name

    factory = management_client.factories.get(resource_group_name, factory_name)
    definitions["factories"] = [to_plain(factory)] if factory else []
    collectors: tuple[tuple[str, Callable[[], Any]], ...] = (
        ("pipelines", client.list_pipelines),
        ("datasets", client.list_datasets),
        ("linked_services", client.list_linked_services),
        ("triggers", client.list_triggers),
        ("integration_runtimes", client.list_integration_runtimes),
        ("data_flows", lambda: management_client.data_flows.list_by_factory(resource_group_name, factory_name)),
        (
            "credentials",
            lambda: management_client.credential_operations.list_by_factory(resource_group_name, factory_name),
        ),
        (
            "global_parameters",
            lambda: management_client.global_parameters.list_by_factory(resource_group_name, factory_name),
        ),
        (
            "managed_virtual_networks",
            lambda: management_client.managed_virtual_networks.list_by_factory(resource_group_name, factory_name),
        ),
        (
            "private_endpoint_connections",
            lambda: management_client.private_end_point_connections.list_by_factory(
                resource_group_name, factory_name
            ),
        ),
        (
            "change_data_capture",
            lambda: management_client.change_data_capture.list_by_factory(resource_group_name, factory_name),
        ),
    )
    for kind, collector in collectors:
        try:
            definitions[kind] = [to_plain(item) for item in collector()]
        except Exception as exc:
            errors.append(_collection_error(f"azure_sdk.{kind}", exc))

    for virtual_network in definitions.get("managed_virtual_networks", []):
        network_name = _definition_name(virtual_network)
        if not network_name:
            continue
        try:
            endpoints = management_client.managed_private_endpoints.list_by_factory(
                resource_group_name, factory_name, network_name
            )
            definitions["managed_private_endpoints"].extend(to_plain(item) for item in endpoints)
        except Exception as exc:
            errors.append(_collection_error(f"azure_sdk.managed_private_endpoints.{network_name}", exc))

    runtime_status = []
    for runtime in definitions.get("integration_runtimes", []):
        runtime_name = _definition_name(runtime)
        if not runtime_name:
            continue
        try:
            status = management_client.integration_runtimes.get_status(
                resource_group_name, factory_name, runtime_name
            )
            runtime_status.append({"name": runtime_name, "status": to_plain(status)})
        except Exception as exc:
            errors.append(_collection_error(f"azure_sdk.integration_runtime_status.{runtime_name}", exc))

    runtime_history = _collect_runtime_history(
        management_client,
        resource_group_name=resource_group_name,
        factory_name=factory_name,
        history_days=history_days,
        max_pipeline_runs=max_pipeline_runs,
        max_activity_runs=max_activity_runs,
        errors=errors,
    )
    sdk_evidence = {
        "available": True,
        "factory": to_plain(factory),
        "integration_runtime_status": runtime_status,
        "runtime_history": runtime_history,
    }
    return definitions, sdk_evidence, errors


def _collect_runtime_history(
    management_client: Any,
    *,
    resource_group_name: str,
    factory_name: str,
    history_days: int,
    max_pipeline_runs: int,
    max_activity_runs: int,
    errors: list[dict[str, Any]],
) -> dict[str, Any]:
    if history_days == 0:
        return {"history_days": 0, "pipeline_runs": [], "activity_runs": [], "trigger_runs": []}
    from azure.mgmt.datafactory.models import RunFilterParameters

    end_time = datetime.now(UTC)
    start_time = end_time - timedelta(days=history_days)
    filter_parameters = RunFilterParameters(last_updated_after=start_time, last_updated_before=end_time)
    pipeline_runs: list[dict[str, Any]] = []
    activity_runs: list[dict[str, Any]] = []
    trigger_runs: list[dict[str, Any]] = []
    try:
        response = management_client.pipeline_runs.query_by_factory(
            resource_group_name, factory_name, filter_parameters
        )
        pipeline_runs = [to_plain(item) for item in list(response.value or [])[:max_pipeline_runs]]
    except Exception as exc:
        errors.append(_collection_error("azure_sdk.pipeline_runs", exc))

    for pipeline_run in pipeline_runs:
        if len(activity_runs) >= max_activity_runs:
            break
        run_id = str(pipeline_run.get("run_id") or pipeline_run.get("runId") or "")
        if not run_id:
            continue
        try:
            response = management_client.activity_runs.query_by_pipeline_run(
                resource_group_name,
                factory_name,
                run_id,
                RunFilterParameters(last_updated_after=start_time, last_updated_before=end_time),
            )
            remaining = max_activity_runs - len(activity_runs)
            activity_runs.extend(to_plain(item) for item in list(response.value or [])[:remaining])
        except Exception as exc:
            errors.append(_collection_error(f"azure_sdk.activity_runs.{run_id}", exc))

    try:
        response = management_client.trigger_runs.query_by_factory(
            resource_group_name, factory_name, filter_parameters
        )
        trigger_runs = [to_plain(item) for item in list(response.value or [])[:max_pipeline_runs]]
    except Exception as exc:
        errors.append(_collection_error("azure_sdk.trigger_runs", exc))

    return {
        "history_days": history_days,
        "window_start": start_time.isoformat(),
        "window_end": end_time.isoformat(),
        "pipeline_run_count": len(pipeline_runs),
        "activity_run_count": len(activity_runs),
        "trigger_run_count": len(trigger_runs),
        "pipeline_runs": pipeline_runs,
        "activity_runs": activity_runs,
        "trigger_runs": trigger_runs,
    }


def _prepare_diagnostic_preview(prepare_workflow: Callable[..., Any], translated: Any) -> dict[str, Any]:
    try:
        with warnings.catch_warnings(record=True) as caught_warnings:
            warnings.simplefilter("always", UserWarning)
            prepared = prepare_workflow(translated)
    except Exception as exc:
        return {
            "status": "failed",
            "error_type": type(exc).__name__,
            "message": str(exc),
        }
    notebooks = []
    for notebook in prepared.all_notebooks:
        content = str(notebook.content)
        notebooks.append(
            {
                "file_path": notebook.file_path,
                "language": notebook.language,
                "content": sanitize(content),
                "validation": _validate_generated_notebook(content, str(notebook.language)),
            }
        )
    return {
        "status": "completed",
        "tasks": sanitize(prepared.tasks),
        "generated_notebooks": notebooks,
        "pipeline_instructions": sanitize(prepared.all_pipelines),
        "secret_instructions": [
            {
                "scope": secret.scope,
                "key": secret.key,
                "service_name": secret.service_name,
                "service_type": secret.service_type,
                "provided_value": {"redacted": True, "present": secret.provided_value is not None},
            }
            for secret in prepared.all_secrets
        ],
        "inner_workflow_count": len(prepared.inner_workflows),
        "warnings": [
            {
                "category": warning.category.__name__,
                "message": str(warning.message),
            }
            for warning in caught_warnings
        ],
    }


def _validate_generated_notebook(content: str, language: str) -> dict[str, Any]:
    """Record static code quality signals without executing generated notebooks."""

    lines = content.splitlines()
    result: dict[str, Any] = {
        "line_count": len(lines),
        "character_count": len(content),
        "dbutils_reference_count": content.count("dbutils."),
        "spark_reference_count": content.count("spark."),
        "secret_reference_count": content.count("dbutils.secrets.get"),
        "syntax_check": "not_applicable",
    }
    if language.casefold() not in {"python", "py"}:
        return result
    try:
        compile(content, "<wkmigrate-generated-notebook>", "exec")
    except SyntaxError as exc:
        result.update(
            {
                "syntax_check": "failed",
                "syntax_error": {
                    "message": exc.msg,
                    "line": exc.lineno,
                    "offset": exc.offset,
                    "text": (exc.text or "").strip(),
                },
            }
        )
    else:
        result["syntax_check"] = "passed"
    return result


def _empty_definitions() -> dict[str, list[dict[str, Any]]]:
    kinds = {
        *RESOURCE_KIND_BY_SUFFIX.values(),
        "private_endpoint_connections",
        "change_data_capture",
    }
    return {kind: [] for kind in sorted(kinds)}


def _definition_name(definition: Mapping[str, Any]) -> str:
    name = definition.get("name") or definition.get("id") or "Unknown"
    return str(name).rsplit("/", 1)[-1]


def _properties(definition: Mapping[str, Any]) -> dict[str, Any]:
    properties = definition.get("properties")
    return properties if isinstance(properties, dict) else dict(definition)


def _definition_type(definition: Mapping[str, Any]) -> str:
    properties = _properties(definition)
    return str(properties.get("type") or definition.get("type") or "Unknown")


def _reference_name(reference: Any) -> str | None:
    if not isinstance(reference, dict):
        return None
    value = reference.get("referenceName") or reference.get("reference_name")
    return str(value) if value else None


def _reference_names(references: Any) -> list[str]:
    if not isinstance(references, list):
        return []
    return [name for name in (_reference_name(item) for item in references) if name]


def _find_expressions(value: Any) -> list[str]:
    expressions: list[str] = []
    if isinstance(value, str) and value.lstrip().startswith("@"):
        expressions.append(value)
    elif isinstance(value, list):
        for item in value:
            expressions.extend(_find_expressions(item))
    elif isinstance(value, dict):
        if str(value.get("type") or "").casefold() == "expression" and isinstance(value.get("value"), str):
            expressions.append(value["value"])
        for item in value.values():
            expressions.extend(_find_expressions(item))
    return sorted(set(expressions))


def _authentication_types(value: Any) -> list[str]:
    types: list[str] = []
    if isinstance(value, list):
        for item in value:
            types.extend(_authentication_types(item))
    elif isinstance(value, dict):
        for key, item in value.items():
            if key.casefold() in {"authentication", "auth", "credential"} and isinstance(item, dict):
                auth_type = item.get("type")
                if auth_type:
                    types.append(str(auth_type))
            types.extend(_authentication_types(item))
    return sorted(set(types))


def _contains_sensitive_key(value: Any) -> bool:
    if isinstance(value, list):
        return any(_contains_sensitive_key(item) for item in value)
    if not isinstance(value, dict):
        return False
    for key, item in value.items():
        normalized = re.sub(r"[^a-z0-9]+", "_", str(key).casefold()).strip("_")
        if normalized in SENSITIVE_KEYS or normalized.endswith(("_password", "_secret", "_token")):
            return True
        if _contains_sensitive_key(item):
            return True
    return False


def _trigger_for_pipeline(triggers: list[dict[str, Any]], pipeline_name: str) -> dict[str, Any] | None:
    for trigger in triggers:
        properties = _properties(trigger)
        for reference in properties.get("pipelines") or []:
            if not isinstance(reference, dict):
                continue
            pipeline_reference = reference.get("pipelineReference") or reference.get("pipeline_reference")
            if _reference_name(pipeline_reference) == pipeline_name:
                return trigger
    return None


def _normalize_trigger_for_translation(trigger: dict[str, Any]) -> dict[str, Any]:
    properties = trigger.get("properties")
    if not isinstance(properties, dict):
        return trigger
    type_properties = properties.get("type_properties")
    if isinstance(type_properties, dict) and "recurrence" in type_properties and "recurrence" not in properties:
        properties = {**properties, "recurrence": type_properties["recurrence"]}
        return {**trigger, "properties": properties}
    return trigger


def _flatten_resource_type_properties(definition: dict[str, Any]) -> dict[str, Any]:
    properties = definition.get("properties")
    if not isinstance(properties, dict):
        return definition
    type_properties = properties.get("type_properties")
    if not isinstance(type_properties, dict):
        return definition
    flattened = {key: value for key, value in properties.items() if key != "type_properties"}
    for key, value in type_properties.items():
        flattened.setdefault(key, value)
    return {**definition, "properties": flattened}


def _normalize_nested_activity(activity: Any) -> Any:
    if not isinstance(activity, dict):
        return activity
    normalized = dict(activity)
    type_properties = normalized.pop("type_properties", None)
    if isinstance(type_properties, dict):
        for key, value in type_properties.items():
            normalized.setdefault(key, value)
    for key in ("activities", "if_true_activities", "if_false_activities"):
        nested = normalized.get(key)
        if isinstance(nested, list):
            normalized[key] = [_normalize_nested_activity(item) for item in nested]
    return normalized


def _observed_activity_types(definitions: dict[str, list[dict[str, Any]]]) -> list[str]:
    observed = []
    for pipeline in definitions.get("pipelines", []):
        for _depth, activity in iter_activities(_properties(pipeline).get("activities") or []):
            observed.append(str(activity.get("type") or "Unknown"))
    return observed


def _classify_types(observed: set[str], supported: set[str]) -> dict[str, list[str]]:
    return {
        "supported": sorted(observed & supported),
        "unsupported": sorted(observed - supported),
        "not_observed": sorted(supported - observed),
    }


def _count_key(value: Any, key: str) -> int:
    if isinstance(value, list):
        return sum(_count_key(item, key) for item in value)
    if isinstance(value, dict):
        return int(key in value) + sum(_count_key(item, key) for item in value.values())
    return 0


def _find_string_paths(value: Any, needle: str, path: str = "$") -> list[str]:
    matches: list[str] = []
    if isinstance(value, str):
        if needle in value:
            matches.append(path)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            matches.extend(_find_string_paths(item, needle, f"{path}[{index}]"))
    elif isinstance(value, dict):
        for key, item in value.items():
            matches.extend(_find_string_paths(item, needle, f"{path}.{key}"))
    return matches


def _collection_error(phase: str, exc: Exception) -> dict[str, Any]:
    return {"phase": phase, "error_type": type(exc).__name__, "message": str(exc)}


def _package_version(package: str) -> str:
    try:
        return version(package)
    except PackageNotFoundError:
        return "unknown"
