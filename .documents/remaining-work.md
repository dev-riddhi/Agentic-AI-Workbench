# What remains in Workbench

14 December 2026 · [Roadmap](roadmap.md) · [Original review](review.md) · [Verification commands](../README.md#focused-verification)

**Recommended next PR — make saved runs trustworthy.** Record the actual provider, model and trigger for each run. Show when the answer was produced but the run or an output could not be saved. This helps every agent and connector, and gives recovery work a reliable record to build on.

The current target is one trusted workstation using non-sensitive test data. The original review describes an earlier revision. Use the status below for planning. Priorities reflect impact and dependencies, with separate requirements for wider deployment.

## Already delivered

| Area | Available now | Boundary |
| --- | --- | --- |
| Runtime and access | [Ownership checks, session rotation, UTC schedule claims and cancellation](access-and-scheduling.md) | A durable claim can still be left without a terminal run after interruption. |
| Workspace | [Responsive console](workspace-redesign.md), dashboard, run links, source previews and provider status | Current settings alone cannot identify the model behind an old answer. |
| Six read-only connectors | [Local notes](connections.md), [Gmail](gmail.md), [Drive and Docs](drive.md), [Notion](notion.md), [Calendar](calendar.md) and [GitHub](github.md) with per-agent grants and [health checks](connector-health.md) | Scope varies by provider. Gmail covers label searches and selected threads. Live account verification remains separate. |
| Multiple sources | [Calendar and GitHub briefings](combined-briefing.md) with a [synthetic preview](briefing-preview.md) | This is the supported pair. Combining arbitrary accounts or sources needs explicit policy and coverage tests. |
| Uploaded documents | [Markdown and plain-text search](document-search.md) merged in PR #13. This change adds [PDF page citations](pdf-search.md). | Literal line matches. Image content, semantic ranking and other document formats remain outside this search. |

## Next engineering work

| Priority | Work | How to demonstrate completion |
| --- | --- | --- |
| 1 · Run history and correctness | Extend [saved actions](../backend/database/models/agent_action.py) and [execution](../backend/app/runtime/agent_runtime.py) with the actual provider and model, trigger and instruction revision. Surface persistence failures. | Change the configured model after a run. History still identifies the original model. Older records show unknown. Test manual, scheduled, failed and cancelled runs, provider fallback and simulated storage failure. Never show a saved artifact that failed to persist. |
| 2 · Automated checks | Put the isolated backend suite, registry checks, frontend lint, type checking, production build and a browser smoke test in CI. | A clean checkout can verify a PR with synthetic fixtures and no live credentials. Run PDF worker checks on Windows and Linux. Report each failing stage separately. |
| 3 · Recovery and scale | Reconcile [schedule claims](../backend/app/runtime/schedule_dispatch.py) with terminal actions. Add worker capacity limits, cancellation deadlines and bounded event buffers. | Interrupt a worker after claiming a run. Show the interruption after restart. Two dispatchers cannot repeat the occurrence. Under load, queue or reject excess work and record wait time. Only retry safe, transient reads with limits. |
| 4 · Chat, files and code quality | Give [chat](../backend/app/features/chat/controller.py) turns stable IDs. Isolate output paths by execution. Validate model files before activation. Separate persistence and dispatch from the runtime loop as these paths gain tests. | Exercise two tabs, repeated prompts, interrupted streams, duplicate filenames, invalid model files and low disk space. Verify recovery without lost turns or overwritten outputs. |
| 5 · Design and performance | Add a run timeline, interruption and recovery states, source-to-agent navigation and a timezone-aware schedule preview. Measure list and history queries before changing storage. | Check keyboard navigation, focus return, screen-reader status, 200% zoom, both themes and narrow screens. Measure long histories, concurrent runs, memory, latency and database waits. Page large lists on the server. |

## Before use with private data or on a shared installation

Treat these as release requirements even if the product backlog changes order.

- Enforce local-only or connected operation at the server and worker. Cover model downloads, tools, inference and providers. Verify a local-only installation with outbound access blocked. Show the effective policy in the console.
- Harden browser sessions and authentication throttling. Extend per-agent resource restrictions to ordinary file tools. Exercise cross-account denial, revocation during work, retention, deletion and redacted logs. Review backup and restore with disposable data.
- Verify consent, scope, expiry, revocation and deep links for each hosted connector against dedicated test accounts. Complete applicable provider reviews before distribution. Exercise representative local GGUF models with synthetic questions, including missing evidence and partial results. Check factual accuracy by hand.
- Establish operating limits and recovery procedures before multiple users or API workers share a host. Test migration rollback, interruption, cancellation and restoration. A passing local suite alone cannot establish deployment readiness.

## Product options after the foundation

1. **Better retrieval.** Collect questions with expected source locations. Compare literal and ranked results. Add DOCX headings and opt-in local OCR with page anchors. Test mixed scans, tables and deletion. Add a persistent index only if repeated parsing costs justify it.
2. **More sources.** Start with read-only Slack channels or Jira projects for the briefing workflow. Consider OneNote, OneDrive, SharePoint, Teams and restricted SQL views based on demand. Require explicit selection, revocation, bounded reads and verifiable citations for each adapter.
3. **Actions with review.** Start with a local Gmail reply draft. Before any remote draft, send, comment or calendar change, show the exact account, destination and payload. Bind approval to that version, expire it on edits and reconcile uncertain provider responses before retrying.
4. **Reusable workflows.** Version agent templates and compare outcomes against fixtures. Expand approved source combinations individually. Consider background sync or extensions only after access and deletion tests cover the full lifecycle.
