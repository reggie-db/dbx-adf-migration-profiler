# dbx-adf-migration-profiler

Collect comprehensive, sanitized Azure Data Factory evidence and use a Databricks-hosted LLM to produce a code-agent implementation plan. The project is assessment-only: it does not deploy jobs, create target workloads, modify the source factory, or perform a migration.

Most users run one notebook:

`notebooks/profile_adf_migration.ipynb`

Fixture setup and teardown are separate, optional, and disabled unless a maintainer explicitly opts in.

## Preferred setup: Databricks Git Folder

Use a full Databricks Git Folder checkout. The notebooks locate the repository from their Workspace path and import the adjacent `src/` tree, so copying an individual notebook is not supported.

1. In the Databricks Workspace, select **Create > Git folder**.
2. Use `https://github.com/reggie-db/dbx-adf-migration-profiler.git` and check out `main`.
3. Open `config/adf-profiler.example.json` from the checkout and copy it to a Workspace file outside the Git Folder, such as `/Workspace/Users/<user>/.config/dbx-adf-migration-profiler/config.json`.
4. Edit the external file for the assessment. Store secret-scope and secret-key names in the file, but store credential values in Databricks secrets.
5. Open `notebooks/profile_adf_migration.ipynb` from the Git Folder on serverless compute.
6. Run the first two cells, set the `config_path` widget to the external Workspace file, rerun the second cell, and continue through the notebook.
7. Review `assessment.html`, then use `findings.json` and `migration-plan.md` for the complete evidence and code-agent plan.

Keep the external config outside the Git Folder. Pulling or resetting the Git Folder then updates code without replacing assessment settings. An ignored checkout-local file at `config/adf-profiler.local.json` also works, but the external Workspace path is safer for shared or frequently refreshed Git Folders.

Configuration resolves in this order:

1. package defaults;
2. the JSON file selected by `config_path`, `ADF_MIGRATION_PROFILER_CONFIG`, or ignored `config/adf-profiler.local.json`;
3. non-empty notebook or job parameter overrides.

The `confirm_create` and `confirm_delete` safety values are intentionally excluded from the config schema. They must be provided explicitly for each fixture operation.

## CLI setup

Clone and prepare a local checkout:

```bash
git clone https://github.com/reggie-db/dbx-adf-migration-profiler.git
cd dbx-adf-migration-profiler
uv sync
uv run adf-migration-profiler init-config --output config/adf-profiler.local.json
uv run adf-migration-profiler validate-config --config config/adf-profiler.local.json
```

`init-config` refuses to overwrite an existing file. `config/adf-profiler.local.json` and `.env` are ignored so pulls do not replace local settings.

Create the Databricks Git Folder from the CLI:

```bash
databricks repos create \
  https://github.com/reggie-db/dbx-adf-migration-profiler.git \
  gitHub \
  --path /Workspace/Users/<user>/dbx-adf-migration-profiler \
  --profile <profile>
```

Upload the local config to an update-safe Workspace path:

```bash
databricks workspace mkdirs \
  /Workspace/Users/<user>/.config/dbx-adf-migration-profiler \
  --profile <profile>

databricks workspace import \
  /Workspace/Users/<user>/.config/dbx-adf-migration-profiler/config.json \
  --file config/adf-profiler.local.json \
  --format AUTO \
  --overwrite \
  --profile <profile>
```

The Git Folder path and config path are independent. Updating the Git Folder does not modify the external config.

## Workflow

1. **Optional setup**: create short-lived, tagged ADF fixtures for profiler testing.
2. **Collect**: read one live factory, ARM template, or ADF Git export.
3. **Analyze**: run wkmigrate profiling, capability checks, in-memory translation, and in-memory preparation previews.
4. **Inspect runtime evidence**: for live factories, use the official Azure Data Factory SDK to collect object definitions, integration-runtime status, and bounded run history.
5. **Persist evidence**: write every sanitized finding to `findings.json` before invoking a model.
6. **Generate implementation plan**: send the complete evidence package to a configurable Databricks Model Serving endpoint and write `migration-plan.md`.
7. **Report**: write and display detailed HTML, Markdown, and JSON engineering reports.
8. **Optional teardown**: delete only fixtures with the expected deterministic names and ownership tags.

The normal workflow begins at step 2 and ends at step 7. A normal user does not need setup or teardown.

## What is collected

### Complete sanitized definitions

- factories;
- pipelines, including nested activities and policies;
- datasets and linked-service references;
- linked services, with credential-shaped fields redacted;
- triggers and pipeline references;
- integration runtimes;
- mapping data flows;
- credentials and global parameters;
- managed virtual networks and managed private endpoints;
- private endpoint connections;
- change data capture definitions.

### Static migration analysis

- activity, dataset, linked-service, trigger, integration-runtime, authentication, and expression-function type counts;
- nested control-flow depth;
- parameters, variables, concurrency, annotations, expressions, inputs, outputs, dependencies, retry policy, and timeout policy;
- pipeline-to-pipeline, pipeline-to-dataset, and dataset-to-linked-service dependency graphs;
- credential-bearing linked-service signals;
- self-hosted integration-runtime signals;
- pipelines with expressions or nested control flow.

### Official Azure SDK evidence

Live `factory` mode additionally collects:

- factory metadata;
- SDK versions of all supported definition types;
- integration-runtime status;
- pipeline runs within the configured history window;
- activity runs for the collected pipeline runs;
- trigger runs;
- collection errors by SDK phase rather than silently dropping unavailable evidence.

The default history window is 30 days. `max_pipeline_runs` and `max_activity_runs` bound the output size.

### wkmigrate evidence

The profiler records:

- the installed wkmigrate version;
- factory and pipeline profiles;
- supported and unsupported capability registries;
- observed supported, unsupported, and not-observed types;
- in-memory translation intermediate representation;
- unsupported placeholders and not-translatable records;
- in-memory preparation results;
- generated Databricks task definitions;
- generated notebook code;
- generated secret and pipeline instructions with values redacted;
- preparation warnings and failures;
- static Python syntax checks for generated notebook code.

Generated code is evidence, not an output to deploy. It is never executed by the profiler and is not written as a deployable workspace artifact.

## LLM implementation plan

`generate_plan=true` is the default. The planner processes every record from `findings.json`, chunks large evidence packages without dropping records, summarizes chunks when necessary, produces a draft, and runs an evidence-audit pass before writing a code-agent plan with:

1. scope and evidence basis;
2. current-state constraints;
3. target architecture decisions;
4. dependency-ordered work packages;
5. an object implementation matrix;
6. validation commands;
7. security, identity, and secret handling;
8. operational readiness and rollback conditions;
9. blockers and open decisions;
10. explicit non-goals;
11. an implementation handoff checklist.

Every work package includes dependencies, evidence references, target files or modules, checkbox implementation tasks, acceptance criteria, validation commands or procedures, and blockers. The plan orders work through dependencies only. It rejects timeline, migration-wave, duration, staffing, ownership, and effort-estimate language.

Recommendations must be marked as confirmed, inferred, or requiring validation. Unknown target-workspace choices become discovery tasks and blockers rather than invented storage, identity, secret, network, compute, orchestration, deployment, or repository decisions. Work packages produce proposed repository files, configuration schemas, tests, mapping specifications, and non-mutating validators. Validation commands are non-mutating. Workspace provisioning, execution, cutover, source-trigger changes, and resource mutations remain future approval gates.

The model receives sanitized evidence only. The generated plan is tool-agnostic: it describes engineering work that can be carried out by Genie Code, Claude, Codex, Cursor, or another reviewed implementation workflow rather than prescribing the diagnostic collector as the migration mechanism.

### Model selection

Leave `model_endpoint` blank to auto-select the first available endpoint from this preference order:

1. `databricks-gpt-oss-120b`
2. `databricks-qwen35-122b-a10b`
3. `databricks-llama-4-maverick`
4. `databricks-meta-llama-3-3-70b-instruct`

The order favors the strongest broadly available open-weight Databricks-hosted model known to this project. Set `model_endpoint` to override it with any compatible chat endpoint, including an externally backed endpoint such as GPT when configured in the workspace.

Model availability changes over time. If none of the preferred endpoints is available, set `model_endpoint` explicitly.

## Input modes

Choose exactly one mode in `profile_adf_migration.ipynb`.

### `arm_template`

Use an exported ADF ARM template.

Required settings:

- `mode=arm_template`
- `arm_template_path=/path/to/template.json`
- `output_directory=/persistent/output/path`

This mode is offline after dependencies are installed. SDK runtime history is unavailable.

### `git_export`

Use the root of an ADF Git-mode export.

Required settings:

- `mode=git_export`
- `git_export_path=/path/to/export`
- `output_directory=/persistent/output/path`

This mode is offline after dependencies are installed. SDK runtime history is unavailable.

### `factory`

Use read-only access to one live ADF factory.

Required settings:

- `mode=factory`
- `subscription_id`
- `resource_group_name`
- `factory_name`
- `secret_scope`
- `tenant_id_secret_key`
- `client_id_secret_key`
- `client_secret_secret_key`
- `output_directory`

Grant the service principal read-only Data Factory access. The notebook reads credentials from Databricks secrets and does not display or persist them.

## Output package

Every notebook run creates a timestamped directory beneath `output_directory`.

| Artifact | Purpose |
| --- | --- |
| `findings.json` | Complete sanitized evidence package and the exact input to the planner |
| `migration-plan.md` | LLM-generated code-agent implementation plan |
| `migration-plan-metadata.json` | Selected endpoint, chunk count, provider, and generation time |
| `assessment.html` | Self-contained engineering report with inventory, diagnostics, generated code, runtime evidence, and the full implementation plan |
| `assessment.md` | Text report suitable for reviews and tickets; includes the implementation plan |
| `assessment.json` | Deterministic report model and evidence index |

The notebook prints every location and displays `assessment.html` at the end.

## How to interpret results

| Result | Meaning | Action |
| --- | --- | --- |
| `supported_with_constraints` | Translation and preparation diagnostics completed without unsupported placeholders or generated-code syntax failures | Treat as a pilot candidate only after semantic, runtime, security, and operational validation |
| `requires_validation` | Translation or preparation failed, an unsupported placeholder remains, or generated Python failed syntax validation | Inspect the relevant evidence and resolve the gap before selecting the pipeline |
| `manual_redesign` | An observed activity type is unsupported by the pinned wkmigrate version | Define and validate a replacement pattern before migration planning proceeds |

Important limits:

- A recognized type does not prove property-level or semantic parity.
- Successful Python syntax validation does not prove generated code will run.
- Redaction intentionally removes credential values needed for authentication implementation.
- Runtime evidence is limited by permissions, history, and configured caps.
- The LLM plan is a proposal, not an approved architecture or executable migration.

## Databricks Asset Bundle

Resolve a Databricks profile first, then pass it explicitly on every CLI command.

```bash
databricks bundle validate --strict --target dev --profile <profile>
databricks bundle deploy --target dev --profile <profile>
databricks bundle run adf_migration_profiler \
  --target dev \
  --profile <profile> \
  --notebook-params config_path=/Workspace/Users/<user>/.config/dbx-adf-migration-profiler/config.json
```

The deployed assessment job is `adf_migration_profiler`. Its only bundle-defined notebook parameter is `config_path`; package defaults and the external file own the reusable settings. Any non-empty run-level notebook parameters override the file for that run.

The bundle intentionally omits a host and profile. Environment-specific Databricks configuration remains outside the public repository.

## Optional disposable fixtures

The fixture notebooks are for maintainers testing the profiler, not for normal assessments:

- `notebooks/create_sample_adfs.ipynb`
- `notebooks/teardown_sample_adfs.ipynb`

The setup notebook creates supported, constrained, and unsupported ADF scenarios with generic definitions. It also writes offline ARM templates so report generation can run without executing the factories.

Fixture safeguards:

- setup requires the exact confirmation `CREATE`;
- teardown requires the exact confirmation `DELETE`;
- every factory is tagged with project ownership, run ID, purpose, and expiration;
- dedicated mode deletes a resource group only when every top-level resource is owned by the run;
- existing-group mode deletes only deterministic, tagged fixture factories and leaves the group and unrelated resources unchanged;
- setup never starts pipelines or triggers;
- automated tests use fake Azure clients.

### Local configuration

Copy `.env.example` to ignored `.env`. Put subscription, tenant, client, secret, location, and optional test resource-group values only in `.env`.

```bash
cp .env.example .env
```

Do not commit `.env`. The repository ignore rules cover `*.env`.

### Databricks configuration

Use Databricks secrets for Azure credentials or a short-lived access token. Do not place tenant, subscription, resource-group, credential, or environment-specific values in tracked notebooks, YAML, or documentation.

### Opt-in lifecycle job

The deployed `adf_fixture_lifecycle_test` job runs setup, all three assessments, LLM plan generation, and teardown. It remains inert unless `fixture_lifecycle_opt_in=CREATE` is supplied.

Required job parameters include:

- `fixture_lifecycle_opt_in=CREATE`
- `config_path` for reusable fixture and profiler settings
- unique `run_id`
- optional non-empty overrides such as `subscription_id`, `location`, `secret_scope`, and `access_token_secret_key`
- optional `existing_resource_group_name`
- optional `model_endpoint`

Teardown runs with `ALL_DONE` after the report tasks and uses the exact run ID. Confirm cleanup independently after the job finishes.

## Local development

Python 3.12 is required. The project pins wkmigrate in the Databricks job environments to a reviewed commit.

```bash
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m py_compile src/dbx_adf_migration_profiler/*.py
openspec validate add-adf-migration-assessment-profiler --strict --json
databricks bundle validate --strict --target dev --profile <profile>
```

Tests cover configuration, redaction, static analysis, generated-code validation, model resolution, evidence chunking, notebook contracts, fixture ownership, and teardown refusal paths.

## Scope boundary

This project may call wkmigrate translation and preparation functions only to collect diagnostic evidence in memory. It does not:

- persist generated notebooks, jobs, or bundle definitions as deployable artifacts;
- create target Databricks workloads;
- deploy or execute translated workloads;
- modify the source ADF factory;
- claim migration or workload parity;
- perform cutover or teardown outside the explicitly confirmed fixture workflow.

Actual migration can be added later through a separately reviewed OpenSpec change.
