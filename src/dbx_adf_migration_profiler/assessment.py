"""Deterministic engineering reports built from comprehensive ADF findings."""

from __future__ import annotations

import json
from collections import Counter
from html import escape
from pathlib import Path
from typing import Any, Iterable

from dbx_adf_migration_profiler.collector import collect_findings
from dbx_adf_migration_profiler.planner import PlanResult


def run_profile(**settings: Any) -> tuple[dict[str, Any], str]:
    """Compatibility adapter returning the wkmigrate profile from full collection."""

    findings = collect_findings(**settings)
    return findings["wkmigrate"]["profile"], findings["tools"]["wkmigrate"]["version"]


def build_assessment(
    findings: dict[str, Any],
    plan_result: PlanResult | None = None,
) -> dict[str, Any]:
    """Build a detailed, deterministic report from the persisted findings package."""

    profile = findings.get("wkmigrate", {}).get("profile", {})
    profile_details = {
        str(item.get("pipeline_name") or "Unknown"): item
        for item in profile.get("pipeline_details") or []
    }
    diagnostics = {
        str(item.get("pipeline_name") or "Unknown"): item
        for item in findings.get("wkmigrate", {}).get("pipelines", [])
    }
    observed_capabilities = (
        findings.get("wkmigrate", {}).get("capabilities", {}).get("observed", {})
    )
    unsupported_activity_types = set(
        observed_capabilities.get("activities", {}).get("unsupported", [])
    )
    pipeline_rows = []
    for pipeline in findings.get("static_analysis", {}).get("pipelines", []):
        pipeline_name = str(pipeline.get("name") or "Unknown")
        activity_types = Counter(
            str(item.get("type") or "Unknown") for item in pipeline.get("activities", [])
        )
        unsupported_types = sorted(set(activity_types) & unsupported_activity_types)
        diagnostic = diagnostics.get(pipeline_name, {})
        preparation = diagnostic.get("preparation") or {}
        generated_notebooks = preparation.get("generated_notebooks") or []
        validation_results = [item.get("validation") or {} for item in generated_notebooks]
        syntax_failures = [
            item for item in validation_results if item.get("syntax_check") == "failed"
        ]
        not_translatable = diagnostic.get("not_translatable") or []
        unsupported_placeholders = diagnostic.get("unsupported_placeholders") or []
        preparation_status = str(preparation.get("status") or "not_run")
        if unsupported_types:
            status = "manual_redesign"
        elif (
            diagnostic.get("translation_status") != "completed"
            or preparation_status != "completed"
            or unsupported_placeholders
            or syntax_failures
        ):
            status = "requires_validation"
        else:
            status = "supported_with_constraints"

        activity_count = int(pipeline.get("activity_count") or 0)
        depth = int(pipeline.get("maximum_nesting_depth") or 0)
        expressions = pipeline.get("expressions") or []
        dependency_count = sum(
            len(item.get("depends_on") or []) for item in pipeline.get("activities", [])
        )
        complexity_score = activity_count + (depth * 3) + len(expressions) + dependency_count
        complexity = "high" if complexity_score >= 15 else "medium" if complexity_score >= 6 else "low"
        pipeline_rows.append(
            {
                "pipeline_name": pipeline_name,
                "status": status,
                "complexity": complexity,
                "complexity_score": complexity_score,
                "activity_count": activity_count,
                "activity_types": dict(sorted(activity_types.items())),
                "maximum_nesting_depth": depth,
                "expression_count": len(expressions),
                "expressions": expressions,
                "parameter_count": len(pipeline.get("parameters") or {}),
                "variable_count": len(pipeline.get("variables") or {}),
                "dependency_count": dependency_count,
                "unsupported_types": unsupported_types,
                "not_translatable": not_translatable,
                "unsupported_placeholders": unsupported_placeholders,
                "translation_status": str(diagnostic.get("translation_status") or "not_run"),
                "preparation_status": preparation_status,
                "generated_notebook_count": len(generated_notebooks),
                "generated_notebooks": generated_notebooks,
                "generated_task_count": len(preparation.get("tasks") or []),
                "secret_instruction_count": len(preparation.get("secret_instructions") or []),
                "warnings": preparation.get("warnings") or [],
                "generated_code_syntax_failures": syntax_failures,
                "wkmigrate_profile": profile_details.get(pipeline_name, {}),
            }
        )

    pilot_candidates = [
        row["pipeline_name"]
        for row in sorted(pipeline_rows, key=lambda item: (item["complexity_score"], item["pipeline_name"]))
        if row["status"] == "supported_with_constraints"
    ]
    azure_sdk = findings.get("azure_sdk", {})
    runtime_history = azure_sdk.get("runtime_history", {})
    assessment = {
        "factory_name": findings.get("summary", {}).get("factory_name", "Unknown"),
        "generated_at": findings.get("generated_at"),
        "source": findings.get("source", {}),
        "wkmigrate_version": findings.get("tools", {}).get("wkmigrate", {}).get("version", "unknown"),
        "inventory": findings.get("inventory", {}),
        "summary": findings.get("summary", {}),
        "pipelines": pipeline_rows,
        "evidence": {
            "type_counts": findings.get("static_analysis", {}).get("type_counts", {}),
            "dependencies": findings.get("static_analysis", {}).get("dependencies", {}),
            "migration_signals": findings.get("static_analysis", {}).get("migration_signals", {}),
            "capabilities": observed_capabilities,
            "azure_sdk_available": bool(azure_sdk.get("available")),
            "integration_runtime_status": azure_sdk.get("integration_runtime_status", []),
            "runtime_history": {
                "history_days": runtime_history.get("history_days", 0),
                "window_start": runtime_history.get("window_start"),
                "window_end": runtime_history.get("window_end"),
                "pipeline_run_count": runtime_history.get("pipeline_run_count", 0),
                "activity_run_count": runtime_history.get("activity_run_count", 0),
                "trigger_run_count": runtime_history.get("trigger_run_count", 0),
            },
            "safety": findings.get("safety", {}),
        },
        "strategy": {
            "pilot_candidates": pilot_candidates,
            "manual_redesign": [
                row["pipeline_name"] for row in pipeline_rows if row["status"] == "manual_redesign"
            ],
            "requires_validation": [
                row["pipeline_name"] for row in pipeline_rows if row["status"] == "requires_validation"
            ],
            "next_steps": [
                "Read findings.json for the complete sanitized definitions, SDK inventory, runtime history, generated-code previews, and wkmigrate diagnostics.",
                "Review migration-plan.md as a proposed implementation plan and validate every inference with workload owners and parity tests.",
                "Select a low-complexity pilot only after identity, networking, schedule, data-contract, and operational checks.",
                "Keep actual migration, deployment, and cutover in a separately reviewed implementation change.",
            ],
        },
        "artifacts": {
            "findings.json": "complete sanitized machine-readable evidence used by the planner.",
            "migration-plan.md": "LLM-generated code-agent implementation plan grounded in findings.json.",
            "migration-plan-metadata.json": "Selected model, chunk count, and generation timestamp.",
            "assessment.html": "Self-contained engineering report with the implementation plan and diagnostic details.",
            "assessment.md": "Reviewable text version of the engineering report.",
            "assessment.json": "Deterministic report model and evidence index.",
        },
        "collection_errors": findings.get("collection_errors", []),
        "limitations": [
            "Diagnostic translation and preparation run only in memory; no deployable migration artifacts are persisted.",
            "wkmigrate recognition does not prove property-level, runtime, performance, or operational parity.",
            "Generated notebook code is collected and syntax-checked but never executed by the profiler.",
            "Runtime evidence is bounded by the configured history window and collection caps.",
            "Credential values are redacted, so authentication migration requires separate owner validation.",
            "The LLM implementation plan is grounded in collected evidence but remains a proposal requiring human review.",
        ],
    }
    if plan_result:
        assessment["llm_plan"] = {
            "model": plan_result.model,
            "chunk_count": plan_result.chunk_count,
            "generated_at": plan_result.generated_at,
            "generation_passes": plan_result.generation_passes,
        }
    return assessment


def render_markdown(assessment: dict[str, Any], migration_plan: str = "") -> str:
    """Render a detailed Markdown engineering report."""

    status_labels = {
        "supported_with_constraints": "Supported with constraints",
        "manual_redesign": "Manual redesign",
        "requires_validation": "Requires validation",
    }
    source = assessment.get("source", {})
    evidence = assessment.get("evidence", {})
    runtime = evidence.get("runtime_history", {})
    lines = [
        "# ADF Migration Assessment",
        "",
        f"- Factory: `{assessment['factory_name']}`",
        f"- Input mode: `{source.get('mode', 'unknown')}`",
        f"- Generated: `{assessment.get('generated_at') or 'unknown'}`",
        f"- wkmigrate: `{assessment['wkmigrate_version']}`",
        f"- Pipelines: `{len(assessment['pipelines'])}`",
        f"- Collection errors: `{len(assessment.get('collection_errors', []))}`",
    ]
    if assessment.get("llm_plan"):
        lines.append(f"- Plan model: `{assessment['llm_plan']['model']}`")

    lines.extend(["", "## Inventory", "", "| Object | Count |", "|---|---:|"])
    for name, count in sorted(assessment.get("inventory", {}).items()):
        lines.append(f"| {name.replace('_', ' ').title()} | {count} |")

    lines.extend(["", "## Observed Constructs", "", "| Category | Observed types | Unsupported types |", "|---|---|---|"])
    type_counts = evidence.get("type_counts", {})
    capabilities = evidence.get("capabilities", {})
    for category in ("activities", "datasets", "linked_services", "integration_runtimes", "triggers"):
        observed = ", ".join(sorted(type_counts.get(category, {}))) or "None observed"
        unsupported = ", ".join(capabilities.get(category, {}).get("unsupported", [])) or "None observed"
        lines.append(f"| {category.replace('_', ' ').title()} | {observed} | {unsupported} |")

    lines.extend(
        [
            "",
            "## Pipeline Findings",
            "",
            "| Pipeline | Assessment | Complexity | Activities | Depth | Expressions | Generated notebooks | Code syntax |",
            "|---|---|---:|---:|---:|---:|---:|---|",
        ]
    )
    for row in assessment["pipelines"]:
        syntax = "failed" if row["generated_code_syntax_failures"] else "passed or not applicable"
        lines.append(
            f"| {row['pipeline_name']} | {status_labels.get(row['status'], row['status'])} | "
            f"{row['complexity']} | {row['activity_count']} | {row['maximum_nesting_depth']} | "
            f"{row['expression_count']} | {row['generated_notebook_count']} | {syntax} |"
        )
    for row in assessment["pipelines"]:
        lines.extend(
            [
                "",
                f"### {row['pipeline_name']}",
                "",
                f"- Activity types: {_format_counts(row['activity_types'])}",
                f"- Translation: `{row['translation_status']}`; preparation: `{row['preparation_status']}`",
                f"- Unsupported placeholders: {_format_items(row['unsupported_placeholders'])}",
                f"- Not-translatable records: `{len(row['not_translatable'])}`",
                f"- Generated tasks: `{row['generated_task_count']}`; generated notebooks: `{row['generated_notebook_count']}`; secret instructions: `{row['secret_instruction_count']}`",
            ]
        )
        if row["warnings"]:
            lines.append("- Preparation warnings:")
            lines.extend(
                f"  - `{warning.get('category', 'Warning')}`: {warning.get('message', '')}"
                for warning in row["warnings"]
            )
        if row["generated_code_syntax_failures"]:
            lines.append("- Generated code syntax failures:")
            lines.extend(
                f"  - Line {failure.get('syntax_error', {}).get('line')}: {failure.get('syntax_error', {}).get('message')}"
                for failure in row["generated_code_syntax_failures"]
            )

    lines.extend(["", "## Migration Signals", ""])
    for name, values in sorted(evidence.get("migration_signals", {}).items()):
        lines.append(f"- {name.replace('_', ' ').title()}: {_format_items(values)}")
    lines.extend(
        [
            "",
            "## Runtime Evidence",
            "",
            f"- Official Azure SDK collection available: `{'yes' if evidence.get('azure_sdk_available') else 'no'}`",
            f"- History window: `{runtime.get('history_days', 0)}` days",
            f"- Pipeline runs collected: `{runtime.get('pipeline_run_count', 0)}`",
            f"- Activity runs collected: `{runtime.get('activity_run_count', 0)}`",
            f"- Trigger runs collected: `{runtime.get('trigger_run_count', 0)}`",
            "",
            "## Output Package",
            "",
        ]
    )
    lines.extend(f"- `{name}`: {description}" for name, description in assessment["artifacts"].items())
    lines.extend(["", "## Recommended Reading Order", ""])
    lines.extend(f"1. {step}" for step in assessment["strategy"]["next_steps"])
    lines.extend(["", "## Interpretation Limits", ""])
    lines.extend(f"- {item}" for item in assessment["limitations"])
    if assessment.get("collection_errors"):
        lines.extend(["", "## Collection Errors", ""])
        for item in assessment["collection_errors"]:
            lines.append(
                f"- `{item.get('phase', 'unknown')}`: {item.get('error_type', 'Error')} — {item.get('message', '')}"
            )
    if migration_plan:
        lines.extend(["", "---", "", migration_plan.strip()])
    return "\n".join(lines).rstrip() + "\n"


def render_html(assessment: dict[str, Any], migration_plan: str = "") -> str:
    """Render a self-contained HTML engineering report."""

    status_counts = Counter(row["status"] for row in assessment["pipelines"])
    evidence = assessment.get("evidence", {})
    runtime = evidence.get("runtime_history", {})
    plan_model = assessment.get("llm_plan", {}).get("model", "not generated")
    pipeline_rows = "".join(
        "<tr>"
        f"<td>{escape(str(row['pipeline_name']))}</td>"
        f"<td><strong>{escape(str(row['status']).replace('_', ' ').title())}</strong></td>"
        f"<td>{escape(str(row['complexity']).title())}</td>"
        f"<td>{int(row['activity_count'])}</td>"
        f"<td>{int(row['maximum_nesting_depth'])}</td>"
        f"<td>{int(row['generated_notebook_count'])}</td>"
        f"<td>{'Failed' if row['generated_code_syntax_failures'] else 'Passed / n.a.'}</td>"
        "</tr>"
        for row in assessment["pipelines"]
    ) or "<tr><td colspan='7'>No pipelines were collected.</td></tr>"
    inventory_rows = "".join(
        f"<tr><td>{escape(name.replace('_', ' ').title())}</td><td>{int(count)}</td></tr>"
        for name, count in sorted(assessment.get("inventory", {}).items())
    )
    construct_rows = "".join(
        "<tr>"
        f"<td>{escape(category.replace('_', ' ').title())}</td>"
        f"<td>{escape(_format_counts(evidence.get('type_counts', {}).get(category, {})))}</td>"
        f"<td>{escape(_format_items(evidence.get('capabilities', {}).get(category, {}).get('unsupported', [])))}</td>"
        "</tr>"
        for category in ("activities", "datasets", "linked_services", "integration_runtimes", "triggers")
    )
    diagnostic_sections = "".join(_render_pipeline_html(row) for row in assessment["pipelines"])
    signal_items = _html_items(
        f"{name.replace('_', ' ').title()}: {_format_items(values)}"
        for name, values in sorted(evidence.get("migration_signals", {}).items())
    )
    artifact_items = _html_items(
        f"{name}: {description}" for name, description in assessment["artifacts"].items()
    )
    limitation_items = _html_items(assessment["limitations"])
    error_items = _html_items(
        f"{item.get('phase', 'unknown')}: {item.get('error_type', 'Error')} — {item.get('message', '')}"
        for item in assessment.get("collection_errors", [])
    )
    plan_text = migration_plan.strip() or "Migration plan was not generated."
    error_section = ""
    if assessment.get("collection_errors"):
        error_section = (
            '<section class="panel" style="margin-top:14px"><h3>Collection errors</h3><ul>'
            + error_items
            + "</ul></section>"
        )
    return f"""
<div class="adf-report">
  <style>
    .adf-report {{ color: var(--foreground, #111827); background: var(--background, #fff); font-family: Arial, sans-serif; line-height: 1.45; max-width: 1180px; }}
    .adf-report * {{ box-sizing: border-box; }}
    .adf-report .header {{ padding: 4px 48px 14px 0; border-bottom: 1px solid var(--border, #d1d5db); }}
    .adf-report h2, .adf-report h3, .adf-report h4 {{ margin: 0; }}
    .adf-report h3 {{ margin-top: 22px; }}
    .adf-report .muted {{ color: var(--muted-foreground, #6b7280); margin: 4px 0 0; }}
    .adf-report .cards {{ display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 10px; margin: 16px 0; }}
    .adf-report .card, .adf-report .panel, .adf-report details {{ border: 1px solid var(--border, #d1d5db); border-radius: 8px; padding: 12px; background: var(--surface, #f9fafb); }}
    .adf-report .value {{ font-size: 24px; font-weight: 700; }}
    .adf-report .label {{ color: var(--muted-foreground, #6b7280); font-size: 13px; }}
    .adf-report .tables {{ display: grid; grid-template-columns: minmax(240px, .7fr) minmax(420px, 1.3fr); gap: 14px; }}
    .adf-report table {{ width: 100%; border-collapse: collapse; margin: 10px 0 18px; }}
    .adf-report th, .adf-report td {{ border-bottom: 1px solid var(--border, #d1d5db); padding: 9px 8px; text-align: left; vertical-align: top; }}
    .adf-report th {{ color: var(--muted-foreground, #6b7280); font-size: 13px; }}
    .adf-report pre {{ white-space: pre-wrap; overflow-wrap: anywhere; max-height: 680px; overflow: auto; font-size: 13px; }}
    .adf-report ul {{ margin: 8px 0 0; padding-left: 20px; }}
    .adf-report details {{ margin: 10px 0; }}
    .adf-report summary {{ cursor: pointer; font-weight: 700; }}
    .adf-report code {{ overflow-wrap: anywhere; }}
    @media (max-width: 800px) {{ .adf-report .cards {{ grid-template-columns: 1fr 1fr; }} .adf-report .tables {{ grid-template-columns: 1fr; }} }}
  </style>
  <div class="header">
    <h2>ADF migration assessment</h2>
    <p class="muted">{escape(str(assessment['factory_name']))} · wkmigrate {escape(str(assessment['wkmigrate_version']))} · model {escape(str(plan_model))}</p>
  </div>
  <div class="cards">
    <div class="card"><div class="value">{len(assessment['pipelines'])}</div><div class="label">Pipelines collected</div></div>
    <div class="card"><div class="value">{status_counts.get('supported_with_constraints', 0)}</div><div class="label">Supported with constraints</div></div>
    <div class="card"><div class="value">{status_counts.get('requires_validation', 0)}</div><div class="label">Requires validation</div></div>
    <div class="card"><div class="value">{status_counts.get('manual_redesign', 0)}</div><div class="label">Manual redesign</div></div>
    <div class="card"><div class="value">{len(assessment.get('collection_errors', []))}</div><div class="label">Collection gaps</div></div>
  </div>
  <div class="tables">
    <section><h3>Inventory</h3><table><thead><tr><th>Object</th><th>Count</th></tr></thead><tbody>{inventory_rows}</tbody></table></section>
    <section><h3>Observed constructs</h3><table><thead><tr><th>Category</th><th>Observed</th><th>Unsupported</th></tr></thead><tbody>{construct_rows}</tbody></table></section>
  </div>
  <h3>Pipeline evidence</h3>
  <table><thead><tr><th>Pipeline</th><th>Assessment</th><th>Complexity</th><th>Activities</th><th>Depth</th><th>Generated notebooks</th><th>Code syntax</th></tr></thead><tbody>{pipeline_rows}</tbody></table>
  {diagnostic_sections}
  <div class="tables">
    <section class="panel"><h3>Migration signals</h3><ul>{signal_items}</ul></section>
    <section class="panel"><h3>Runtime evidence</h3><ul><li>Azure SDK available: {'yes' if evidence.get('azure_sdk_available') else 'no'}</li><li>History window: {int(runtime.get('history_days', 0))} days</li><li>Pipeline runs: {int(runtime.get('pipeline_run_count', 0))}</li><li>Activity runs: {int(runtime.get('activity_run_count', 0))}</li><li>Trigger runs: {int(runtime.get('trigger_run_count', 0))}</li></ul></section>
  </div>
  <div class="tables" style="margin-top:14px">
    <section class="panel"><h3>Output package</h3><ul>{artifact_items}</ul></section>
    <section class="panel"><h3>Interpretation limits</h3><ul>{limitation_items}</ul></section>
  </div>
  {error_section}
  <section class="panel" style="margin-top:14px"><h3>LLM migration implementation plan</h3><pre>{escape(plan_text)}</pre></section>
</div>
""".strip()


def write_assessment(
    assessment: dict[str, Any],
    output_directory: str | Path,
    *,
    migration_plan: str = "",
) -> dict[str, str]:
    """Write self-contained HTML, Markdown, and JSON engineering reports."""

    output_path = Path(output_directory).expanduser()
    output_path.mkdir(parents=True, exist_ok=True)
    json_path = output_path / "assessment.json"
    markdown_path = output_path / "assessment.md"
    html_path = output_path / "assessment.html"
    json_path.write_text(json.dumps(assessment, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    markdown_path.write_text(render_markdown(assessment, migration_plan), encoding="utf-8")
    html_path.write_text(render_html(assessment, migration_plan) + "\n", encoding="utf-8")
    return {
        "assessment_html": str(html_path),
        "assessment_json": str(json_path),
        "assessment_markdown": str(markdown_path),
    }


def _render_pipeline_html(row: dict[str, Any]) -> str:
    warnings = _html_items(
        f"{item.get('category', 'Warning')}: {item.get('message', '')}" for item in row["warnings"]
    )
    notebooks = "".join(
        "<details>"
        f"<summary>{escape(str(item.get('file_path') or 'Generated notebook'))} · {escape(str((item.get('validation') or {}).get('syntax_check', 'not checked')))}</summary>"
        f"<pre>{escape(str(item.get('content') or ''))}</pre>"
        "</details>"
        for item in row["generated_notebooks"]
    ) or "<p class='muted'>No notebook code was generated for this pipeline.</p>"
    warning_section = ""
    if row["warnings"]:
        warning_section = "<h4>Preparation warnings</h4><ul>" + warnings + "</ul>"
    return f"""
<details>
  <summary>{escape(str(row['pipeline_name']))} diagnostics</summary>
  <ul>
    <li>Activity types: {escape(_format_counts(row['activity_types']))}</li>
    <li>Translation: <code>{escape(row['translation_status'])}</code>; preparation: <code>{escape(row['preparation_status'])}</code></li>
    <li>Unsupported placeholders: {escape(_format_items(row['unsupported_placeholders']))}</li>
    <li>Generated tasks: {int(row['generated_task_count'])}; secret instructions: {int(row['secret_instruction_count'])}</li>
    <li>Expressions: {escape(_format_items(row['expressions']))}</li>
  </ul>
  {warning_section}
  <h4 style="margin-top:14px">Generated notebook code</h4>
  {notebooks}
</details>
""".strip()


def _format_counts(values: dict[str, Any]) -> str:
    if not values:
        return "None observed"
    return ", ".join(f"{name} ({count})" for name, count in sorted(values.items()))


def _format_items(values: Iterable[Any]) -> str:
    items = [str(item) for item in values if item not in (None, "")]
    return ", ".join(items) if items else "None observed"


def _html_items(values: Iterable[Any]) -> str:
    items = [str(item) for item in values if item not in (None, "")]
    if not items:
        return "<li>None observed</li>"
    return "".join(f"<li>{escape(item)}</li>" for item in items)
