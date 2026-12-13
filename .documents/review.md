# Workbench engineering review

13 December 2026 · Baseline `3bddbd7` · [Backend map](backend.md) · [Console map](frontend.md) · [Design and connector plan](roadmap.md)

**Historical baseline.** This report describes the original review. See [access and scheduling](access-and-scheduling.md) and [workspace redesign](workspace-redesign.md) for changes since that review, upgrade instructions and outstanding limitations.

## Decision

**Keep the first deployment to one trusted workstation and use non-sensitive data.** The product already connects a useful workflow from local model installation through agent execution to downloadable results. The next milestone should make one run reproducible, attributable to its operator and safe to repeat. Defer access to real mailboxes, unattended external writes and shared installations until the release criteria below pass.

The main architectural choice is sound for a workstation. Keep FastAPI, SQLite and the current model supervisor while measuring real demand. Fix ownership, job dispatch and history before adding API workers. A second process today would bring its own scheduler, thread registry, download progress and notification subscriptions.

## What exists today

| Product promise | Evidence from code | Practical conclusion |
| --- | --- | --- |
| Local model workbench | GGUF upload and download, native llama.cpp supervisor, local OpenAI-compatible adapter, chat and agent flows | Local inference is available. Network tools, Hugging Face and optional Gemini calls are separate network paths |
| Autonomous work | Manual execution, stream events, polling scheduler, tools, actions and output records | A manual run is the most reliable demonstration. Scheduled work needs durable occurrence tracking |
| Knowledge | File storage, agent attachments, multi-format extraction tools | The upload flow does not chunk, embed or retrieve vectors. A link alone does not supply document text to a prompt |
| Governance | User records, password hashing, bearer access, refresh rotation, settings, tool filtering | Shared deployments need an explicit authorization model, enforceable settings and auditable access boundaries |
| Integrations | The runtime exposes 15 registered tools, including web and generic HTTP actions | There is no per-user connector account, grant lifecycle, sync engine or approval flow. A generic HTTP call cannot substitute for these |
| Operator experience | Next.js workspace shell, model controls, streamed steps, history, previews and notifications | Keep the existing navigation and component vocabulary. Prioritize trustworthy states and a coherent run history |

## Changes in this PR

| Area | Behavior after the change | Remaining limit |
| --- | --- | --- |
| Service boundaries | PowerShell entry points bind Next.js and FastAPI to loopback by default. The standalone backend launcher retains an explicit host option | These defaults control incoming connections. They do not restrict outbound traffic or replace authorization |
| Lifecycle | FastAPI initializes tables before starting the scheduler. Shutdown signals the scheduler and waits up to five seconds. Manual execution works when scheduling is paused | Pausing dispatch does not terminate in-flight tasks. Coordination remains process-local |
| Run outcomes | One execution ID links the run response, opening and terminal stream events, action and associated files. Failed calls, empty answers, cancellation, timeout and tool exhaustion no longer produce a second success event or automatic failure document | Cancellation is cooperative. A tool may already have written a file. A completed response still needs separate checks for factual quality |
| Provider selection | An agent keeps its original local or Gemini provider through the run | Local model selection can still fall back to a different loaded model. Direct chat has a separate provider path |
| Agent reads | Empty owner-filtered lists stay empty. Reading an agent leaves active runtime rows intact | Identity and object-level access still need consistent enforcement across all entry points |
| Files | Shared path checks for reads and generated documents. Output APIs resolve physical files only under Outputs. File generation respects subfolders. Run finalization reuses matching output records and skips source reads | Older records pointing elsewhere may lose physical preview or download access. Stored text previews may remain. Existing duplicates are left in place. File and database changes are separate operations |
| Verification | Isolated agent and scheduler tests plus generated document fixtures. The agent stream client handles the end marker once and distinguishes comments from payload text | Browser automation, load testing and a live model run remain outstanding |

## Release blockers

P0 gates shared or connected use. P1 covers reliability and maintainability for regular operators. P2 work should follow measurements. These priorities reflect impact and dependency order. This review covers source and local checks. It is not a penetration test, capacity benchmark or compliance certification.

### P0 · Make ownership and access enforceable

- **Evidence.** The browser session gate, bearer handling and feature-level authorization are inconsistent. Chat models ownership explicitly. Documents, history, outputs, notifications and system configuration need an equally clear sharing model. There is no role model that supports the advertised administrator and operator distinction.
- **Change.** Define private-by-default resources with explicit sharing, then enforce access on reads, writes, streams, background jobs and files. Separate system administration from normal use. Derive ownership from the authenticated principal. Scope notifications to the same principal. Document how existing shared data gets an owner during migration.
- **Acceptance.** Build a permission matrix for signed-out, owner, second user and administrator. Test list, detail, modification, execution, stream, export and deletion. A rejected request changes no records, emits no data and starts no worker. Use [OWASP authorization guidance](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html) as a review checklist.

### P0 · Control what leaves the installation

- **Evidence.** The interface contains fixed isolation indicators. Inference can use Gemini, model downloads use external services, and network-enabled tools can send requests. The testing preference has multiple persisted representations. Neither loopback binding nor the selected model establishes total network usage.
- **Change.** Define one server-owned effective policy for providers, external destinations, downloads and tools. Keep an explicit local-only mode. Check policy before every external action, fail closed if it is unavailable, show the decision in the UI and verify with deployment-level network restrictions. Build an installation-specific secret lifecycle, protect browser sessions, make refresh rotation atomic and minimize retained prompts, arguments, tokens and tool results.
- **Acceptance.** In a local-only test, instrument provider and transport boundaries. External requests must be denied even when initiated by a schedule. A policy change cannot silently switch a running job to a cloud provider. Test concurrent refresh, logout, credential rotation and redaction in logs and exports.

### P0 · Give each scheduled occurrence one durable identity

- **Evidence.** [get_due_agents](../backend/app/runtime/agent_runtime.py) uses the default 100-agent list and calls [is_agent_due](../backend/app/runtime/schedule_parser.py) without a previous run. The builder labels times UTC while the poller uses host-local time. The month rule approximates 30 days. At a fixed clock, both `Once on 2026-12-10 at 09:00` and `Every 1 day at 09:00` returned true at 09:00 and 09:01 with the current call pattern. This confirms repeated eligibility, not a measured duplicate external action.
- **Change.** Persist structured schedule, timezone, next occurrence and a consumed marker for one-time schedules. Claim each occurrence transactionally with a unique `(schedule_id, scheduled_for_utc)` key. A run must carry this identity through worker restart. Advance the schedule independently from retries. Make missed-run and daylight-saving policies explicit. Separate manual runs from scheduled occurrence history.
- **Acceptance.** A fake clock, two competing dispatchers and restart tests produce one claim per occurrence. Cover a short job, a long job, month end, a changed schedule, a paused scheduler, daylight-saving transitions and a due agent outside the first 100 rows. Require a separate idempotency decision for external writes.

## Correctness and resilience

| Priority and area | Evidence and consequence | Next change and test |
| --- | --- | --- |
| P1 · Execution control | The [runtime controller](../backend/app/features/runtime/controller.py) has per-agent start and stop operations that update rows. Real dispatch lives in the [agent controller](../backend/app/features/agents/controller.py). Sync, streamed and scheduled paths have different thread tracking. Cleanup is scoped to an agent | Route them through one execution service. Use a run ID, state transitions, heartbeat, cancellation token and lease. Confirm stopping one run cannot clear a second. Reconcile expired leases after a crash |
| P1 · Model identity | An unknown model reference can select the first record. The agent adapter can choose an available local model and chat can replace the supervised process | Reject unknown IDs. Record exact active model identity and provider with the run. Queue or reject a conflicting model switch. Test two simultaneous model requests and unavailable weights |
| P1 · Inputs and output integrity | Document upload stores a file and metadata. The runtime looks for absent content fields. Read tools operate on workspace files. A completed run may lack a saved action if persistence fails | Define per-agent document grants, bounded extraction and citations. Add immutable per-run artifact paths, database uniqueness and an explicit persistence failure state. Simulate disk errors and repeated filenames. Verify deletion never removes a source or another run's output |
| P1 · Chat history | [Chat](../backend/app/features/chat/controller.py) rewrites a JSON history, suppresses a matching last user turn in one path and saves partial text on some disconnects | Assign a client turn ID, store ordered message rows and serialize writes per conversation. Test repeated identical prompts, two tabs, retry after a lost response and cancellation before the first token |
| P1 · Model ingestion | Metadata parsing can fall back to a filename. Download progress is held in memory. A registered file can still be unusable | Stage, validate format and integrity, then publish atomically. Enforce storage budgets. Test interrupted upload, invalid header, restart, same-name collision and insufficient disk space |

## Scalability and operations

1. **Bound execution first (P1).** The scheduler creates daemon threads and the stream controller uses an unbounded queue. Setting a concurrency or retry count currently gives no admission guarantee. Add a bounded pool, per-agent and global capacity, backpressure, deadlines for blocking calls and a limited retry policy only for safe operations. Record queue depth, wait time, active workers, time to first token, tool latency, cancellations and dropped events.
2. **Reduce database work (P1).** [Agent relationships](../backend/database/models/agent.py) eagerly load action and output histories. Listing conversations reads message arrays to compute summaries. Agent polling can therefore load more data as history grows. Query projections for lists, page history, batch status reads and index measured query patterns. Measure SQLite lock waits before considering PostgreSQL.
3. **Make streaming recoverable (P1).** A process owns its notification queues and each browser has several independent polling loops. Add event sequence numbers, a resume cursor, bounded buffers and a persisted snapshot after reconnect. Consolidate status reads and pause unnecessary polling in hidden tabs.
4. **Scale beyond one machine only with evidence (P2).** Separate scheduler leadership and model ownership from API replication first. Move to a shared job store, shared events and shared artifact storage when concurrent usage, recovery needs or measured contention warrant them.

Proposed experiment, with synthetic data and stub inference first. Compare 1, 5 and 20 simultaneous sessions against 10, 100 and 1,000 agents. Repeat with slow readers, provider timeouts and long histories. Measure p50 and p95 latency, peak memory, thread count, database waits and duplicate or missing runs. Require bounded queues, no lost terminal outcomes, no duplicate occurrence claims and recovery after disconnect. Establish hardware-specific latency budgets from measurements. Repeat separately with a named GGUF, context size, CPU and GPU configuration.

## Code quality and delivery

- **Separate concerns.** The agent console spans about 1,900 lines. The runtime and tool registry each exceed 1,100. Extract a run service, provider adapter, typed event model and artifact writer behind tests. Split console configuration, event handling and history into components with one stream reducer.
- **Use one contract.** The builder says 19 tools, the active registry has 15 and an older standalone test expects 20. Serve a versioned catalog, validate names and arguments on save and dispatch, and generate client types from schemas. Keep stream examples as fixtures. Fail CI on mismatches.
- **Own schema history.** [Backend ignore rules](../backend/.gitignore) exclude revisions and Git contains only a placeholder. Reconcile deployed schemas, establish and track a reviewed Alembic baseline, then test fresh installs and upgrades from a populated copy. Avoid blindly stamping existing databases. Replace naive UTC helpers consistently.
- **Create a repeatable gate.** Run isolated backend tests, type checks, lint, production build and browser smoke tests on PRs. Separate provider and GPU integration tests. Keep tool scripts that write real files or contact external services out of the default fast suite. Require green lint after addressing the existing effect and dependency issues.

## Verification record

The baseline is the Git revision above. Checks used Windows, Python 3.12.14, Node 24.14.1 and Next.js 16.3.4. Missing Python packages were installed at the versions in `backend/uv.lock`. Tests used disposable data and synthetic credentials. The older multi-format suite now generates its own samples. It exposed a single-column CSV parsing issue, addressed by limiting delimiter detection to common separators. Other delimiters can be passed explicitly.

| Check | Result |
| --- | --- |
| API in a disposable backend copy | Created tables, seeded a synthetic password, checked startup, login, current profile, 67 OpenAPI paths and scheduler shutdown |
| Backend outcomes and model CLI | All 18 unittest cases passed in a disposable backend copy. Tests cover outcomes, execution IDs, isolation, writer formats, provider selection, owner filtering and scheduler lifecycle |
| Additional backend scripts | Five passed with disposable SQLite and files. Ran file tools, agent output sync, multi-format tools, table sync and system notification suites. Two scripts probed the unavailable local model server before using deterministic model callbacks |
| Agent SSE client | A Node fixture fed success and error frames one byte at a time. Both preserved the execution ID and called completion once. A payload containing the heartbeat text remained intact |
| Frontend TypeScript and production build | Passed `tsc --noEmit --incremental false` and `npm.cmd run build` |
| ESLint | Baseline 7 errors and 17 warnings. Branch 7 errors and 16 warnings. Errors are `react-hooks/set-state-in-effect` in agent console, documents, models, outputs, theme toggle and notification context. Remaining warnings concern unused variables and hook dependencies |
| Launcher syntax | PowerShell parsed all four changed launchers without errors. They were not started against the operator's database |

The [quickstart](../README.md) lists repeatable commands. No live Gemini request, real GGUF inference, external connector, browser accessibility pass, load benchmark or independent security assessment was performed. UI observations come from source review. Proposed tests and acceptance targets above are future work.
