# What remains in Workbench

15 December 2026 · [Roadmap](roadmap.md) · [Original review](review.md) · [Verification commands](../README.md#focused-verification)

**The five implementation phases are covered.** The next milestone is [release validation](release-checks.md) with dedicated provider accounts and a disposable workstation. Keep the optional Calendar editor unconfigured until its live tests are authorized.

The current target is one trusted workstation using non-sensitive test data. The original review describes an earlier revision. Use the status below for planning. Priorities reflect impact and dependencies, with separate requirements for wider deployment.

## Already delivered

| Area | Available now | Boundary |
| --- | --- | --- |
| [Public project site](public-site.md) | Static homepage, demo, contact and setup guides with a separate Pages workflow | Confirm the live deployment and submit its sitemap after enabling Pages. Account services remain local. |
| [Team workspaces](team-workspaces.md) | Owner transfer, in-app invitations, shared manual agents, granular permissions and activity | Application-level separation on one trusted installation. Team runs use one local inference without tools. |
| [Demo workspace](demo-workspace.md) | Try a sample agent, verify citations and review a draft without signing in | Fictional records and fixed output. No model, connector access or saved actions. |
| [Account access](account-access.md) | Shared sign-in, first administrator setup, member invitations, recovery and session revocation | Code delivery is manual. Host access is privileged. Hosted tenant isolation, email verification, SSO and stronger factors remain open. |
| Runtime and access | [Ownership checks, session rotation, UTC schedule claims and cancellation](access-and-scheduling.md) | [Interrupted runs](run-recovery.md) require owner review. Four agent slots are shared by one API process. Blocking tools can delay shutdown. |
| [Phase 1 · Core reliability](core-reliability.md) | GGUF validation, browser refresh cookies, login limits, local-only policy and bounded reads | Requires real model and offline deployment checks. Mutations still finish cooperatively. |
| [Phase 2 · Scalability and console design](scalability-redesign.md) | Indexed history, paged lists, live status, tool timeline, source navigation and time zone previews | UTC schedules remain fixed. Workstation benchmarks and browser checks leave sustained load and screen reader listening tests open. |
| [Agent streams](agent-streams.md) | Bounded progress buffers, targeted stops and saved results by execution ID | Blocking tools can outlast a stop request. The first event must reach the tab for automatic lookup by ID. |
| [Chat turns](chat-turns.md) | Stable submission IDs, concurrent tab checks, partial replies and startup recovery | One active reply per conversation. A hard exit can lose text after the last checkpoint. Long conversations still rewrite JSON. |
| [Output isolation](output-isolation.md) | Execution directories, file ownership checks, links to saved runs and deletion of individual results | Earlier overwritten bytes require a backup. Ambiguous older files need operator review. |
| Workspace | [Responsive console](workspace-redesign.md), dashboard, run links, source previews and provider status | Older records without execution details remain marked unknown. |
| First six read-only connectors | [Local notes](connections.md), [Gmail](gmail.md), [Drive and Docs](drive.md), [Notion](notion.md), [Calendar](calendar.md) and [GitHub](github.md) with per-agent grants and [health checks](connector-health.md) | Scope varies by provider. Gmail covers label searches and selected threads. Live account verification remains separate. |
| Multiple sources | [Calendar and GitHub briefings](combined-briefing.md) with a [synthetic preview](briefing-preview.md) | This is the supported pair. Combining arbitrary accounts or sources needs explicit policy and coverage tests. |
| [Phase 3 · Document retrieval](document-retrieval.md) | [Revision-checked uploads](document-search.md), [PDF citations](pdf-search.md), DOCX paragraphs and tables, indexed ranking, optional local semantic search and OCR | English OCR covers pages without a text layer. Semantic search needs a prepared local model. Evaluate against representative documents before deployment. |
| [Phase 4 · Read-only connectors](work-connectors.md) | Slack, Jira Cloud, OneDrive, OneNote and Teams with source review, agent grants, checks and citations. Local-only mode pauses all hosted pickers. | Synthetic accounts only. Verify each provider with a dedicated test account before wider use. |
| [Phase 5 · Reviewed automation](reviewed-automation.md) | Local email drafts, immutable workflow versions, optional owner-approved Calendar title changes, decision history and [release exercises](release-checks.md) | No email send or remote draft action. Live Calendar consent, model evaluation and a complete workstation restore still need verification. |
| [Saved run details](run-history.md) | Provider, responding models, trigger and instruction fingerprint, plus output and history warnings | A database rollback cannot undo an existing file write. |
| [Continuous integration](ci.md) | Windows and Linux backend checks, SQLite migrations, frontend build and a browser regression with synthetic data | Live provider checks, load tests, branch protection and deployment are separate. |

## Next engineering work

| Priority | Work | How to demonstrate completion |
| --- | --- | --- |
| Phase 4 · Live verification | Run the [provider checklist](work-connectors.md#dedicated-account-checklist) with dedicated test tenants. | Record consent, expiry, access changes, citations and disconnect results without private data. |
| Phase 5 · Release validation | Exercise a disposable Calendar editor account and a complete restore. | Verify stale edits and lost responses with synthetic events. Exercise local models, offline controls and sustained workload on the target host. |

## Future onboarding work

Before sharing connectors or scheduled agents with a team, define how credentials are delegated, who owns saved outputs and what happens to running jobs on departure. Evaluate stronger authentication, invitation privacy and independent audit retention.

## Before use with private data or on a shared installation

Treat these as release requirements even if the product backlog changes order.

- Verify a prepared local-only installation with outbound access blocked at the host. Check the runtime panel, model startup, notes, documents, scheduled jobs and hosted denials.
- Review browser session recovery, password screening and additional authentication factors. Exercise throttling under realistic traffic. Extend per-agent resource restrictions to ordinary file tools. Exercise cross-account denial, revocation during work, retention, deletion and redacted logs. Review backup and restore with disposable data.
- Verify consent, scope, expiry, revocation and deep links for each hosted connector against dedicated test accounts. Complete applicable provider reviews before distribution. Exercise representative local GGUF models with synthetic questions, including missing evidence and partial results. Check factual accuracy by hand.
- Establish operating limits and recovery procedures before multiple users or API workers share a host. Test migration rollback, interruption, cancellation and restoration. A passing local suite alone cannot establish deployment readiness.

## Product options after the foundation

1. **Retrieval evaluation.** Expand labeled questions across noisy scans, mixed layouts, languages and source changes. Measure citation quality with local agents. Consider a persistent index only if repeated parsing costs justify it.
2. **More sources.** Evaluate Slack or Jira in a multi-source briefing. Consider SharePoint libraries and restricted SQL views based on demand. Require explicit selection, revocation, bounded reads and verifiable citations for each adapter.
3. **Additional reviewed actions.** Consider provider-side reply drafts, tasks and comments separately. Require independent scopes, explicit destination review, short expiry and reconciliation for each.
4. **Reusable workflows.** Expand versioned draft workflows to multi-step agent templates and compare outcomes against fixtures. Expand approved source combinations individually. Consider background sync or extensions only after access and deletion tests cover the full lifecycle.
