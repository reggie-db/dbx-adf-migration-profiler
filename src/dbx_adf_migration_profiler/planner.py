"""LLM-backed migration implementation planning from sanitized ADF findings."""

from __future__ import annotations

import copy
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterable


DEFAULT_MODEL_CANDIDATES = (
    "databricks-gpt-oss-120b",
    "databricks-qwen35-122b-a10b",
    "databricks-llama-4-maverick",
    "databricks-meta-llama-3-3-70b-instruct",
)
SYSTEM_PROMPT = """You are a principal migration architect preparing an implementation plan for an Azure Data Factory estate migration to Databricks.
Use only the supplied evidence. Distinguish confirmed facts, inferences, unknowns, and required validation. Do not claim that
recognized types guarantee semantic parity. Treat automated translation diagnostics as evidence, not as the prescribed migration
implementation. Do not name the diagnostic library in the plan; implementation may be performed by Genie Code, Claude, Codex,
or another reviewed engineering workflow. A generated-code syntax failure, unsupported placeholder, missing runtime evidence,
or collection gap prevents a confirmed migration-readiness conclusion. Confirmed means directly observed current-state evidence,
not a future-state recommendation. Do not invent runtime versions, cluster sizing, thresholds, identities, permissions, network
topology, costs, or operational targets. Never include a timeline, roadmap, migration waves, calendar-based phases, dates,
durations, staffing, ownership assignments, or effort estimates. Do not use hour, day, week, month, quarter, or year estimates.
ADF evidence does not prove that any Databricks workspace resource exists or is absent. Do not select a storage access pattern,
identity method, secret backend, network path, compute type, cluster policy, orchestration mechanism, deployment tool, or target
repository layout unless the evidence confirms it. Never recommend DBFS mounts, WASBS paths, or a default cluster. Generated
translation code is diagnostic evidence, not code to save exactly or deploy. Keep execution, cutover, source-trigger changes,
resource creation, and resource deletion outside this assessment plan; express them as future approval gates when relevant.
Work packages may create proposed repository files, configuration schemas, tests, mapping specifications, and non-mutating
validators. They must not create or provision workspace, job, compute, secret, network, schedule, or source-system resources.
Produce direct, technical Markdown that a code agent can follow. Never reproduce credentials, connection strings, tokens, or secrets."""
FINAL_PLAN_REQUEST = """Produce a complete code-agent implementation plan in Markdown. Use these exact top-level headings:

# ADF Migration Implementation Plan
## Scope and Evidence Basis
## Current-State Constraints
## Target Architecture Decisions
## Dependency-Ordered Work Packages
## Object Implementation Matrix
## Validation Commands
## Security, Identity, and Secrets
## Operational Readiness and Rollback Conditions
## Blockers and Open Decisions
## Non-Goals
## Implementation Handoff

The plan must be executable as engineering instructions by Genie Code, Claude, Codex, Cursor, or another reviewed code agent.
Under Dependency-Ordered Work Packages, use ordered work-package identifiers such as WP-01 and include all of these fields for
every package:

- Depends on
- Evidence references
- Target files, modules, notebooks, jobs, or configuration artifacts
- Implementation instructions as checkbox tasks
- Acceptance criteria
- Validation commands or concrete validation procedures
- Blockers and required decisions

Use implementation dependencies rather than dates or calendar sequencing. Include no timeline, roadmap, migration waves, dates,
durations, staffing, owners, effort estimates, or hour/day/week/month/quarter/year language. Do not add arbitrary performance,
volume, cost, or reliability thresholds. The Object Implementation Matrix must cite exact pipeline, dataset, linked-service,
trigger, integration-runtime, and other relevant object names from the evidence and map each object to its target pattern,
implementation work package, evidence status, and blocker. Mark claims and recommendations as confirmed, inferred, or requires
validation. Include generated-code and automated translation diagnostic observations when present without naming the diagnostic
library. Unknown target-workspace choices must become explicit blockers and discovery tasks, not invented architecture. Target
artifact paths may be proposed only when labelled inferred and configurable. Validation commands must be syntactically plausible,
non-mutating checks such as compilation, unit tests, bundle validation, or schema comparison. Do not invent CLI flags or qualify
a command with phrases such as "if available"; use a concrete manual validation procedure when the evidence does not establish a
real non-mutating command. Do not include commands that create, update, run, stop, or delete cloud or Databricks resources. The
output is a plan only; do not generate, deploy, execute, or claim completion of migration artifacts. A translation diagnostic may
establish observed generated content, but it cannot confirm a future Databricks target pattern, resource, or orchestration design."""

REVIEW_REQUEST = """Audit and rewrite the draft implementation plan against the supplied evidence.

Rules:
- Keep every exact required heading and return the complete revised Markdown, not review comments.
- Format the result as dependency-ordered work packages that a code agent can implement without translating prose into tasks.
- Every work package must include dependencies, evidence references, target artifacts, checkbox implementation instructions,
  acceptance criteria, validation commands or procedures, and blockers or required decisions.
- Treat only directly observed current-state facts as confirmed.
- Treat diagnostic support registries as tool evidence, never proof of semantic or runtime parity.
- Describe registry membership as "recognized by the collected translation diagnostics," never as confirmed Databricks support.
- If generated code fails syntax validation, unsupported placeholders remain, diagnostics fail, or runtime evidence is absent,
  the affected pipeline must be marked requires validation and must not be called fully translatable, migration-ready, or
  suitable for a pilot until the named blocker is remediated and retested.
- Remove invented runtime versions, cluster sizes, performance thresholds, RBAC assignments, network topology, operational
  integrations, or source-system behavior unless they appear in the evidence.
- Remove claims that Databricks resources exist or are absent unless target-workspace evidence confirms them.
- Replace invented storage, identity, secret, networking, compute, cluster, orchestration, deployment, or repository choices with
  explicit discovery tasks and blockers. Never recommend DBFS mounts, WASBS paths, or a default cluster.
- Treat generated translation code as diagnostic evidence. Do not instruct an agent to save it exactly, deploy it, or treat it as
  the implementation source of truth.
- Keep validation commands non-mutating. Remove commands that create, update, run, stop, or delete cloud or Databricks resources.
- Remove invented CLI flags and conditional commands described as available only hypothetically. Use concrete manual review when
  no verified non-mutating command is established by the evidence.
- Keep execution, cutover, source-trigger changes, resource creation, and resource deletion outside the plan as approval gates.
- Limit work-package deliverables to proposed repository files, configuration schemas, tests, mapping specifications, and
  non-mutating validators. Move workspace, job, compute, secret, network, schedule, and source-system provisioning to blockers.
- A translation diagnostic cannot make a future target pattern or orchestration design confirmed. Relabel those decisions as
  inferred or requires validation unless separate target-workspace evidence directly confirms them.
- Remove every timeline, roadmap, migration wave, calendar-based phase, date, duration, staffing assignment, owner assignment,
  effort estimate, and hour/day/week/month/quarter/year estimate. Order work only through explicit dependencies.
- Recommendations may be specific, but unsupported choices must be labelled inferred or requires validation.
- Future-state recommendations, rollback claims, and operational practices cannot be labelled confirmed.
- Do not name the diagnostic library. Describe implementation as work for Genie Code, Claude, Codex, or another reviewed
  engineering workflow rather than prescribing the collection library as the migration mechanism.
- Preserve exact object names and collection gaps. Never reproduce secrets.

Evidence used for synthesis:
{evidence}

Draft implementation plan:
{draft}
"""

REQUIRED_PLAN_HEADINGS = (
    "# ADF Migration Implementation Plan",
    "## Scope and Evidence Basis",
    "## Current-State Constraints",
    "## Target Architecture Decisions",
    "## Dependency-Ordered Work Packages",
    "## Object Implementation Matrix",
    "## Validation Commands",
    "## Security, Identity, and Secrets",
    "## Operational Readiness and Rollback Conditions",
    "## Blockers and Open Decisions",
    "## Non-Goals",
    "## Implementation Handoff",
)
FORBIDDEN_PLAN_PATTERNS = (
    ("diagnostic library name", re.compile(r"wkmigrate", re.IGNORECASE)),
    ("timeline language", re.compile(r"\btimelines?\b", re.IGNORECASE)),
    ("roadmap language", re.compile(r"\broadmaps?\b", re.IGNORECASE)),
    ("migration wave language", re.compile(r"\bwaves?\b", re.IGNORECASE)),
    ("effort estimate language", re.compile(r"\befforts?\b", re.IGNORECASE)),
    ("legacy DBFS mount recommendation", re.compile(r"\b(?:dbfs\s+mounts?|mount\s+points?|wasbs)\b", re.IGNORECASE)),
    ("default cluster assumption", re.compile(r"\bdefault\s+cluster\b", re.IGNORECASE)),
    (
        "mutating platform command",
        re.compile(
            r"\bdatabricks\s+(?:jobs|secrets|clusters|workspace|fs)\s+"
            r"(?:create|run-now|run|reset|update|delete|put|import)\b|"
            r"\baz\s+datafactory\b[^\n`]*(?:create|start|stop|delete)\b|"
            r"\bdbutils\.fs\.(?:mount|unmount)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "unapproved cloud resource task",
        re.compile(
            r"(?:^\s*(?:[-*+]|\d+\.)\s*(?:\[\s*\]\s*)?|\|\s*)"
            r"(?:discover\s+or\s+)?(?:create|provision|deploy|import|delete)\s+"
            r"(?:an?\s+|the\s+)?(?:databricks\s+)?"
            r"(?:secret\s+scope|cluster|job|workspace|schedule)\b",
            re.IGNORECASE | re.MULTILINE,
        ),
    ),
    (
        "hypothetical validation command",
        re.compile(r"\bdatabricks\b[^\n`]*--dry-run\b|\bif available\b", re.IGNORECASE),
    ),
    ("diagnostic-derived target identifier", re.compile(r"translation-diagnostic[_-]credentials", re.IGNORECASE)),
    (
        "duration language",
        re.compile(
            r"\b(?:hours?|days?|weeks?|months?|quarters?|years?|daily|weekly|monthly|quarterly|yearly)\b",
            re.IGNORECASE,
        ),
    ),
)


@dataclass(frozen=True, slots=True)
class PlanResult:
    """Generated Markdown plus non-secret model invocation metadata."""

    markdown: str
    model: str
    chunk_count: int
    generated_at: str
    generation_passes: int = 2


def generate_migration_plan(
    findings: dict[str, Any],
    *,
    model: str = "",
    client: Any | None = None,
    max_chunk_characters: int = 120_000,
    max_tokens: int = 12_000,
) -> PlanResult:
    """Process all findings through a Databricks serving endpoint and return Markdown."""

    if max_chunk_characters < 20_000:
        raise ValueError("max_chunk_characters must be at least 20000")
    if max_tokens < 1000:
        raise ValueError("max_tokens must be at least 1000")
    if client is None:
        try:
            from databricks.sdk import WorkspaceClient
        except ImportError as exc:
            raise RuntimeError("databricks-sdk is required for migration-plan generation") from exc
        client = WorkspaceClient()

    resolved_model = resolve_model(model, client)
    plan_evidence = _prepare_plan_evidence(findings)
    chunks = list(iter_evidence_chunks(plan_evidence, max_characters=max_chunk_characters))
    if not chunks:
        chunks = ["{}"]

    if len(chunks) == 1:
        prompt = f"{FINAL_PLAN_REQUEST}\n\nComplete sanitized findings JSONL:\n{chunks[0]}"
        draft = _query_model(client, resolved_model, prompt, max_tokens=max_tokens)
        review_evidence = chunks[0]
    else:
        chunk_summaries = []
        for index, chunk in enumerate(chunks, start=1):
            summary_prompt = f"""Analyze evidence chunk {index} of {len(chunks)} for a later migration implementation plan.
Preserve every concrete object name, dependency, compatibility issue, generated-code observation, runtime statistic,
collection error, and unknown. Return compact Markdown facts grouped by evidence path. Do not make a final recommendation yet.

Evidence JSONL:\n{chunk}"""
            chunk_summaries.append(
                {
                    "chunk": index,
                    "analysis": _query_model(
                        client,
                        resolved_model,
                        summary_prompt,
                        max_tokens=min(max_tokens, 6000),
                    ),
                }
            )
        prompt = (
            f"{FINAL_PLAN_REQUEST}\n\nThe following chunk analyses collectively cover every record in the sanitized "
            f"findings package. Reconcile them without dropping conflicting or uncertain evidence:\n"
            + json.dumps(chunk_summaries, indent=2)
        )
        draft = _query_model(client, resolved_model, prompt, max_tokens=max_tokens)
        review_evidence = json.dumps(chunk_summaries, indent=2)

    markdown = _query_model(
        client,
        resolved_model,
        REVIEW_REQUEST.format(evidence=review_evidence, draft=draft),
        max_tokens=max_tokens,
    )
    generation_passes = 2
    violations = _plan_contract_violations(markdown)
    for correction_attempt in range(1, 4):
        if not violations:
            break
        correction_prompt = f"""Rewrite the implementation plan so it satisfies the required code-agent contract.

Contract violations detected:
{json.dumps(_plan_contract_violation_details(markdown), indent=2)}

Required corrections for these violations:
{_contract_correction_guidance(violations)}

Required headings and format:
{FINAL_PLAN_REQUEST}

Return the complete corrected Markdown only. Do not discuss the corrections. Before returning, search your response for every
prohibited term and rewrite the affected sentence without schedule, duration, staffing, ownership, or effort language.

Plan to correct:
{markdown}
"""
        markdown = _query_model(client, resolved_model, correction_prompt, max_tokens=max_tokens)
        generation_passes = 2 + correction_attempt
        violations = _plan_contract_violations(markdown)
    if violations:
        raise RuntimeError(
            "Generated migration plan failed the code-agent contract: "
            + "; ".join(_plan_contract_violation_details(markdown))
        )

    return PlanResult(
        markdown=_normalize_markdown(markdown),
        model=resolved_model,
        chunk_count=len(chunks),
        generated_at=datetime.now(UTC).isoformat(),
        generation_passes=generation_passes,
    )


def resolve_model(requested_model: str, client: Any) -> str:
    """Use an explicit override or choose the strongest available open-weight endpoint."""

    if requested_model.strip():
        return requested_model.strip()
    try:
        available = {str(endpoint.name) for endpoint in client.serving_endpoints.list()}
    except Exception:
        return DEFAULT_MODEL_CANDIDATES[0]
    for candidate in DEFAULT_MODEL_CANDIDATES:
        if candidate in available:
            return candidate
    raise RuntimeError(
        "No supported open-weight model endpoint was found. Set model_endpoint to an available chat endpoint."
    )


def iter_evidence_chunks(findings: dict[str, Any], *, max_characters: int) -> Iterable[str]:
    """Pack complete JSONL evidence records so every finding reaches the planner."""

    records = list(_flatten_records(findings))
    current: list[str] = []
    current_size = 0
    for path, value in records:
        line = json.dumps({"path": path, "value": value}, sort_keys=True, separators=(",", ":"))
        if current and current_size + len(line) + 1 > max_characters:
            yield "\n".join(current)
            current = []
            current_size = 0
        if len(line) > max_characters:
            for offset in range(0, len(line), max_characters):
                if current:
                    yield "\n".join(current)
                    current = []
                    current_size = 0
                fragment = line[offset : offset + max_characters]
                yield json.dumps(
                    {
                        "path": path,
                        "fragment_offset": offset,
                        "fragment": fragment,
                    },
                    separators=(",", ":"),
                )
            continue
        current.append(line)
        current_size += len(line) + 1
    if current:
        yield "\n".join(current)


def write_migration_plan(
    result: PlanResult,
    output_directory: str | Path,
) -> dict[str, str]:
    """Write migration-plan Markdown and model metadata beside findings.json."""

    output_path = Path(output_directory).expanduser()
    output_path.mkdir(parents=True, exist_ok=True)
    plan_path = output_path / "migration-plan.md"
    metadata_path = output_path / "migration-plan-metadata.json"
    plan_path.write_text(result.markdown.rstrip() + "\n", encoding="utf-8")
    metadata_path.write_text(
        json.dumps(
            {
                "model": result.model,
                "chunk_count": result.chunk_count,
                "generation_passes": result.generation_passes,
                "generated_at": result.generated_at,
                "provider": "Databricks Model Serving",
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    return {"migration_plan": str(plan_path), "migration_plan_metadata": str(metadata_path)}


def _prepare_plan_evidence(findings: dict[str, Any]) -> dict[str, Any]:
    """Make planner evidence tool-agnostic while preserving persisted findings unchanged."""

    evidence = copy.deepcopy(findings)
    diagnostics = evidence.pop("wkmigrate", None)
    if diagnostics is not None:
        evidence["translation_diagnostics"] = diagnostics
    tools = evidence.get("tools")
    if isinstance(tools, dict) and "wkmigrate" in tools:
        tools["translation_engine"] = tools.pop("wkmigrate")
    return _replace_plan_only_terms(_replace_tool_name(evidence))


def _replace_tool_name(value: Any) -> Any:
    if isinstance(value, dict):
        return {_replace_tool_name(str(key)): _replace_tool_name(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_replace_tool_name(item) for item in value]
    if isinstance(value, str):
        return re.sub(r"wkmigrate", "translation-diagnostic", value, flags=re.IGNORECASE)
    return value


def _replace_plan_only_terms(value: Any) -> Any:
    if isinstance(value, dict):
        return {_replace_plan_only_terms(str(key)): _replace_plan_only_terms(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_replace_plan_only_terms(item) for item in value]
    if isinstance(value, str):
        return re.sub(
            r"(?:daily|weekly|monthly|quarterly|yearly|hours?|days?|weeks?|months?|quarters?|years?)",
            "time-unit",
            value,
            flags=re.IGNORECASE,
        )
    return value


def _query_model(client: Any, model: str, prompt: str, *, max_tokens: int) -> str:
    from databricks.sdk.service.serving import ChatMessage, ChatMessageRole

    query_parameters = {
        "name": model,
        "messages": [
            ChatMessage(role=ChatMessageRole.SYSTEM, content=SYSTEM_PROMPT),
            ChatMessage(role=ChatMessageRole.USER, content=prompt),
        ],
        "max_tokens": max_tokens,
        "temperature": 0.1,
        "usage_context": {"project": "dbx-adf-migration-profiler", "operation": "migration-implementation-plan"},
    }
    try:
        response = client.serving_endpoints.query(**query_parameters)
    except TypeError as exc:
        if "unexpected keyword argument 'usage_context'" not in str(exc):
            raise
        query_parameters.pop("usage_context")
        response = client.serving_endpoints.query(**query_parameters)
    choices = response.choices or []
    if not choices or choices[0].message is None or not choices[0].message.content:
        raise RuntimeError(f"Model endpoint {model} returned no migration-plan content")
    return str(choices[0].message.content)


def _flatten_records(value: Any, path: str = "$") -> Iterable[tuple[str, Any]]:
    encoded = json.dumps(value, sort_keys=True, default=str)
    if len(encoded) <= 8_000:
        yield path, value
        return
    if isinstance(value, dict):
        for key, child in value.items():
            yield from _flatten_records(child, f"{path}.{key}")
        return
    if isinstance(value, list):
        for index, child in enumerate(value):
            yield from _flatten_records(child, f"{path}[{index}]")
        return
    yield path, value


def _normalize_markdown(markdown: str) -> str:
    text = markdown.translate(
        str.maketrans(
            {
                "\u00a0": " ",
                "\u202f": " ",
                "\u2010": "-",
                "\u2011": "-",
                "\u2012": "-",
                "\u2013": "-",
                "\u2014": "-",
                "\u2015": "-",
                "\u2212": "-",
            }
        )
    ).strip()
    if text.startswith("```markdown") and text.endswith("```"):
        text = text[len("```markdown") : -3].strip()
    elif text.startswith("```") and text.endswith("```"):
        text = text[3:-3].strip()
    if not text.startswith("#"):
        text = "# ADF Migration Implementation Plan\n\n" + text
    return text


def _plan_contract_violations(markdown: str) -> list[str]:
    normalized = _normalize_markdown(markdown)
    violations = [f"missing heading: {heading}" for heading in REQUIRED_PLAN_HEADINGS if heading not in normalized]
    for label, pattern in FORBIDDEN_PLAN_PATTERNS:
        if pattern.search(normalized):
            violations.append(label)
    if "- [ ]" not in normalized:
        violations.append("missing checkbox implementation tasks")
    if not re.search(r"\bWP-\d{2}\b", normalized):
        violations.append("missing ordered work-package identifiers")
    return violations


def _plan_contract_violation_details(markdown: str) -> list[str]:
    normalized = _normalize_markdown(markdown)
    details = [f"missing heading: {heading}" for heading in REQUIRED_PLAN_HEADINGS if heading not in normalized]
    for label, pattern in FORBIDDEN_PLAN_PATTERNS:
        match = pattern.search(normalized)
        if match:
            start = max(0, match.start() - 60)
            end = min(len(normalized), match.end() + 60)
            excerpt = " ".join(normalized[start:end].split())
            details.append(f"{label}: {excerpt}")
    if "- [ ]" not in normalized:
        details.append("missing checkbox implementation tasks")
    if not re.search(r"\bWP-\d{2}\b", normalized):
        details.append("missing ordered work-package identifiers")
    return details


def _contract_correction_guidance(violations: list[str]) -> str:
    guidance: list[str] = []
    if "legacy DBFS mount recommendation" in violations:
        guidance.append(
            "Replace the entire storage-access recommendation with an open discovery task and blocker labelled requires "
            "validation. Use the neutral phrase 'storage access pattern to be selected from target-workspace evidence'. "
            "Do not name any storage protocol, mount mechanism, credential form, endpoint, or path."
        )
    if "default cluster assumption" in violations:
        guidance.append(
            "Replace the compute recommendation with a target-workspace compute-policy discovery task labelled requires "
            "validation. Do not name a cluster type, size, policy, or default."
        )
    if "mutating platform command" in violations:
        guidance.append(
            "Remove every platform mutation command. Replace it with a non-mutating repository check such as unit tests, "
            "static compilation, bundle validation, schema validation, or configuration rendering."
        )
    if "unapproved cloud resource task" in violations:
        guidance.append(
            "Replace cloud resource provisioning work with a repository artifact that defines configurable desired state, plus "
            "tests and a future approval gate. Do not instruct the agent to mutate a workspace or source system."
        )
    if "hypothetical validation command" in violations:
        guidance.append(
            "Remove invented or conditional CLI commands and flags. Replace them with an existing non-mutating validation command "
            "supported by the evidence, or a concrete manual review procedure that does not mutate any platform resource."
        )
    if "diagnostic-derived target identifier" in violations:
        guidance.append(
            "Remove diagnostic-derived target resource names. Define a configurable credential reference schema and leave the "
            "actual secret backend and identifier as target-workspace decisions."
        )
    if "duration language" in violations:
        guidance.append(
            "Remove temporal measurement words, including copied trigger recurrence units and history-window units. Preserve "
            "only the fact that recurrence or bounded history evidence exists."
        )
    if "diagnostic library name" in violations:
        guidance.append("Replace the library name and any derived identifiers with 'translation diagnostics'.")
    missing_headings = [violation for violation in violations if violation.startswith("missing heading:")]
    if missing_headings:
        guidance.append("Insert these exact headings with substantive content: " + ", ".join(missing_headings))
    if "missing checkbox implementation tasks" in violations:
        guidance.append("Add unchecked Markdown tasks using the exact '- [ ]' prefix inside every work package.")
    if "missing ordered work-package identifiers" in violations:
        guidance.append("Add dependency-ordered identifiers in the exact WP-01, WP-02 format.")
    return "\n".join(f"- {item}" for item in guidance) or "- Rewrite the plan to satisfy every listed contract rule."
