# dbx-adf-migration-profiler

Profile Azure Data Factory definitions with wkmigrate and produce a concise, read-only migration-readiness summary. The project reports observed support, unsupported types, property-level caveats, and a phased validation strategy. It does not translate pipelines or deploy migrated workloads.

The normal workflow is read-only: supply an existing ADF definition, run the profiler, and review the generated report. Optional fixture notebooks exist only for maintainers who want to test the profiler against disposable Azure resources. They are isolated from the assessment notebook and require explicit opt-in before any Azure write or delete operation.

## Start here: read-only assessment

Most users need only `notebooks/profile_adf_migration.ipynb`.

1. Export an ADF ARM template or Git-mode project, or configure read-only access to one live factory.
2. Run the profiling notebook in exactly one input mode.
3. Review the HTML summary displayed at the end of the notebook.
4. Keep the generated `assessment.html`, `assessment.md`, and `assessment.json` as planning evidence.

The profiler does not require fixture setup or teardown. Do not run the fixture notebooks or lifecycle job for a normal customer assessment.

## What the assessment does

- profiles one live factory, ARM template, or ADF Git export through wkmigrate;
- records the installed wkmigrate version and observed factory counts;
- labels pipelines with unsupported objects as `manual_redesign`;
- labels recognized top-level objects as `supported_with_constraints` until property-level behavior is validated;
- writes sanitized `assessment.html`, `assessment.md`, and `assessment.json` files;
- recommends pilot selection, manual redesign, parallel validation, and cutover planning steps.

The summary is planning evidence, not a guarantee that a pipeline can run unchanged on Databricks.

## How to interpret the report

| Result | Meaning | Recommended action |
| --- | --- | --- |
| `supported_with_constraints` | wkmigrate recognizes the observed top-level objects, but property behavior and runtime parity are not proven | Treat it as a pilot candidate only after reviewing limitations and completing validation |
| `requires_validation` | The profiler lacks enough evidence for a migration decision, or recognized objects still need property-level testing | Inspect the source definition, credentials, expressions, networking, and runtime behavior |
| `manual_redesign` | At least one observed activity, dataset, or linked service is unsupported | Plan a replacement pattern before any migration work |

The HTML summary shows the pipeline findings first, followed by unsupported types, validation candidates, manual-redesign candidates, next steps, and interpretation limits. The Markdown report is suitable for reviews and tickets. The JSON report contains the same sanitized evidence for automation.

`pilot_candidates` are candidates for deeper testing, not approved migrations. A pipeline can appear in both `pilot_candidates` and `requires_validation` because recognized top-level types still require property-level and runtime validation.

## Requirements

- Python 3.12.
- A notebook environment containing the upstream `wkmigrate` package and its Azure dependencies.
- For live factory profiling, a service principal with read-only Data Factory access.
- For optional fixture creation, an Azure subscription where the user has permission to create Data Factory resources and where `Microsoft.DataFactory` is registered. Dedicated mode also requires permission and quota to create a resource group.

Dedicated mode creates and removes a resource group. When resource-group quota is unavailable, existing-group mode can use a non-production test resource group; teardown leaves the group and unrelated resources unchanged and deletes only exact-name fixtures with matching ownership tags.

## Manual Databricks upload

1. Download the repository as a ZIP archive.
2. Import the archive into a Databricks Workspace folder. Import the entire repository so `src/` is available.
3. Attach `notebooks/profile_adf_migration.ipynb` to serverless compute with wkmigrate available in the environment.
4. Choose exactly one mode:
   - `factory`: set `subscription_id`, `resource_group_name`, `factory_name`, and secret-scope key names.
   - `arm_template`: set `arm_template_path` to an exported ARM JSON file.
   - `git_export`: set `git_export_path` to an ADF Git-mode export directory.
5. Set `output_directory` to a Workspace or Unity Catalog Volume path when reports must persist after the cluster session.
6. Run all cells and review the displayed HTML summary. The same run directory contains `assessment.html`, `assessment.md`, and `assessment.json`.

The live mode reads the Azure tenant, client ID, and client secret from a Databricks secret scope. Do not enter secrets in widgets.

## Optional: disposable sample factories

This section is for profiler maintainers and controlled demonstrations. It is not part of the typical assessment workflow.

The optional generator creates three empty, definition-only factories in one dedicated resource group:

| Scenario | Definition | Expected assessment use |
| --- | --- | --- |
| Supported | `SetVariable` activity | Recognized top-level type; validate runtime behavior before migration |
| Constrained | `ForEach` with a pipeline expression and a managed-identity `WebActivity` | Demonstrates documented expression and authentication caveats |
| Unsupported | `Wait` activity | Demonstrates a type that requires manual redesign |

The factories do not connect to source data, start triggers, or run pipelines.

### Explicit opt-in and Azure configuration

For local use, copy `.env.example` to `.env` and fill in values. `.env` is ignored by Git. In Databricks, use widgets for non-secret values and a secret scope for credentials.

Never add a real tenant ID, subscription ID, account name, credential, or environment-specific resource name to tracked files.

The creation notebook performs no Azure write unless `confirm_create` is exactly `CREATE`. The teardown notebook performs no delete unless `confirm_delete` is exactly `DELETE`. Both notebooks display a compact HTML receipt at the end.

### Create samples

1. Open `notebooks/create_sample_adfs.ipynb`.
2. Set `subscription_id`, `location`, and an optional `run_id`. A timestamp run ID is generated when it is blank. Set `existing_resource_group_name` only when reusing a non-production test resource group.
3. Configure `secret_scope` and the three secret key names when the notebook cannot use another `DefaultAzureCredential` source.
4. Review the printed resource-group name.
5. Set `confirm_create` to the exact value `CREATE` and run the final cell.
6. Save the generated manifest path and run ID. The manifest contains resource names and tags, not credentials or tenant information.

Every top-level resource receives these ownership tags:

- `created-by=dbx-adf-migration-profiler`
- `run-id=<unique run ID>`
- `purpose=adf-migration-assessment-fixture`
- `expires-at=<UTC timestamp>`

An expiration tag is metadata only; Azure does not automatically remove the resources.

### Profile the samples

Run `notebooks/profile_adf_migration.ipynb` once for each factory from the manifest using `factory` mode. Compare the supported, constrained, and unsupported reports. The assessment remains read-only even when it profiles factories created by the sample notebook.

### Tear down samples

1. Open `notebooks/teardown_sample_adfs.ipynb`.
2. Supply the same subscription, resource-group prefix, and exact run ID used for creation.
3. Review the printed resource-group name.
4. Set `confirm_delete` to the exact value `DELETE` and run the final cell.

In dedicated mode, teardown verifies the resource-group name, project ownership tag, run ID, purpose tag, resource types, and matching tags on every top-level resource before deleting the group. In existing-group mode, teardown ignores unrelated resources, requires all three expected fixture names and ownership tags, and deletes those factories individually without changing or deleting the group.

Azure may charge for resources or operations even when the factories are idle. Tear down samples as soon as testing is complete.

## Databricks Asset Bundle

The bundle deploys a read-only assessment job and a separate unscheduled fixture lifecycle job. The lifecycle job is disabled by convention and by parameter: it cannot create fixtures unless the caller supplies `fixture_lifecycle_opt_in=CREATE`.

For controlled end-to-end validation, the fixture lifecycle job requires runtime subscription, run ID, secret-scope, token-key, and explicit opt-in parameters. It accepts an optional `existing_resource_group_name` for subscriptions at resource-group quota. The job creates fixtures, profiles all three offline ARM templates, and runs guarded teardown with `ALL_DONE`. Do not schedule this job.

Resolve and pass an explicit Databricks profile:

```bash
databricks bundle validate --strict --target dev --profile MY-PROFILE
databricks bundle deploy --target dev --profile MY-PROFILE
```

Run the normal read-only job from the workspace UI after setting its input parameters. Only maintainers testing the fixture lifecycle should run:

```bash
databricks bundle run adf_fixture_lifecycle_test \
  --target dev \
  --profile MY-PROFILE \
  --params fixture_lifecycle_opt_in=CREATE,subscription_id=...,location=...,run_id=...,resource_group_prefix=...,secret_scope=...,access_token_secret_key=...
```

Omitting `fixture_lifecycle_opt_in=CREATE` causes setup to fail before any Azure write.

The job environment must provide wkmigrate. Azure and Databricks environment values are not stored in `databricks.yml`.

## Local validation

```bash
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m py_compile src/dbx_adf_migration_profiler/*.py
openspec validate add-adf-migration-assessment-profiler --strict --json
```

Tests use fake Azure clients. Normal local tests and CI do not create or delete live Azure resources.

## Scope boundary

This project does not call wkmigrate translation methods, generate replacement jobs or bundles, deploy target workloads, modify the profiled factory, or claim workload parity. Actual migration may be added through a separately reviewed OpenSpec change later.
