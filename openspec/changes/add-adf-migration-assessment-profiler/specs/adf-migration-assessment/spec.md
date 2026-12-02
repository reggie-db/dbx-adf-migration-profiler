# Spec Delta

## Purpose

Provide a repeatable, read-only assessment of Azure Data Factory migration readiness so teams can understand scope, supported constructs, manual work, and a phased Databricks strategy before any migration is attempted.

## ADDED Requirements

### Requirement: Profile from one explicit source
The system SHALL profile exactly one user-selected source: a read-only Azure Data Factory connection, a parsed ARM template, or an ADF Git-mode export directory.

#### Scenario: Profile a live factory
- **WHEN** the user supplies the required read-only Azure factory connection settings
- **THEN** the system inventories the factory without modifying any Azure resource

#### Scenario: Profile an ARM template
- **WHEN** the user supplies a valid exported ARM template
- **THEN** the system profiles the template without requiring Azure or Databricks deployment credentials

#### Scenario: Profile a Git-mode export
- **WHEN** the user supplies a valid directory containing exported ADF resource JSON files
- **THEN** the system profiles pipelines, datasets, linked services, triggers, and integration runtimes found in that directory

#### Scenario: Reject ambiguous input
- **WHEN** the user configures more than one profiling source or no profiling source
- **THEN** the run fails before analysis with a clear configuration error

### Requirement: Inventory migration scope
The system SHALL report counts and details for pipelines, activities, datasets, linked services, triggers, and integration runtimes, including per-pipeline referenced-resource counts.

#### Scenario: Complete inventory
- **WHEN** profiling completes successfully
- **THEN** the assessment includes factory-level counts and a per-pipeline breakdown of activities and referenced resources

### Requirement: Preserve capability evidence
The system SHALL base support classifications on the installed wkmigrate profiler and capability registries and SHALL retain the source type and evidence behind each finding.

#### Scenario: Supported construct
- **WHEN** an ADF construct is recognized as supported by the installed wkmigrate version
- **THEN** the assessment classifies it as supported and records its ADF type and assessment source

#### Scenario: Unsupported construct
- **WHEN** an ADF construct is not supported by the installed wkmigrate version
- **THEN** the assessment identifies the construct type and the pipelines or resources that require manual review

#### Scenario: Constrained support
- **WHEN** a construct is supported only for a documented subset of expressions, authentication methods, source types, sink types, or properties
- **THEN** the assessment marks it as supported with constraints and explains the relevant constraint

#### Scenario: Unresolved capability
- **WHEN** the system cannot prove a support classification from profiler output or the installed capability registry
- **THEN** it marks the finding as unknown or requires validation rather than assuming support

### Requirement: Generate a migration-readiness package
The system SHALL write a self-contained HTML summary, human-readable Markdown, and machine-readable JSON that summarize readiness without generating migration artifacts.

#### Scenario: Successful report generation
- **WHEN** profiling completes
- **THEN** the output package includes HTML, Markdown, and JSON with pipeline findings, object inventory, unsupported-type lists, limitations, and recommended next steps, and the notebook displays the HTML summary

#### Scenario: Partial profiling failure
- **WHEN** one resource cannot be read or classified but the remaining factory can be assessed
- **THEN** the system records the error, labels the assessment incomplete, and preserves the successful findings

### Requirement: Recommend an evidence-backed strategy
The system SHALL derive recommendations from the observed inventory and classifications and SHALL distinguish direct translation candidates, constrained candidates, manual redesign work, and unknowns.

#### Scenario: Select a pilot pipeline
- **WHEN** at least one pipeline has no unsupported constructs and limited dependencies
- **THEN** the report identifies suitable pilot candidates and explains the selection evidence

#### Scenario: Plan phased migration
- **WHEN** the factory includes mixed support levels
- **THEN** the report recommends a phased approach that separates straightforward candidates from manual redesign and validation work

#### Scenario: No safe recommendation
- **WHEN** evidence is incomplete or every pipeline contains unresolved constructs
- **THEN** the report recommends additional investigation instead of presenting a migration-ready conclusion

### Requirement: Enforce analysis-only assessment execution
The assessment workflow MUST NOT translate pipelines, create Databricks jobs, generate asset bundles, deploy resources, modify Azure Data Factory, or alter Databricks workspace resources.

#### Scenario: Normal profiler run
- **WHEN** a user runs the notebook or bundle job
- **THEN** only assessment files and notebook output are produced

#### Scenario: Translation configuration is supplied
- **WHEN** a user supplies a translation, deployment, or target-workspace setting
- **THEN** the system rejects or ignores it with an explicit message that migration is outside the project scope

### Requirement: Create disposable ADF assessment fixtures only by explicit opt-in
The project SHALL provide a separate sample-generation notebook that creates disposable Azure Data Factory fixtures only after the user supplies external Azure configuration and an exact confirmation value.

#### Scenario: Create assessment fixtures
- **WHEN** the user supplies a subscription, location, unique run ID, authentication configuration, and the required create confirmation
- **THEN** the notebook creates generic supported, constrained, and unsupported ADF scenarios in a dedicated resource group by default

#### Scenario: Resource-group quota is unavailable
- **WHEN** the user explicitly supplies an existing non-production test resource group
- **THEN** the notebook leaves the group unchanged and creates only the tagged fixture resources inside it

#### Scenario: Missing confirmation
- **WHEN** the create confirmation is absent or incorrect
- **THEN** the notebook fails before any Azure write request

#### Scenario: Bundle lifecycle run without explicit opt-in
- **WHEN** the fixture lifecycle job is invoked without `fixture_lifecycle_opt_in=CREATE`
- **THEN** setup fails before any Azure write request

#### Scenario: Public repository inspection
- **WHEN** tracked files are inspected
- **THEN** no tenant, subscription, account, credential, or environment-specific resource value is present

### Requirement: Identify every disposable resource with ownership metadata
The fixture generator SHALL tag every top-level resource with the project identifier, unique run ID, purpose, and expiration timestamp, and SHALL apply the same tags to a dedicated resource group when it creates one.

#### Scenario: Fixture creation completes
- **WHEN** sample resources are created
- **THEN** the resulting manifest records only non-secret identifiers and every managed top-level resource has matching ownership tags

### Requirement: Tear down only matching disposable fixtures
The project SHALL provide a separate teardown notebook that requires exact delete confirmation and verifies deterministic fixture identity, ownership tags, and run ID before deletion.

#### Scenario: Matching fixture teardown
- **WHEN** the resource group and all contained top-level resources match the expected project and run ID tags
- **THEN** the notebook deletes the dedicated resource group and its child resources

#### Scenario: Mismatched or untagged resource
- **WHEN** the resource group or any contained top-level resource is untagged, has a different run ID, or is not owned by the project
- **THEN** teardown refuses deletion and reports the mismatched resource identifiers

#### Scenario: Shared resource group
- **WHEN** unrelated top-level resources are present in the fixture resource group
- **THEN** dedicated-mode teardown refuses to delete the resource group

#### Scenario: Existing test resource group
- **WHEN** the run used an explicitly supplied existing resource group and all expected fixture names and tags match
- **THEN** teardown deletes only those fixture factories and leaves the resource group and unrelated resources unchanged

### Requirement: Avoid live Azure writes during automated validation
Normal tests and CI SHALL validate fixture planning and teardown safeguards with fakes and SHALL NOT create or delete live Azure resources.

#### Scenario: CI test run
- **WHEN** the automated test suite runs
- **THEN** all Azure calls use fake clients and no live subscription configuration is required

### Requirement: Protect credentials and sensitive configuration
The system SHALL exclude secret values, connection strings, tokens, passwords, and credential-bearing linked-service properties from logs and generated reports.

#### Scenario: Credential-bearing linked service
- **WHEN** source metadata contains a secret or connection property
- **THEN** the report retains only the non-secret service type and structural information needed for migration assessment

#### Scenario: Report review
- **WHEN** a user opens any generated HTML, Markdown, or JSON artifact
- **THEN** no authentication secret or complete connection string is present

### Requirement: Provide repeatable public instructions
The project SHALL document manual Databricks import, serverless execution, read-only Azure permissions, offline export profiling, output interpretation, local validation, and DAB deployment without customer-specific names or environment values.

#### Scenario: New user follows the manual workflow
- **WHEN** a user imports the public repository archive into Databricks and follows the documented setup
- **THEN** the user can run an assessment with their own inputs and understand where the reports are written

#### Scenario: Public content review
- **WHEN** repository documentation and examples are inspected
- **THEN** they contain only generic sample names and placeholders
