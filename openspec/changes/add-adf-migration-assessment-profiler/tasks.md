# Tasks

## 1. Project Foundation

- [ ] 1.1 Add the `src/dbx_adf_migration_profiler` package skeleton and dependency contract for the tested Python and wkmigrate versions; verify imports succeed in the project virtual environment.
- [ ] 1.2 Update `databricks.yml` and add a serverless assessment job resource that syncs notebooks, source modules, and examples without a host or profile; verify `databricks bundle validate --strict` succeeds with an explicitly resolved profile.
- [ ] 1.3 Add CI for Python 3.12, unit tests, compilation, notebook contract checks, and strict OpenSpec validation; verify the workflow commands pass locally.

## 2. Profiling Inputs and Normalization

- [ ] 2.1 Implement validated configuration for exactly one of live factory, ARM template, or Git-mode export input; verify unit tests cover all valid modes and ambiguous or missing configuration errors.
- [ ] 2.2 Implement the thin wkmigrate profiler adapter for the three input modes and include the installed wkmigrate version in results; verify tests use fakes to prove no translation or deployment interfaces are called.
- [ ] 2.3 Normalize the wkmigrate `FactoryProfile` into a serializable assessment model with factory and per-pipeline inventory; verify fixture-based tests cover pipelines, activities, datasets, linked services, triggers, and integration runtimes.

## 3. Classification and Strategy

- [ ] 3.1 Implement support, constrained-support, manual-redesign, and requires-validation findings using wkmigrate evidence plus documented constraints; verify tests cover supported, unsupported, constrained, and unknown constructs.
- [ ] 3.2 Implement explainable per-pipeline complexity bands and pilot-candidate selection from inventory and findings; verify tests assert both the recommendation and its contributing evidence.
- [ ] 3.3 Implement phased strategy recommendations that separate direct candidates, constrained candidates, manual redesign work, and unresolved investigation; verify incomplete evidence never produces a migration-ready conclusion.

## 4. Sanitized Assessment Outputs

- [ ] 4.1 Implement whitelist-based redaction and normalized error recording before display or persistence; verify regression tests reject secrets, tokens, passwords, connection strings, and raw linked-service properties.
- [ ] 4.2 Implement Markdown and JSON assessment rendering with executive summary, inventory, limitations, pilot candidates, and next steps; verify golden or structured tests cover complete and partial assessments.
- [ ] 4.3 Implement pipeline and findings CSV exports plus the raw formatted wkmigrate profile text; verify CSV tests cover stable columns, quoting, evidence fields, and timestamped output paths.

## 5. Databricks Notebook Workflow

- [ ] 5.1 Add the serverless assessment notebook with widgets, secret-scope access, progress events, sanitized displays, timestamped output package creation, and JSON notebook exit; verify every Python code cell compiles in the notebook contract test.
- [ ] 5.2 Add generic ARM and Git-export example fixtures that contain supported, unsupported, constrained, and credential-bearing definitions; verify the offline example produces all expected assessment artifacts without network or Azure credentials.
- [ ] 5.3 Add a source and notebook safety test that fails on translation, `to_job`, `to_asset_bundle`, deployment, target-workspace, or mutation code paths; verify the complete test suite proves the project remains analysis-only.

## 6. Public Instructions and Integration Checks

- [ ] 6.1 Write public documentation for repository ZIP import, serverless setup, Data Factory Reader permissions, Databricks secret configuration, offline export profiling, DAB deployment, report interpretation, and migration-planning next steps; verify each documented path and command matches the delivered files.
- [ ] 6.2 Document the exact assessment boundary, wkmigrate version evidence, constrained-support caveats, and the absence of generated migration artifacts; verify no documentation presents profiler results as guaranteed workload parity.
- [ ] 6.3 Run unit tests, compilation, notebook contract tests, the offline example, strict OpenSpec validation, customer-name scans, and prohibited-migration-call scans; record the commands and verify all checks pass before review.

## 7. Disposable Azure Data Factory Fixtures

- [x] 7.1 Implement environment-neutral fixture configuration, deterministic generic ADF scenario definitions, required ownership tags, and an Azure client boundary; verify unit tests cover supported, constrained, unsupported, and missing-confirmation plans without live Azure calls.
- [x] 7.2 Add a Databricks sample-generation notebook that reads Azure values from widgets, secrets, environment variables, or ignored `.env`, requires exact `CREATE` confirmation, and writes a non-secret manifest; verify its Python cells compile and tracked content contains no environment-specific Azure identifiers.
- [x] 7.3 Add a Databricks teardown notebook that requires exact `DELETE` confirmation, verifies deterministic fixture names and tags, deletes dedicated groups only when exclusively owned, and supports tagged fixture-only cleanup in an existing test group; verify fake-client tests cover both modes and refusal paths.
- [x] 7.4 Document fixture prerequisites, costs, expiration tags, manifest handling, and mandatory teardown while keeping tenant and subscription examples generic; verify documented names and settings match the delivered notebooks.

## Workflow follow-up

- Review the implementation and generated sample assessment before publishing the repository.
- Archive the OpenSpec change after implementation verification is complete.
