"""Read-only wkmigrate profiling and migration-readiness summaries."""

from __future__ import annotations

import json
from dataclasses import asdict, is_dataclass
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any


def run_profile(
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
) -> tuple[Any, str]:
    """Run exactly one public wkmigrate profiler input mode."""

    try:
        from wkmigrate.clients.factory_client import FactoryClient
        from wkmigrate.profiler import profile_factory
    except ImportError as exc:
        raise RuntimeError(
            "wkmigrate is required in the notebook environment; install or attach the tested upstream package"
        ) from exc

    if mode == "arm_template":
        if not arm_template_path:
            raise ValueError("arm_template_path is required for arm_template mode")
        template = json.loads(Path(arm_template_path).read_text(encoding="utf-8"))
        profile = profile_factory(template=template, factory_name=factory_name or None)
    elif mode == "git_export":
        if not git_export_path:
            raise ValueError("git_export_path is required for git_export mode")
        profile = profile_factory(template_path=git_export_path, factory_name=factory_name or None)
    elif mode == "factory":
        required = {
            "tenant_id": tenant_id,
            "client_id": client_id,
            "client_secret": client_secret,
            "subscription_id": subscription_id,
            "resource_group_name": resource_group_name,
            "factory_name": factory_name,
        }
        missing = sorted(name for name, value in required.items() if not value)
        if missing:
            raise ValueError(f"factory mode is missing required settings: {', '.join(missing)}")
        client = FactoryClient(**required)
        profile = profile_factory(client=client)
    else:
        raise ValueError("mode must be one of: factory, arm_template, git_export")

    try:
        installed_version = version("wkmigrate")
    except PackageNotFoundError:
        installed_version = "unknown"
    return profile, installed_version


def build_assessment(profile: Any, installed_version: str) -> dict[str, Any]:
    """Normalize a FactoryProfile into a sanitized strategy summary."""

    raw = asdict(profile) if is_dataclass(profile) else dict(profile)
    pipeline_rows = []
    for detail in raw.get("pipeline_details") or []:
        unsupported = sum(
            int((detail.get(kind) or {}).get("unsupported", 0))
            for kind in ("activities", "datasets", "linked_services")
        )
        total = sum(
            int((detail.get(kind) or {}).get("total", 0))
            for kind in ("activities", "datasets", "linked_services")
        )
        if unsupported:
            status = "manual_redesign"
        elif total:
            status = "supported_with_constraints"
        else:
            status = "requires_validation"
        pipeline_rows.append(
            {
                "pipeline_name": detail.get("pipeline_name", "Unknown"),
                "status": status,
                "observed_objects": total,
                "unsupported_objects": unsupported,
                "evidence": detail,
            }
        )

    unsupported_activity_types = sorted(raw.get("unsupported_activity_types") or [])
    unsupported_dataset_types = sorted(raw.get("unsupported_dataset_types") or [])
    direct_candidates = [row["pipeline_name"] for row in pipeline_rows if row["status"] == "supported_with_constraints"]
    manual_candidates = [row["pipeline_name"] for row in pipeline_rows if row["status"] == "manual_redesign"]
    validation_candidates = [
        row["pipeline_name"]
        for row in pipeline_rows
        if row["status"] in {"supported_with_constraints", "requires_validation"}
    ]

    return {
        "factory_name": raw.get("factory_name", "Unknown"),
        "wkmigrate_version": installed_version,
        "inventory": {
            key: raw.get(key)
            for key in (
                "pipelines",
                "activities",
                "linked_services",
                "datasets",
                "triggers",
                "integration_runtimes",
            )
        },
        "unsupported_activity_types": unsupported_activity_types,
        "unsupported_dataset_types": unsupported_dataset_types,
        "pipelines": pipeline_rows,
        "strategy": {
            "pilot_candidates": direct_candidates,
            "manual_redesign": manual_candidates,
            "requires_validation": validation_candidates,
            "next_steps": [
                "Validate property-level constraints before selecting a pilot.",
                "Start with a low-complexity pipeline that has no unsupported objects.",
                "Design replacements for unsupported activities and datasets before translation.",
                "Run source and Databricks outputs in parallel before any cutover decision.",
            ],
        },
        "limitations": [
            "A recognized top-level type does not prove property-level or runtime parity.",
            "ForEach supports only documented simple array expressions.",
            "Web activities require manual validation because wkmigrate documents basic authentication only.",
            "This assessment does not translate, deploy, or mutate workloads.",
        ],
    }


def render_markdown(assessment: dict[str, Any]) -> str:
    """Render a compact, evidence-backed migration strategy report."""

    lines = [
        f"# ADF migration assessment: {assessment['factory_name']}",
        "",
        f"wkmigrate version: `{assessment['wkmigrate_version']}`",
        "",
        "## Pipeline findings",
        "",
        "| Pipeline | Status | Observed objects | Unsupported objects |",
        "| --- | --- | ---: | ---: |",
    ]
    for row in assessment["pipelines"]:
        lines.append(
            f"| {row['pipeline_name']} | {row['status']} | {row['observed_objects']} | {row['unsupported_objects']} |"
        )
    if not assessment["pipelines"]:
        lines.append("| No pipelines found | requires_validation | 0 | 0 |")

    lines.extend(["", "## Unsupported types", ""])
    lines.append(
        "- Activities: " + (", ".join(assessment["unsupported_activity_types"]) or "none observed")
    )
    lines.append("- Datasets: " + (", ".join(assessment["unsupported_dataset_types"]) or "none observed"))
    lines.extend(["", "## Recommended strategy", ""])
    lines.extend(f"- {step}" for step in assessment["strategy"]["next_steps"])
    lines.extend(["", "## Limitations", ""])
    lines.extend(f"- {item}" for item in assessment["limitations"])
    return "\n".join(lines) + "\n"


def write_assessment(assessment: dict[str, Any], output_directory: str | Path) -> dict[str, str]:
    """Write sanitized Markdown and JSON outputs."""

    output_path = Path(output_directory).expanduser()
    output_path.mkdir(parents=True, exist_ok=True)
    json_path = output_path / "assessment.json"
    markdown_path = output_path / "assessment.md"
    json_path.write_text(json.dumps(assessment, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    markdown_path.write_text(render_markdown(assessment), encoding="utf-8")
    return {"assessment_json": str(json_path), "assessment_markdown": str(markdown_path)}
