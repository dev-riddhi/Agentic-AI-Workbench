# Workbench release review

15 December 2026 · [Remaining work](remaining-work.md) · [Automation guide](reviewed-automation.md) · [Continuous integration](ci.md)

**Recommendation** — Review for the existing single-workstation pilot using disposable data. Leave Calendar editing unconfigured outside a dedicated test environment. Wider deployment needs the checks below. No production tenant, user mailbox or real calendar was used in these exercises.

## Repeatable verification

Use a clean checkout and [locked environment](../README.md#focused-verification). The [automation suite](../backend/test/test_automation.py) checks migration reversal, draft rendering, recipient and header validation, scheduled preparation, owner isolation, stale workflow edits, expiry, rejection, deletion, duplicate claims, editor consent, revoked access, competing decisions, conditional writes, interrupted dispatch and a lost response. The [browser regression](../backend/test/browser_connections.py) uses a disposable database, a production build and provider doubles.

From `backend` run the following with no live provider configuration.

```powershell
uv sync --locked
uv run --no-sync python -m unittest test.test_automation
uv run --no-sync python -m test.benchmark_automation
```

The [queue benchmark](../backend/test/benchmark_automation.py) uses a new temporary SQLite database with 10,000 synthetic requests, including 1,000 pending and 9,000 rejected. Four threads issue 100 alternating queue and history reads, ten records per page. The fixture uses about 1,000 characters per draft. Measurements include opening a session, querying and constructing response objects. They exclude HTTP, JSON serialization, model inference and provider calls.

| Local Windows run | Median page read | 95th percentile |
| --- | ---: | ---: |
| Queue index only | 51.16 ms | 148.63 ms |
| Queue and ordered owner history indexes | 4.79 ms | 7.39 ms |

Each row represents one short trial. The benchmark checks row counts and pagination, then closes the engine, takes a SQLite backup and restores a separate copy. Both trials passed integrity checks, foreign key checks and comparison of all 10,000 request rows. This is a database exercise. It leaves uploads, output files, encryption keys and sustained mixed workloads for separate validation. See also [workspace scaling](scalability-redesign.md) and [retrieval evaluation](document-retrieval.md).

## Upgrade and recovery

1. Stop the API, scheduled execution and browser sessions. Resolve uncertain provider operations first. Follow the [upgrade checklist](access-and-scheduling.md#upgrade-checklist). Back up the database, uploads, model configuration and outputs consistently. Protect secrets and encryption keys separately.
2. Update both applications. Startup applies [reviewed_actions](../backend/alembic/revisions/reviewed_actions.py) after `workspace_pages`. The new tables start empty. No existing agent receives additional permissions. Verify saved runs and connector status before enabling a workflow.
3. Smoke-test a local template, reject a request and download one approved synthetic draft. Confirm that a changed version replaces pending drafts and that no email leaves Workbench.
4. For rollback, stop the API first and restore a matched application and data backup. A schema downgrade to `workspace_pages` drops workflow versions, the decision log and local editor credentials. Revoke provider consent separately. Downgrading or restoring cannot undo an external change.
5. Before starting from a restored backup, isolate networking and keep the editor disabled. A restored snapshot can predate an approval or a remote write. Compare pending and uncertain requests against the provider and preserved audit records. Reject obsolete requests and review schedules before reconnecting. A saved dispatch marker recovers as uncertain and never triggers an automatic retry.

## Outstanding release checks

- Use a dedicated Google test project and a disposable calendar. Verify the scope prompt and account identity, cancel once, change one eligible event, edit it from a second client, withdraw consent and verify rejection. Compare title, time and guest data with the original. Review editor disconnect, refresh and revocation. Remove the app grant and test event afterward. Record only redacted outcomes.
- Run the [other provider checklist](work-connectors.md#dedicated-account-checklist) with dedicated accounts. Validate live callbacks, organization policies and source destinations.
- Exercise a full workstation restore in an isolated environment with matching files, permissions and keys. Check model startup, offline operation under host network restrictions and run recovery. Confirm that restored credentials and schedules cannot repeat an external change.
- Evaluate representative GGUF models, long documents, accessibility with assistive technology and sustained mixed read, write and scheduler load. Review data retention, ordinary tool access, authentication and provider requirements before using sensitive data.
