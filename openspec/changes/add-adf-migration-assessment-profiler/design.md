# Design

## Context

See `proposal.md` for motivation and `specs/adf-migration-assessment/spec.md` for the behavioral contract. The repository is intentionally modeled on `dbx-metadata-generator`: a public Databricks Asset Bundle containing a serverless notebook, dependency-light helper modules, focused tests, CI, and manual ZIP import instructions.

wkmigrate already owns ADF discovery, support registries, and profiling for three sources: a live `FactoryClient`, a parsed ARM template, and a Git-mode export directory. The project will consume those public profiler interfaces instead of duplicating ADF parsing or translator support logic.

## Goals / Non-Goals

**Goals:**

- Make wkmigrate profiling easy to configure and run from a Databricks notebook or DAB job.
- Convert the structured profile into evidence-backed Markdown, JSON, and CSV assessment artifacts.
- Explain what is directly supported, constrained, unsupported, or unresolved and connect those findings to a phased migration strategy.
- Keep all outputs sanitized and suitable for sharing during migration planning.
- Provide optional disposable ADF fixtures that exercise supported, constrained, and unsupported assessment results without using customer resources.

**Non-Goals:**

- Calling `to_job`, `to_asset_bundle`, translator entry points, deployment adapters, or any API that creates or modifies workloads.
- Generating notebooks, bundle YAML, replacement pipelines, or production migration code.
- Claiming feature parity solely because a top-level ADF type is recognized.
- Replacing detailed architecture review, workload validation, performance testing, or cutover planning.
- Provisioning production or shared Azure resources, retaining sample resources indefinitely, or automatically running teardown after assessment.

## Decisions

### Reuse wkmigrate as the source of truth

The notebook will import `profile_factory`, the profile data models, and supported-type registries from a pinned compatible wkmigrate release. It will not copy translator registries or parse ADF objects independently.

**Rationale:** The profiler uses the same registries as translation and already supports live factories, ARM templates, and Git-mode exports. Reuse avoids a second, drifting definition of support.

**Alternative considered:** Implement a local ADF JSON parser and capability matrix. Rejected because it would duplicate the owning library and become stale as wkmigrate changes.

### Use deterministic assessment logic

The first release will not require a language model. Helper modules will normalize the `FactoryProfile`, calculate explainable per-pipeline complexity bands, group findings, and render strategy guidance from explicit rules.

**Rationale:** Migration-readiness claims must be traceable to observed objects and installed capability evidence. Deterministic output is easier to test, review, and publish safely.

**Alternative considered:** Ask a model to create the strategy narrative. Deferred because it adds cost and may overstate support. A later optional summarizer can consume only the sanitized assessment model without changing the core evidence.

### Keep the notebook as a thin orchestrator

The notebook will own widgets, Databricks secret access, progress events, display, and notebook exit values. Reusable Python modules will own configuration validation, profile normalization, classification, redaction, report rendering, and file output.

**Rationale:** This matches the metadata-generator layout and allows local standard-library unit tests plus a notebook contract test.

### Support three explicit input modes

- `factory`: construct a read-only `FactoryClient` from non-secret widgets and a Databricks secret-scope value for the Azure client secret.
- `arm_template`: load one exported ARM JSON file from a Workspace or Volume path and pass the parsed dictionary to `profile_factory`.
- `git_export`: pass an ADF Git-mode export directory to `profile_factory`.

Exactly one mode must be configured. Offline modes require no Azure or Databricks deployment credentials.

**Rationale:** These are the input modes wkmigrate already supports and cover both connected and customer-controlled export workflows.

### Produce one assessment package per run

Each run will create a timestamped directory containing:

- `assessment.md`: human-readable executive summary, inventory, limitations, pilot candidates, and phased next steps.
- `assessment.json`: complete sanitized normalized model, run configuration without secrets, installed wkmigrate version, and error records.
- `pipeline_assessment.csv`: one row per pipeline with counts, support percentages, complexity band, blocking findings, and pilot candidacy.
- `findings.csv`: one row per unsupported, constrained, or unresolved finding with evidence and recommended investigation.
- `profile.txt`: wkmigrate's human-readable profile for direct comparison.

The notebook will display the summary tables and return a JSON run summary containing output paths and counts.

**Rationale:** The package supports executive review, engineering follow-up, and programmatic analysis without creating migration artifacts.

### Separate support from readiness

Top-level support comes from wkmigrate. The project will add an assessment layer with four statuses:

- `supported`: recognized without a known documented constraint in the observed shape.
- `supported_with_constraints`: recognized, but documentation limits expressions, authentication, dataset direction, payload size, or similar behavior.
- `manual_redesign`: unsupported by the installed profiler registry.
- `requires_validation`: evidence is missing, properties cannot be inspected safely, or support cannot be proven.

Complexity and pilot recommendations will be derived from counts and findings, not treated as translation guarantees.

**Rationale:** wkmigrate support is necessary evidence but does not prove workload-level parity.

### Enforce the no-migration boundary structurally

Application code will import only profiler and profile-model modules from wkmigrate. Tests will scan notebook and source code for prohibited migration calls and translation/deployment imports. Configuration will expose no target workspace, deploy, translate, or bundle-generation parameters.

**Rationale:** Documentation alone is insufficient for a public analysis-only tool. The code shape and tests must make accidental migration difficult.

### Isolate disposable Azure fixtures from assessment execution

Sample creation and teardown will be separate notebooks and helper functions. The assessment notebook remains read-only and never imports the fixture mutation helpers. Creation requires the exact `CREATE` confirmation; teardown requires the exact `DELETE` confirmation.

Each run uses a dedicated resource group with a configurable generic prefix and a generated or user-supplied run ID by default. When a subscription cannot create another resource group, the user may explicitly select an existing non-production test resource group. Every top-level fixture uses these tags; the dedicated resource group uses them as well:

- `created-by=dbx-adf-migration-profiler`
- `run-id=<unique run identifier>`
- `purpose=adf-migration-assessment-fixture`
- `expires-at=<UTC timestamp>`

The generator creates generic factories that demonstrate supported activity types, documented property-level constraints, and unsupported activity or dataset types. The resources are definitions for profiling and are not started or connected to real data systems.

In dedicated mode, teardown resolves the resource group from the run ID, verifies the name prefix and every ownership tag, lists top-level resources, and refuses deletion if any resource is missing matching ownership tags. Only then may it delete the dedicated resource group. In existing-group mode, teardown derives the exact expected fixture names, requires matching ownership tags on all three fixtures, ignores unrelated resources, and deletes the fixtures individually without changing or deleting the resource group.

**Rationale:** A dedicated tagged boundary is the safest default. Exact-name and ownership-tag verification provides a quota-safe fallback while keeping unrelated resources outside the deletion scope.

**Alternative considered:** Delete individual resources based only on names. Rejected because names alone do not prove ownership; existing-group mode requires deterministic names and matching project, run, purpose, and expiration tags.

### Keep Azure environment values outside tracked content

Subscription, tenant, account, resource-group prefix overrides, and credentials will come from notebook widgets, Databricks secrets, environment variables, or an ignored local `.env`. The repository may include only a placeholder `.env.example`.

**Rationale:** The repository is public and must not disclose or couple itself to any specific tenant or subscription.

### Redact before persistence or display

The profiler output will be transformed into a whitelist-based assessment model. Reports will include resource names, object types, counts, and non-secret structural metadata, but never raw linked-service property dictionaries, passwords, tokens, client secrets, connection strings, or full credentials.

**Rationale:** Exported ADF definitions and linked services can contain credential-bearing properties. Whitelisting is safer than attempting to blacklist every secret key.

### Mirror public deployment and CI conventions

The DAB will omit workspace host and profile, use a serverless notebook task, sync only notebooks and source modules, and provide a narrow sample/offline job configuration. CI will use Python 3.12, `unittest`, `py_compile`, OpenSpec strict validation, and a notebook contract test.

**Rationale:** This preserves the accessible import-and-run workflow of the reference project while keeping deployment environment-neutral.

## Risks / Trade-offs

- **[wkmigrate capability drift]** → Pin a compatible release range, record the installed version in every output, and keep support decisions delegated to that installed version.
- **[Top-level support hides property-level gaps]** → Report constrained support separately, include documented constraints, and use `requires_validation` when the observed configuration cannot prove compatibility.
- **[ADF exports contain secrets]** → Use whitelist-based normalization, never persist raw resource definitions, and add redaction regression tests.
- **[Live profiling permissions are excessive]** → Document the Azure Data Factory Reader role and require secrets through a Databricks secret scope rather than plain widgets.
- **[Public package availability or runtime compatibility changes]** → Document the tested wkmigrate and Python versions and fail early with a clear dependency message.
- **[Complexity scores appear authoritative]** → Publish the contributing counts and rules beside every band and label them planning heuristics rather than effort estimates.
- **[Fixture teardown deletes unrelated resources]** → Require exact ownership and run-ID tags plus explicit confirmation. Delete a dedicated group only after complete ownership verification; in an existing group, delete only deterministic fixture IDs with matching tags.
- **[Fixture resources incur cost or remain abandoned]** → Use definition-only ADF fixtures, keep triggers stopped, add expiration tags, and document teardown as an explicit required step.
- **[Public repository leaks Azure environment details]** → Keep real values in ignored `.env` or secret stores and scan tracked content for tenant, subscription, and account identifiers.

## Migration Plan

1. Add the helper modules and unit tests for normalization, classification, redaction, complexity, and report rendering.
2. Add the Databricks notebook with the three input modes and timestamped output package.
3. Add the DAB job resource, sync rules, offline fixtures, and notebook contract tests.
4. Add separate sample-creation and teardown notebooks with tagged resource-group ownership and fake-client safety tests.
5. Add public setup, Azure permission, offline export, fixture lifecycle, report interpretation, and safety documentation.
6. Validate locally, run strict OpenSpec validation, and validate the DAB with an explicitly resolved Databricks profile when implementation is ready for workspace testing.

Rollback for the assessment consists of removing the notebook job and generated assessment files. Disposable fixtures are rolled back only through the guarded teardown notebook for their matching run ID. The profiler itself does not alter source or target workloads.
