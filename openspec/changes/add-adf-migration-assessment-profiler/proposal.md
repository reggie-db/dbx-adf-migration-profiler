# Proposal

## Why

ADF migration teams need more than a compatibility count: they need a complete, sanitized evidence package and an actionable code-agent implementation plan grounded in definitions, runtime history, generated-code diagnostics, and explicit unknowns. The workflow must remain safe for public use and must not turn assessment into an accidental migration path.

## What Changes

- Add a Databricks notebook that collects one live factory, ARM template, or ADF Git export.
- Inventory complete sanitized ADF definitions and dependency relationships.
- Use the official Azure Data Factory SDK for live object inventory, integration-runtime status, and bounded run history.
- Run wkmigrate profiling, capability classification, in-memory translation, and in-memory preparation to collect intermediate representations, generated task definitions, generated notebook code, instructions, warnings, and unsupported placeholders.
- Syntax-check generated Python without executing it.
- Persist all sanitized evidence to `findings.json` before model invocation.
- Generate `migration-plan.md` with a Databricks-hosted LLM, defaulting to the strongest available preferred open-weight endpoint and allowing an explicit endpoint override.
- Produce detailed self-contained HTML, Markdown, and JSON reports that explain inventory, evidence quality, compatibility, generated-code observations, runtime evidence, risks, and next steps.
- Keep fixture creation and teardown separate, optional, explicitly confirmed, and safe for an existing non-production Azure resource group.
- Keep actual migration, deployment, cutover, and source mutation out of scope.

## Capabilities

### New Capabilities

- `adf-migration-assessment`: Collect comprehensive ADF migration evidence and generate a non-executing, LLM-backed code-agent implementation plan with optional disposable test fixtures.

### Modified Capabilities

None.

## Impact

- Public Python 3.12 repository with Databricks notebooks, DAB job resources, tests, and OpenSpec artifacts.
- Runtime dependencies on a pinned wkmigrate commit, Azure Identity, the Azure Data Factory management SDK, and the Databricks SDK.
- Model-serving usage for migration-plan generation; users can override the selected endpoint.
- Generated evidence can contain customer metadata and code, so credentials must be redacted before persistence or model invocation.
- Tenant, subscription, resource-group, account, and credential values remain external configuration in ignored `.env`, environment variables, job parameters, or Databricks secrets.
