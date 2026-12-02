# Tasks

## 1. Comprehensive Collection

- [x] 1.1 Implement validated live-factory, ARM-template, and Git-export input modes and verify unit tests reject incomplete configuration.
- [x] 1.2 Collect complete sanitized ADF definitions and dependency analysis and verify fixtures cover supported, constrained, unsupported, nested, and credential-bearing definitions.
- [x] 1.3 Collect official Azure SDK inventory, integration-runtime status, and bounded run history and verify phase failures remain structured partial evidence.

## 2. wkmigrate Diagnostics

- [x] 2.1 Record wkmigrate profiles and supported/unsupported capability registries and verify the installed version is persisted.
- [x] 2.2 Run translation and preparation only in memory and verify findings include intermediate representations, tasks, code, instructions, warnings, and unsupported placeholders without workspace mutation.
- [x] 2.3 Add static validation for generated notebooks and verify invalid Python is reported without execution.

## 3. LLM Planning

- [x] 3.1 Persist `findings.json` before plan generation and verify all top-level evidence reaches the chunking pipeline.
- [x] 3.2 Implement preferred open-weight endpoint auto-selection plus explicit override and verify model-resolution tests.
- [x] 3.3 Generate a dependency-ordered code-agent implementation plan and metadata files, enforce the no-timeline contract, and verify a live Databricks model-serving smoke test.

## 4. Reports and Notebook

- [x] 4.1 Produce detailed HTML, Markdown, and JSON reports containing inventory, constructs, pipeline diagnostics, generated code, runtime evidence, errors, limitations, and the plan; verify report tests.
- [x] 4.2 Update the profile notebook to print every artifact location, display the final HTML, and return a JSON result; verify every Python cell compiles.
- [x] 4.3 Document collection scope, model selection, output interpretation, configuration, and safety boundaries and verify commands match delivered files.

## 5. Optional Fixture Lifecycle

- [x] 5.1 Keep fixture setup separate and require exact `CREATE` confirmation; verify fake clients observe no writes without opt-in.
- [x] 5.2 Keep teardown separate and require exact `DELETE` confirmation plus deterministic identity and ownership tags; verify refusal and existing-group paths.
- [x] 5.3 Configure the opt-in lifecycle job to run setup, all reports with plan generation, and teardown while keeping environment values external.

## 6. Integration Verification

- [x] 6.1 Run unit tests, compilation, notebook contracts, strict OpenSpec validation, strict bundle validation, public-value scans, and prohibited-mutation scans.
- [x] 6.2 Commit and push the completed public implementation to `main`.
- [x] 6.3 Deploy with an explicit Databricks profile, run the opt-in setup/report/teardown lifecycle, inspect generated findings and plans, and independently verify cleanup.

## 7. Update-safe Git Folder Execution

- [x] 7.1 Add a shared external JSON config schema and CLI initialization/validation commands with package-default, file, and non-empty override precedence.
- [x] 7.2 Update all notebooks and jobs to use `config_path`, locate a full Git Folder checkout from the notebook Workspace path, and keep `CREATE` and `DELETE` outside the config schema.
- [ ] 7.3 Put Git Folder setup before CLI and bundle setup in the README, then validate, deploy, and run the profiler with an external Workspace config.

## Workflow follow-up

- Archive the OpenSpec change after implementation verification and review are complete.
- Add executable migration in a separate future change if approved.
