# Proposal

## Why

Teams evaluating an Azure Data Factory migration need a repeatable way to inventory the factory, identify what wkmigrate can and cannot translate, and plan a phased Databricks migration before any workload is changed. The project should make that assessment easy to run from Databricks while preventing profiling from becoming an accidental migration or deployment path.

## What Changes

- Add a public Databricks notebook workflow that profiles an Azure Data Factory by using wkmigrate's profiling interfaces against either a read-only factory connection or exported definitions.
- Produce a sanitized migration-readiness package containing object counts, supported and unsupported construct inventories, pipeline complexity summaries, dataset-to-linked-service mappings, integration-runtime observations, and recommended next steps.
- Classify findings as directly supported, supported with constraints, manual redesign required, or unknown/requires validation, while preserving the underlying wkmigrate evidence.
- Provide manual ZIP import instructions and a Databricks Asset Bundle job configuration comparable to the existing metadata-generator project.
- Enforce an analysis-only boundary: the project must not call translation, job creation, asset-bundle generation, deployment, or source-mutation APIs.
- Add separate, explicitly confirmed notebooks that create and tear down disposable Azure Data Factory test fixtures for supported, constrained, and unsupported assessment scenarios.
- Tag every fixture resource with project ownership, a unique run ID, purpose, and expiration metadata; teardown must refuse untagged, mismatched, or shared resources.
- Document how to interpret the assessment and use it to choose a pilot pipeline, validation plan, and phased migration strategy.

## Capabilities

### New Capabilities

- `adf-migration-assessment`: Profile ADF definitions and generate a read-only, evidence-backed migration-readiness assessment without creating migrated artifacts or modifying source and target systems.

### Modified Capabilities

None.

## Impact

- New public repository structure modeled on `dbx-metadata-generator`: a serverless Databricks notebook, small Python helper modules, tests, DAB resources, CI, and user instructions.
- Runtime dependency on wkmigrate's profiler and capability registries; the project will not reimplement or fork its translation logic.
- Inputs may include Azure Data Factory metadata and exported JSON. Outputs must exclude credentials and redact sensitive linked-service properties.
- No production Databricks jobs, pipelines, bundles, or Azure Data Factory resources are created or changed by the profiler. Optional fixture notebooks operate only in a dedicated, tagged resource group after explicit confirmation.
- Subscription, tenant, account, resource-group, and credential values remain external configuration and are never committed to the public repository.
