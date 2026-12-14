# What remains in Workbench

14 December 2026 · [Roadmap](roadmap.md) · [Original review](review.md) · [Verification commands](../README.md#focused-verification)

**Recommended next PR — Phase 2, scalability and console design.** Measure history queries and list sizes before changing storage. Connect the run timeline and schedule preview to real execution data.

The current target is one trusted workstation using non-sensitive test data. The original review describes an earlier revision. Use the status below for planning. Priorities reflect impact and dependencies, with separate requirements for wider deployment.

## Already delivered

| Area | Available now | Boundary |
| --- | --- | --- |
| Runtime and access | [Ownership checks, session rotation, UTC schedule claims and cancellation](access-and-scheduling.md) | [Interrupted runs](run-recovery.md) require owner review. Four agent slots are shared by one API process. Blocking tools can delay shutdown. |
| [Phase 1 · Core reliability](core-reliability.md) | GGUF validation, browser refresh cookies, login limits, local-only policy and bounded reads | Requires real model and offline deployment checks. Mutations still finish cooperatively. |
| [Agent streams](agent-streams.md) | Bounded progress buffers, targeted stops and saved results by execution ID | Blocking tools can outlast a stop request. The first event must reach the tab for automatic lookup by ID. |
| [Chat turns](chat-turns.md) | Stable submission IDs, concurrent tab checks, partial replies and startup recovery | One active reply per conversation. A hard exit can lose text after the last checkpoint. Long conversations still rewrite JSON. |
| [Output isolation](output-isolation.md) | Execution directories, file ownership checks, links to saved runs and deletion of individual results | Earlier overwritten bytes require a backup. Ambiguous older files need operator review. |
| Workspace | [Responsive console](workspace-redesign.md), dashboard, run links, source previews and provider status | Older records without execution details remain marked unknown. |
| Six read-only connectors | [Local notes](connections.md), [Gmail](gmail.md), [Drive and Docs](drive.md), [Notion](notion.md), [Calendar](calendar.md) and [GitHub](github.md) with per-agent grants and [health checks](connector-health.md) | Scope varies by provider. Gmail covers label searches and selected threads. Live account verification remains separate. |
| Multiple sources | [Calendar and GitHub briefings](combined-briefing.md) with a [synthetic preview](briefing-preview.md) | This is the supported pair. Combining arbitrary accounts or sources needs explicit policy and coverage tests. |
| Uploaded documents | [Markdown and plain-text search](document-search.md) merged in PR #13. [PDF page citations](pdf-search.md) merged in PR #14. | Literal line matches. Image content, semantic ranking and other document formats remain outside this search. |
| [Saved run details](run-history.md) | Provider, responding models, trigger and instruction fingerprint, plus output and history warnings | A database rollback cannot undo an existing file write. |
| [Continuous integration](ci.md) | Windows and Linux backend checks, SQLite migrations, frontend build and a browser regression with synthetic data | Live provider checks, load tests, branch protection and deployment are separate. |

## Next engineering work

| Priority | Work | How to demonstrate completion |
| --- | --- | --- |
| Phase 2 · Scalability and design | Measure and optimize queries, paginate large lists, add a run timeline, source navigation, timezone-aware schedules and monitoring. | Compare latency, memory and query counts on long histories. Check keyboard navigation, focus, screen reader status, both themes, mobile widths and 200% zoom. |
| Phase 3 · Document retrieval | Add DOCX, optional OCR, semantic search, indexing and ranking. | Evaluate citations, mixed scans, stale data, permission changes and deletion against expected source locations. |
| Phase 4 · Connectors | Add read-only Slack, Jira, OneDrive, OneNote and Teams and improve existing providers. | Use scoped consent, explicit selection, revocation, bounded reads, source links and dedicated test accounts. |
| Phase 5 · Automation and release | Add reviewed actions, drafts, calendar updates and versioned workflows. Complete integration checks, benchmarks, documentation and release review. | Test exact-payload approval, stale edits and uncertain outcomes. Run backup, recovery and load exercises. |

## Before use with private data or on a shared installation

Treat these as release requirements even if the product backlog changes order.

- Verify a prepared local-only installation with outbound access blocked at the host. Check the runtime panel, model startup, notes, documents, scheduled jobs and hosted denials.
- Review short-lived access token storage and exercise throttling under realistic traffic. Extend per-agent resource restrictions to ordinary file tools. Exercise cross-account denial, revocation during work, retention, deletion and redacted logs. Review backup and restore with disposable data.
- Verify consent, scope, expiry, revocation and deep links for each hosted connector against dedicated test accounts. Complete applicable provider reviews before distribution. Exercise representative local GGUF models with synthetic questions, including missing evidence and partial results. Check factual accuracy by hand.
- Establish operating limits and recovery procedures before multiple users or API workers share a host. Test migration rollback, interruption, cancellation and restoration. A passing local suite alone cannot establish deployment readiness.

## Product options after the foundation

1. **Better retrieval.** Collect questions with expected source locations. Compare literal and ranked results. Add DOCX headings and opt-in local OCR with page anchors. Test mixed scans, tables and deletion. Add a persistent index only if repeated parsing costs justify it.
2. **More sources.** Start with read-only Slack channels or Jira projects for the briefing workflow. Consider OneNote, OneDrive, SharePoint, Teams and restricted SQL views based on demand. Require explicit selection, revocation, bounded reads and verifiable citations for each adapter.
3. **Actions with review.** Start with a local Gmail reply draft. Before any remote draft, send, comment or calendar change, show the exact account, destination and payload. Bind approval to that version, expire it on edits and reconcile uncertain provider responses before retrying.
4. **Reusable workflows.** Version agent templates and compare outcomes against fixtures. Expand approved source combinations individually. Consider background sync or extensions only after access and deletion tests cover the full lifecycle.
