# Spec Delta

## Purpose

Provide a comprehensive, sanitized Azure Data Factory evidence package and an LLM-backed Databricks migration strategy without deploying migrated workloads or modifying the assessed factory.

## ADDED Requirements

### Requirement: Collect from one explicit source
The system SHALL collect exactly one user-selected source: a read-only live factory, an ARM template, or an ADF Git-mode export.

#### Scenario: Collect a live factory
- **WHEN** the user supplies valid read-only live-factory settings
- **THEN** the system inventories the factory and runtime evidence without modifying Azure resources

#### Scenario: Collect an ARM template
- **WHEN** the user supplies a valid ARM template
- **THEN** the system collects its ADF definitions without requiring live Azure access

#### Scenario: Collect a Git export
- **WHEN** the user supplies a valid ADF Git export directory
- **THEN** the system collects supported resource JSON from that directory

#### Scenario: Reject invalid source configuration
- **WHEN** required settings are missing or conflicting
- **THEN** the system fails before collection with a clear configuration error

### Requirement: Persist comprehensive sanitized findings
The system SHALL write `findings.json` containing collected definitions, static analysis, tool evidence, errors, and safety metadata before invoking an LLM.

#### Scenario: Successful collection
- **WHEN** collection completes
- **THEN** `findings.json` contains sanitized factories, pipelines, datasets, linked services, triggers, integration runtimes, data flows, credentials, global parameters, network resources, private endpoints, and change-data-capture definitions when present

#### Scenario: Partial collection
- **WHEN** one collection phase fails but other evidence remains available
- **THEN** the system records a structured phase error and preserves successful findings

#### Scenario: Credential-bearing metadata
- **WHEN** source metadata contains secrets, tokens, passwords, keys, or connection strings
- **THEN** persisted findings preserve structural information but exclude the credential values

### Requirement: Analyze definitions and dependencies
The system SHALL derive activity structure, type counts, expressions, parameters, policies, dependencies, and migration signals from collected definitions.

#### Scenario: Nested pipeline
- **WHEN** a pipeline contains nested control flow
- **THEN** the findings include every nested activity and maximum nesting depth

#### Scenario: Referenced resources
- **WHEN** pipelines and datasets reference other resources
- **THEN** the findings include pipeline-to-pipeline, pipeline-to-dataset, and dataset-to-linked-service relationships

#### Scenario: Migration-sensitive configuration
- **WHEN** definitions contain self-hosted runtimes, credential-bearing linked services, expressions, or nested control flow
- **THEN** the findings identify those signals for migration planning

### Requirement: Collect official SDK runtime evidence
Live-factory mode SHALL use the official Azure Data Factory management SDK to collect broad resource inventory, integration-runtime status, and bounded run history.

#### Scenario: Runtime history enabled
- **WHEN** live mode uses a positive history window
- **THEN** the findings include pipeline, activity, and trigger runs up to the configured caps

#### Scenario: Runtime history disabled
- **WHEN** the history window is zero
- **THEN** the system skips run-history queries and records an empty history window

#### Scenario: SDK permission gap
- **WHEN** an SDK request is denied or unavailable
- **THEN** the system records the failed phase without discarding other evidence

### Requirement: Collect wkmigrate diagnostic evidence
The system SHALL record wkmigrate profiles, capability registries, in-memory translation results, and in-memory preparation results without persisting deployable migration artifacts.

#### Scenario: Supported translation path
- **WHEN** wkmigrate translates and prepares a pipeline
- **THEN** findings include the intermediate representation, tasks, generated notebook code, pipeline instructions, secret instructions with values redacted, and warnings

#### Scenario: Unsupported construct
- **WHEN** wkmigrate emits an unsupported placeholder or not-translatable record
- **THEN** findings identify the pipeline and exact evidence path

#### Scenario: Diagnostic failure
- **WHEN** translation or preparation raises an error
- **THEN** findings record the failure and continue with other pipelines

### Requirement: Validate generated code without execution
The system SHALL statically inspect generated notebook code and MUST NOT execute it.

#### Scenario: Generated Python
- **WHEN** preparation returns Python notebook code
- **THEN** findings include size and reference metrics plus a Python syntax result

#### Scenario: Invalid generated Python
- **WHEN** generated Python fails compilation
- **THEN** the report identifies the syntax message and location and classifies the pipeline as requiring validation

### Requirement: Generate an LLM code-agent implementation plan
The system SHALL generate `migration-plan.md` from the complete sanitized findings when plan generation is enabled.

#### Scenario: Automatic model selection
- **WHEN** no endpoint override is supplied
- **THEN** the planner selects the strongest available endpoint from its documented preferred open-weight list

#### Scenario: Explicit model override
- **WHEN** the user supplies a compatible endpoint name
- **THEN** the planner uses that endpoint without substituting another model

#### Scenario: Large evidence package
- **WHEN** findings exceed one prompt chunk
- **THEN** the planner processes every evidence record through chunk analyses before final synthesis

#### Scenario: Implementation-plan output
- **WHEN** model generation succeeds
- **THEN** the system writes a tool-agnostic, dependency-ordered code-agent plan and non-secret model metadata and prints their locations

#### Scenario: Implementation mechanism
- **WHEN** the plan describes implementation work
- **THEN** it does not prescribe the diagnostic collection library as the migration mechanism and allows reviewed coding-agent or engineering workflows

#### Scenario: Code-agent contract
- **WHEN** the final plan is validated
- **THEN** it contains work packages, dependencies, target artifacts, checkbox tasks, acceptance criteria, validation commands or procedures, blockers, non-goals, and an implementation handoff

#### Scenario: No schedule planning
- **WHEN** the final plan is validated
- **THEN** it contains no timeline, migration-wave, date, duration, staffing, ownership-assignment, or effort-estimate language and orders work only by implementation dependency

### Requirement: Produce detailed engineering reports
The system SHALL write HTML, Markdown, and JSON reports that expose the evidence needed to interpret the migration implementation plan.

#### Scenario: Report generation
- **WHEN** collection and optional planning complete
- **THEN** reports include inventory, constructs, per-pipeline diagnostics, generated-code evidence, migration signals, runtime evidence, errors, limitations, artifact guidance, and the implementation plan when generated

#### Scenario: Notebook completion
- **WHEN** the notebook finishes
- **THEN** it displays the HTML report and returns a JSON result containing every output location

### Requirement: Keep assessment non-mutating
The assessment workflow MUST NOT deploy or execute translated workloads, modify the source factory, create target jobs, or persist generated migration artifacts.

#### Scenario: Normal assessment
- **WHEN** the profile notebook runs
- **THEN** it performs read-only collection plus in-memory diagnostics and writes only assessment files

#### Scenario: Generated artifact evidence
- **WHEN** wkmigrate produces tasks or notebooks during preparation
- **THEN** the system stores them only inside sanitized evidence and reports rather than creating workspace resources

### Requirement: Make fixtures optional and explicit
Fixture setup and teardown SHALL remain separate from normal assessment and SHALL require exact opt-in confirmations.

#### Scenario: Normal user assessment
- **WHEN** a user runs only the profile notebook or assessment job
- **THEN** no fixture setup or teardown operation is invoked

#### Scenario: Create fixtures
- **WHEN** a maintainer supplies external Azure configuration and exact `CREATE` confirmation
- **THEN** the setup notebook creates generic, tagged supported, constrained, and unsupported fixtures without starting pipelines or triggers

#### Scenario: Missing create confirmation
- **WHEN** setup lacks exact `CREATE` confirmation
- **THEN** it fails before any Azure write

#### Scenario: Teardown fixtures
- **WHEN** a maintainer supplies exact `DELETE` confirmation for matching deterministic resources and tags
- **THEN** teardown deletes only owned fixture resources

#### Scenario: Mismatched teardown target
- **WHEN** names, resource types, ownership tags, or run IDs do not match
- **THEN** teardown refuses deletion

### Requirement: Keep public configuration environment-neutral
Tracked content SHALL contain no tenant, subscription, credential, customer, or environment-specific resource value.

#### Scenario: Public repository scan
- **WHEN** tracked files are inspected
- **THEN** environment-specific values appear only as generic placeholders

#### Scenario: Local configuration
- **WHEN** a maintainer needs tenant-specific values
- **THEN** they store them in ignored `.env`, environment variables, Databricks secrets, or runtime parameters

#### Scenario: Update-safe external configuration
- **WHEN** a user runs a notebook from a full Databricks Git Folder or local Git checkout
- **THEN** reusable profile and fixture settings resolve from a versioned schema in an external or ignored JSON file without duplicating defaults in the notebook or bundle

#### Scenario: Configuration precedence
- **WHEN** package defaults, an external config file, and explicit runtime parameters provide values
- **THEN** the system applies them in that order and ignores empty runtime overrides

#### Scenario: Fixture confirmations remain explicit
- **WHEN** an external config file is validated
- **THEN** it rejects setup and teardown confirmation values so mutating fixture operations still require per-run opt-in
