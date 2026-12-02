# Design

## Context

See `proposal.md` for motivation and `specs/adf-migration-assessment/spec.md` for the behavior contract. wkmigrate owns ADF profiling and translation semantics, while the official Azure SDK owns live factory and run-history access. The profiler must collect the useful evidence from both without persisting deployable migration artifacts or mutating either platform.

## Goals / Non-Goals

**Goals:**

- Collect broad, structured, sanitized evidence from live and offline ADF sources.
- Preserve complete findings in JSON before any lossy summary or model call.
- Inspect wkmigrate translation and preparation results in memory, including generated code and unsupported placeholders.
- Generate a model-backed, dependency-ordered code-agent implementation plan that distinguishes facts, inferences, unknowns, and validation work.
- Make the final HTML and Markdown useful without requiring readers to manually inspect raw JSON first.
- Keep optional fixture lifecycle operations explicit and independently safe.

**Non-Goals:**

- Persisting generated notebooks, jobs, bundles, or secrets as migration artifacts.
- Executing generated code or deploying translated workloads.
- Modifying the source factory or target Databricks workspace during assessment.
- Claiming semantic, performance, operational, or cutover parity.
- Automating a production migration.

## Decisions

### Persist one canonical findings package

`findings.json` is written before the model runs and contains definitions, static analysis, Azure SDK evidence, wkmigrate evidence, warnings, errors, and safety metadata. HTML, Markdown, assessment JSON, and the LLM plan are derived views.

Alternative considered: use the rendered assessment as the planner input. Rejected because summaries lose names, dependency details, generated code, and collection gaps.

### Combine wkmigrate profiling with diagnostic translation

The collector uses wkmigrate profiling and capability registries, then translates and prepares each pipeline only in memory. It records intermediate representations, tasks, notebook code, secret instructions with values redacted, warnings, and unsupported placeholders. No wkmigrate dump, deploy, or workspace mutation API is called.

Alternative considered: prohibit translation entirely. Rejected because support registries alone do not reveal generated task shapes, placeholder behavior, warnings, or code quality.

### Validate generated code without executing it

Generated Python is compiled for syntax only. The report records line counts, Spark and dbutils references, secret references, and syntax failures. Code is never imported or executed.

Alternative considered: run generated notebooks in a sandbox. Rejected because it would require data, secrets, target resources, and execution semantics outside assessment scope.

### Use official SDK evidence for live factories

Live mode uses `azure-mgmt-datafactory` to collect resource definitions, integration-runtime status, and bounded pipeline, activity, and trigger run history. Each failed collection phase becomes a structured error so partial evidence remains usable.

Alternative considered: rely only on wkmigrate's factory client. Rejected because the official SDK exposes broader resource types and runtime evidence needed for planning.

### Chunk every evidence record for the LLM

The planner flattens findings into JSONL records. Large records are split into fragments, each chunk is summarized, and the complete set of chunk analyses is synthesized into the final plan. This prevents silent top-level evidence loss.

Before model invocation, diagnostic-library names and paths are normalized to tool-agnostic translation-diagnostic labels. Persisted findings retain exact provenance, but the plan describes implementation work for Genie Code, Claude, Codex, or another reviewed engineering workflow rather than prescribing the collector as the migration mechanism.

The plan uses fixed headings, ordered work-package identifiers, target artifacts, checkbox implementation tasks, acceptance criteria, validation commands, blockers, non-goals, and an implementation handoff. It orders work through dependencies and rejects timelines, migration waves, dates, durations, staffing, ownership assignments, and effort estimates. A contract check requests a model rewrite when the generated Markdown violates those constraints and fails plan generation if the corrected result remains invalid.

Target-workspace details that are absent from findings remain blockers or discovery tasks. The planner does not invent storage access, identity, secret, network, compute, cluster, orchestration, deployment, or repository choices and rejects legacy DBFS mount, WASBS, and default-cluster recommendations. Work packages produce proposed repository files, configuration schemas, tests, mapping specifications, and non-mutating validators. Validation commands remain non-mutating; workspace provisioning, execution, cutover, source-trigger changes, and resource mutations are future approval gates.

### Resolve the model at runtime

An explicit `model_endpoint` always wins. Otherwise the planner inspects available serving endpoints and chooses the first available preferred open-weight model. The preference list is documented and can be updated as workspace offerings change.

Alternative considered: hardcode one endpoint. Rejected because endpoint availability differs by workspace and evolves over time.

### Separate optional fixture lifecycle from assessment

The normal notebook has no setup or teardown calls. Fixture notebooks and the lifecycle job require exact confirmation, deterministic names, ownership tags, expiration tags, and guarded teardown. Existing-group mode deletes only matching fixture factories.

### Keep Git Folder configuration update-safe

The notebooks discover `src/` from either the process working directory or their Databricks Workspace path, which supports full local checkouts, Databricks Git Folders, and bundle deployments. Reusable settings resolve from package defaults, then an external JSON document, then non-empty widget or job overrides. The recommended config location is outside the Git Folder so pulls and resets cannot replace it. An ignored checkout-local config remains available for local development. Fixture confirmation values are not part of the config schema and must be supplied explicitly per run.

## Risks / Trade-offs

- **Generated code may be syntactically valid but semantically wrong** → report it as diagnostic evidence and require parity testing.
- **Generated code can be syntactically invalid due to upstream naming behavior** → surface exact validation errors and classify the pipeline as requiring validation.
- **Large factories can create large model inputs and multiple model calls** → bound runtime history, expose chunk size and token settings, and record model metadata.
- **Model plans can overstate confidence** → require evidence labels, preserve raw findings, and state that the plan needs human review.
- **Azure permissions can produce partial evidence** → record phase-specific errors and continue where safe.
- **Redaction can hide authentication implementation details** → retain structural auth type signals and require owner validation.
- **Preferred model rankings can become stale** → allow endpoint override and keep selection logic isolated.

## Migration Plan

1. Validate unit tests, notebook contracts, compilation, OpenSpec, and bundle configuration.
2. Deploy the bundle to a controlled Databricks workspace with an explicit profile.
3. Run the opt-in fixture lifecycle against an approved Azure test location.
4. Inspect `findings.json`, `migration-plan.md`, and `assessment.html` for all scenarios.
5. Verify teardown independently and remove temporary Databricks secrets.
6. Publish only after tracked content is scanned for environment-specific and secret values.

Rollback is a Git revert plus a bundle redeploy. Assessment runs do not create target workloads, so no workload rollback is required.
