"""Read-only wkmigrate profiling and migration-readiness summaries."""

from __future__ import annotations

import json
from dataclasses import asdict, is_dataclass
from html import escape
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


def render_html(assessment: dict[str, Any]) -> str:
    """Render a self-contained HTML summary for notebook display and sharing."""

    status_counts: dict[str, int] = {}
    for pipeline in assessment["pipelines"]:
        status = str(pipeline["status"])
        status_counts[status] = status_counts.get(status, 0) + 1

    status_labels = {
        "supported_with_constraints": "Supported with constraints",
        "manual_redesign": "Manual redesign",
        "requires_validation": "Requires validation",
    }
    status_colors = {
        "supported_with_constraints": "var(--viz-yellow, #a16207)",
        "manual_redesign": "var(--viz-red, #b91c1c)",
        "requires_validation": "var(--viz-blue, #1d4ed8)",
    }
    pipeline_rows = "".join(
        "<tr>"
        f"<td>{escape(str(row['pipeline_name']))}</td>"
        f"<td><span class='status' style='color:{status_colors.get(str(row['status']), 'inherit')}'>{escape(status_labels.get(str(row['status']), str(row['status'])))}</span></td>"
        f"<td>{int(row['observed_objects'])}</td>"
        f"<td>{int(row['unsupported_objects'])}</td>"
        "</tr>"
        for row in assessment["pipelines"]
    ) or "<tr><td colspan='4'>No pipelines were found. Validate the input export and profiler configuration.</td></tr>"

    def list_items(values: list[str], empty: str) -> str:
        if not values:
            return f"<li>{escape(empty)}</li>"
        return "".join(f"<li>{escape(str(value))}</li>" for value in values)

    strategy = assessment["strategy"]
    unsupported_types = [
        *(f"Activity: {value}" for value in assessment["unsupported_activity_types"]),
        *(f"Dataset: {value}" for value in assessment["unsupported_dataset_types"]),
    ]
    return f"""
<div class="adf-report">
  <style>
    .adf-report {{ color: var(--foreground, #111827); background: var(--background, #ffffff); font-family: Arial, sans-serif; line-height: 1.45; max-width: 980px; }}
    .adf-report * {{ box-sizing: border-box; }}
    .adf-report .header {{ padding: 4px 48px 14px 0; border-bottom: 1px solid var(--border, #d1d5db); }}
    .adf-report h2, .adf-report h3 {{ margin: 0; }}
    .adf-report .muted {{ color: var(--muted-foreground, #6b7280); margin: 4px 0 0; }}
    .adf-report .cards {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; margin: 16px 0; }}
    .adf-report .card {{ border: 1px solid var(--border, #d1d5db); border-radius: 8px; padding: 12px; background: var(--surface, #f9fafb); }}
    .adf-report .value {{ font-size: 24px; font-weight: 700; }}
    .adf-report .label {{ color: var(--muted-foreground, #6b7280); font-size: 13px; }}
    .adf-report table {{ width: 100%; border-collapse: collapse; margin: 10px 0 18px; }}
    .adf-report th, .adf-report td {{ border-bottom: 1px solid var(--border, #d1d5db); padding: 9px 8px; text-align: left; vertical-align: top; }}
    .adf-report th {{ color: var(--muted-foreground, #6b7280); font-size: 13px; }}
    .adf-report .status {{ font-weight: 700; }}
    .adf-report .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }}
    .adf-report .panel {{ border: 1px solid var(--border, #d1d5db); border-radius: 8px; padding: 12px; }}
    .adf-report ul {{ margin: 8px 0 0; padding-left: 20px; }}
    @media (max-width: 640px) {{ .adf-report .cards, .adf-report .grid {{ grid-template-columns: 1fr; }} }}
  </style>
  <div class="header">
    <h2>ADF migration assessment</h2>
    <p class="muted">{escape(str(assessment['factory_name']))} · wkmigrate {escape(str(assessment['wkmigrate_version']))} · read-only summary</p>
  </div>
  <div class="cards">
    <div class="card"><div class="value">{len(assessment['pipelines'])}</div><div class="label">Pipelines assessed</div></div>
    <div class="card"><div class="value">{status_counts.get('supported_with_constraints', 0)}</div><div class="label">Supported with constraints</div></div>
    <div class="card"><div class="value">{status_counts.get('manual_redesign', 0)}</div><div class="label">Manual redesign</div></div>
  </div>
  <h3>Pipeline findings</h3>
  <table><thead><tr><th>Pipeline</th><th>Assessment</th><th>Observed objects</th><th>Unsupported</th></tr></thead><tbody>{pipeline_rows}</tbody></table>
  <div class="grid">
    <div class="panel"><h3>How to proceed</h3><ul>{list_items(strategy.get('next_steps', []), 'Review the assessment evidence.')}</ul></div>
    <div class="panel"><h3>Unsupported types</h3><ul>{list_items(unsupported_types, 'None observed in this input.')}</ul></div>
    <div class="panel"><h3>Requires validation</h3><ul>{list_items(strategy.get('requires_validation', []), 'No pipelines are currently waiting on validation.')}</ul></div>
    <div class="panel"><h3>Manual redesign</h3><ul>{list_items(strategy.get('manual_redesign', []), 'No pipelines are currently marked for manual redesign.')}</ul></div>
  </div>
  <div class="panel" style="margin-top:14px"><h3>Interpretation limits</h3><ul>{list_items(assessment['limitations'], 'No limitations recorded.')}</ul></div>
</div>
""".strip()


def write_assessment(assessment: dict[str, Any], output_directory: str | Path) -> dict[str, str]:
    """Write sanitized HTML, Markdown, and JSON outputs."""

    output_path = Path(output_directory).expanduser()
    output_path.mkdir(parents=True, exist_ok=True)
    json_path = output_path / "assessment.json"
    markdown_path = output_path / "assessment.md"
    html_path = output_path / "assessment.html"
    json_path.write_text(json.dumps(assessment, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    markdown_path.write_text(render_markdown(assessment), encoding="utf-8")
    html_path.write_text(render_html(assessment) + "\n", encoding="utf-8")
    return {
        "assessment_html": str(html_path),
        "assessment_json": str(json_path),
        "assessment_markdown": str(markdown_path),
    }
