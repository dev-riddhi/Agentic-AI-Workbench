# Product design and connector roadmap

[Remaining work](remaining-work.md) · [Initial review](review.md) · [Backend](backend.md) · [Frontend](frontend.md)

See [access and scheduling](access-and-scheduling.md), the [workspace redesign](workspace-redesign.md), [local notes](connections.md), the [Gmail pilot](gmail.md), [Drive and Docs](drive.md), [Notion](notion.md), [connector health](connector-health.md), [Google Calendar](calendar.md), [GitHub](github.md), [combined briefings](combined-briefing.md), [briefing previews](briefing-preview.md), [document search](document-search.md) and [PDF citations](pdf-search.md) for implementation status.

## Product direction

An operator should be able to answer four questions about any result. Which instructions ran? Which records did the agent read? Where did the data go? What did the agent change? Make those answers visible in the console and store them with the run.

An initial workflow could be **prepare a shift handover**. Select approved notes, extract outstanding issues, generate a cited Markdown summary, then review it in Outputs. In a connected installation, optionally include specific Gmail threads. A later step could propose a reply. Sending needs its own approval and audit entry. This workflow exercises local inference, source access, scheduling, evidence and human review without requiring every integration at once.

### Deployment choices

[Phase 1](core-reliability.md) implements the runtime policies below. Host-level offline validation remains a release check.

| Mode | Allowed operations | Evidence in the UI |
| --- | --- | --- |
| Local only | Local models, approved files and notes. Block external inference, network tools, hosted connectors and remote model downloads at runtime | Display the active server policy, its last successful check and the local model. Show unknown if policy cannot be verified |
| Connected | Explicitly allowed services, accounts and actions. Local inference can still be required for connected content | Display provider, service, account and scope before dispatch. Report each external action in the timeline |

Apply policy at the API and worker boundary. Back local-only deployments with network controls and a build process that can use local packages, fonts and models. Test with outbound traffic blocked. Treat inference choice, source access and permission to publish as three independent decisions.

## Design changes in delivery order

### 1. Make status trustworthy

- The workspace reports the configured provider and runtime health. [Run history](run-history.md) preserves the provider route, responding model changes, trigger and instruction revision. [Recovery](run-recovery.md) holds interrupted work for the owner to review. [Stream recovery](agent-streams.md) links disconnected clients to the saved result by execution ID.
- In Documents, use `Stored`, `Extracting`, `Searchable` and `Failed` only as corresponding operations become real. Filename, measured size and upload time are visible. Attachment and search grant links are available. Next add a file preview. Explain whether a file can be read automatically.
- The builder filters known tools by the server registry. Group by read, write and external action. Mark account requirements and unavailable tools. The builder previews up to three occurrences in a selected time zone. Concurrency and retries are disabled and marked as planned.
- Use the existing zinc surfaces and Geist typography. Reserve cyan for primary actions, emerald for confirmed success, amber for attention and red for destructive actions or failure. Give each state a text label and icon. Remove persistent animation from idle states.

### 2. Center the workflow on runs

Proposed desktop layout, using example data only.

```text
Agents / Shift handover           Local model · Scheduler paused      Run manually
--------------------------------------------------------------------------------
Runs                    Selected run · 09:02                       Sources (3)
09:02  Needs approval   09:02  Loaded instructions v4               Shift note 14
08:00  Completed        09:02  Read 3 approved notes                Shift note 15
07:00  Failed           09:03  Created handover.md                  Shift note 16
                        09:03  Waiting for review
                        [Review proposed action]                    Outputs (1)
                        [Cancel run]                                handover.md
```

- Agents should show last outcome, next run, owner and model. Make Open the default navigation action. Put infrequent destructive actions in a menu with a descriptive confirmation.
- Give each run a stable URL. Use one timeline for pending, active, interrupted and terminal events. Show source references and artifact previews beside it. Keep raw logs collapsed and redact sensitive fields.
- Separate work that needs attention from recent history. A failed provider call should explain recovery. An ambiguous external delivery should offer reconciliation before retry. Onboarding should lead from model setup to a manual run and a visible artifact.
- At phone width replace the persistent sidebar with an accessible menu. Stack the run list, timeline and detail views. Keep stop and review actions reachable. Test at 360, 768 and 1440 pixels, both themes, keyboard-only navigation, 200% zoom and reduced motion. Check focus return after dialogs, screen reader status messages and long names.

### 3. Extend the Connections workspace

[Local notes](connections.md) implements the first provider. It supports host-approved folders, explicit file selection, title or text access, on-demand health checks and revision-checked sources. The [Gmail pilot](gmail.md) adds Google consent and single-thread reads. [Drive and Docs](drive.md) adds version-checked document reads and explicit folder selections. [Notion](notion.md) adds individual page and database row grants with block links. The following requirements also cover future hosted providers.

List provider, account, owner, granted operations, permitted collections, last successful sync, health and dependent agents. Include test connection, reconnect, narrow access and disconnect. Before revocation show affected schedules, then disable access immediately. Make cached-data deletion a visible operation with completion status. Keep credentials out of the browser, prompts, exports and logs.

## Connector architecture

A connection binds a user to one account or local source. A grant authorizes an agent to perform a subset of actions on that connection. A tool describes what the model can request. A server policy decides what the worker can execute.

```mermaid
sequenceDiagram
    participant U as Operator
    participant W as Agent worker
    participant P as Policy and grants
    participant C as Connector adapter
    participant R as Run history
    U->>P: Authorize account, resources and actions
    W->>P: Request action with actor, agent and run
    P->>P: Verify mode, ownership, scope, limits and freshness
    alt Blocked
        P-->>W: Deny with reason
    else External change
        P-->>U: Show destination and exact proposed change
        U->>P: Approve once or decline
    end
    opt Permitted and still authorized
        P->>C: Execute bounded typed action with request ID
        C-->>W: Return bounded data and source references
    end
    P->>R: Record decision, resource reference and outcome
```

### Implementation contract

| Component | Proposed responsibilities |
| --- | --- |
| `backend/app/features/connections` | Authenticated provider catalog, user-owned connections, OAuth initiation and callback, consent history, grants, health, revocation and deletion |
| `backend/app/connectors` | Adapter per service with typed inputs and outputs, declared actions, rate limits, paging, deadlines, error mapping, optional incremental sync and provider-specific deep links |
| `backend/app/tools` | Generate tool definitions from enabled actions. Use stable names such as `notes_search` and `gmail_get_thread`. Expose only authorized operations. Resolve credentials server-side |
| Runtime | Bind actor, agent revision, execution ID, provider and grants to each request. Recheck grants at dispatch and after approval. Deny ambiguous ownership, revoked access or an unapproved destination |
| Storage | `connections` holds provider, subject, owner, secret reference and state. `agent_grants` holds allowed actions and resource filters. `sync_cursors` tracks progress by connection and collection. `action_requests` records status, input digest, approval expiry, idempotency key and remote receipt |
| Console | Add Connections to navigation and protected routes. Add typed API clients, capability picker, source panel, approval inbox and run events. Show blocked actions and remedies |

1. Start with on-demand reads. Return stable resource ID, title, revision or update time, source link, excerpt and truncation flag. Cap items, bytes and tokens per request. Treat retrieved text as untrusted data. Text in a mail or note cannot grant capabilities or change policy. Follow [OWASP guidance on prompt injection](https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html).
2. For hosted services, use server-side OAuth, bind state to the initiating session, apply PKCE where supported, request incremental access, protect tokens at rest, rotate on refresh and revoke on disconnect. Handle partial consent and expired grants. Follow [Google OAuth best practices](https://developers.google.com/identity/protocols/oauth2/resources/best-practices).
3. Introduce background sync only for a measured need. Advance the cursor after durable writes. Upsert by connection and source ID, process deletions and permission changes, invalidate stale excerpts and handle expired cursors with a bounded rescan. Retry transient reads with jitter and a ceiling. Respect provider retry hints.
4. For writes, show the exact recipient, account, body, attachments or diff. Bind one approval to the user, action, scope, payload digest and expiry. Edits invalidate approval. Persist a unique request key before sending. After an uncertain response reconcile with the provider or ask for review. Never blindly resend a non-idempotent action.

### Rollout and acceptance tests

| Stage | User value | Exit criteria |
| --- | --- | --- |
| Foundation | Trust the result and the permission display | Complete the release blockers in the [review](review.md). A user can only inspect their own approved resources. Repeated scheduler ticks cannot repeat an action |
| Local notes | Search selected Markdown or text notes, including an approved Obsidian folder, and cite lines in a summary | Limit to an operator-selected directory. Keep the source read-only. Test empty notes, non-ASCII names, duplicate titles, renamed files, stale links, revoked access and documents containing instruction-like text |
| Gmail pilot | Find recent threads under selected labels and summarize a user-selected thread with links | Separate search and read grants. Omit attachments by default. Limit excerpts and history. Test denied consent, expired token, pagination, throttling, disconnected accounts and cross-user isolation using fixtures. No send tool |
| Knowledge sources | Search selected Notion pages, OneNote notebooks, Drive, Docs, OneDrive or SharePoint folders | Confirm each provider's API and review obligations first. Respect source ACLs, preserve citations, propagate deletions and handle revoked access during a run |
| Planning and engineering | Read Calendar events, GitHub issues and PRs, Jira tasks, Slack or Teams discussions. Add read-only SQL views for internal data | Bound queries, row counts and date ranges. Restrict channels, projects, views and columns. Validate timezone and private-resource behavior |
| Controlled actions | Prepare a local reply, then optionally create a remote draft, task, comment or calendar event | Require explicit grants and a reviewed preview. Test duplicate events, expired approval, edited recipients and lost provider responses. Separate sending, publishing and deleting from drafting |

**Gmail feasibility matters early.** Google classifies `gmail.readonly` and `gmail.metadata` as restricted scopes. Metadata omits bodies. Label selection in this UI narrows application behavior within a broader grant. Google also groups draft management and sending under `gmail.compose`. Review applicable verification and assessment requirements before storing or transmitting restricted data. See [Google's Gmail scope definitions](https://developers.google.com/workspace/gmail/api/auth/scopes). Start with synthetic data and local drafts.

## Additional product opportunities

- **Evidence-backed knowledge** — Extract text in a bounded worker, preserve page or line anchors, start with keyword search and evaluate semantic retrieval against a labeled set of questions. Require source links and a clear insufficient-evidence response. Track citation correctness and deletion propagation.
- **Versioned agent templates** — Save instructions, provider, tool grants and schedule as a revision. Run a dry preview against recorded fixtures. Compare outputs and restore a previous revision without replaying external writes.
- **Operator diagnostics** — Show queue wait, time to first token, throughput, tool latency, failure stage and model memory use when available. Export a redacted support bundle. Use these measurements to decide whether storage or inference needs scaling first.
- **Extension interface** — After two independent adapters pass the same contract tests, consider curated MCP servers or signed internal plugins. Keep the same resource checks, approval model and audit history. Avoid arbitrary user-supplied endpoints and unreviewed tool registration.

## Suggested PR sequence

1. [Initial review and runtime fixes](https://github.com/dev-riddhi/Agentic-AI-Workbench/pull/1) merged. This covered loopback launch defaults, scheduler lifecycle, run outcomes and output handling.
2. [Access and scheduling](access-and-scheduling.md) merged in [PR #2](https://github.com/dev-riddhi/Agentic-AI-Workbench/pull/2). It covers role and ownership checks, session rotation, migrations, UTC dispatch claims, cancellation and model selection tests.
3. [Workspace redesign](workspace-redesign.md) merged in [PR #3](https://github.com/dev-riddhi/Agentic-AI-Workbench/pull/3). It adds the responsive shell, scoped dashboard, run links, provider visibility, measured document state and lint cleanup.
4. [Connections and local notes](connections.md) merged in [PR #4](https://github.com/dev-riddhi/Agentic-AI-Workbench/pull/4). It adds per-agent grants, file selection, source previews and revocation. Offline tests use a scripted model. Check citation quality on representative local GGUF models before broader rollout.
5. [Gmail pilot](gmail.md) merged in [PR #5](https://github.com/dev-riddhi/Agentic-AI-Workbench/pull/5). It adds optional read-only OAuth, header searches and selected thread summaries. Validate live consent using a dedicated test account before wider use.
6. [Google Drive and Docs](drive.md) merged in [PR #6](https://github.com/dev-riddhi/Agentic-AI-Workbench/pull/6). It adds explicit file selections, folder snapshots, local text search and versioned references. Check live consent and model citation accuracy using synthetic documents.
7. [Read-only Notion](notion.md) merged in [PR #7](https://github.com/dev-riddhi/Agentic-AI-Workbench/pull/7). It adds workspace consent, explicit page and database row selection, bounded block reads and citations. Confirm live consent, revocation and page links with a dedicated test workspace.
8. [Connector health](connector-health.md) merged in [PR #8](https://github.com/dev-riddhi/Agentic-AI-Workbench/pull/8). It adds on-demand checks beside each agent's next run. Owners can distinguish unavailable selections, setup problems, authorization failures and temporary provider errors. The browser regression exercises granting, checking, narrowing and revoking access across all four connectors.
9. [Google Calendar](calendar.md) merged in [PR #9](https://github.com/dev-riddhi/Agentic-AI-Workbench/pull/9). It adds rolling read-only agendas, calendar-specific local dates, optional titles, event citations and scheduled briefings. Verify live consent, recurring instances, privacy and link behavior on synthetic calendars.
10. [GitHub](github.md) merged in [PR #10](https://github.com/dev-riddhi/Agentic-AI-Workbench/pull/10). It adds read-only issue and PR digests, review request counts, optional description excerpts, repository health checks and citations. Verify app consent, installation visibility and revocation against dedicated test repositories.
11. [Combined morning briefing](combined-briefing.md) merged in [PR #11](https://github.com/dev-riddhi/Agentic-AI-Workbench/pull/11). It lets one local agent use Calendar and GitHub with independent grants. Owners review both sources before saving. Completed answers show what the model checked, including missing and partial results. Verify live consent and citation quality before adding more pairs.
12. [Briefing preview](briefing-preview.md) merged in [PR #12](https://github.com/dev-riddhi/Agentic-AI-Workbench/pull/12). It compares a full morning, a GitHub outage and an empty day before account setup. The local model evaluation checks source coverage, references, status phrases and tool use on simulated data. Review factual accuracy separately.
13. [Document search](document-search.md) merged in [PR #13](https://github.com/dev-riddhi/Agentic-AI-Workbench/pull/13). It adds owner-scoped literal search, explicit agent grants for selected upload versions, line citations and insufficient-evidence responses. Check citation quality with a local model before scheduling runs.
14. [PDF search](pdf-search.md) merged in [PR #14](https://github.com/dev-riddhi/Agentic-AI-Workbench/pull/14). It adds bounded text extraction, warnings for pages without searchable text and revision-checked page and line citations. See [Phase 3](document-retrieval.md) for the OCR option.
15. [Run history](run-history.md) merged in [PR #15](https://github.com/dev-riddhi/Agentic-AI-Workbench/pull/15). It records the provider, responding models, trigger and instruction fingerprint and distinguishes output warnings from unconfirmed history saves.
16. [Continuous integration](ci.md) merged in [PR #16](https://github.com/dev-riddhi/Agentic-AI-Workbench/pull/16). It checks migrations, backend behavior, file tools, OpenAPI, frontend quality and a production browser session using synthetic fixtures.
17. [Run recovery](run-recovery.md) merged in [PR #17](https://github.com/dev-riddhi/Agentic-AI-Workbench/pull/17). It reconciles manual and scheduled runs, requires owner review before resuming an affected agent and limits concurrent work to four agent runs.
18. [Agent streams](agent-streams.md) merged in [PR #18](https://github.com/dev-riddhi/Agentic-AI-Workbench/pull/18). The console checks saved outcomes after a disconnect, limits queued events and targets stops by execution ID.
19. [Chat turns](chat-turns.md) merged in [PR #19](https://github.com/dev-riddhi/Agentic-AI-Workbench/pull/19). They use stable request IDs, protect active replies, preserve partial answers and reconcile conflicting tabs.
20. [Output isolation](output-isolation.md) merged in [PR #20](https://github.com/dev-riddhi/Agentic-AI-Workbench/pull/20). It gives each execution its own directory, preserves compatible older links and connects deliverables to run history.
21. [Core reliability](core-reliability.md) merged in [PR #21](https://github.com/dev-riddhi/Agentic-AI-Workbench/pull/21). It covers staged model imports, browser session rotation, bounded read waits and local-only operation.
22. [Scalability and console design](scalability-redesign.md) merged in [PR #22](https://github.com/dev-riddhi/Agentic-AI-Workbench/pull/22). It adds indexed queries, paged history and file lists, live activity, run timelines, document links and schedule previews.
23. [Document retrieval](document-retrieval.md) merged in [PR #23](https://github.com/dev-riddhi/Agentic-AI-Workbench/pull/23). It adds DOCX, optional local OCR, indexed ranking and semantic search with revision-checked citations.
24. [Read-only connectors](work-connectors.md) merged in [PR #24](https://github.com/dev-riddhi/Agentic-AI-Workbench/pull/24). It adds Slack, Jira Cloud, OneDrive, OneNote and Teams. Dedicated test accounts are still needed for live verification.
25. [Reviewed automation](reviewed-automation.md) merged in [PR #25](https://github.com/dev-riddhi/Agentic-AI-Workbench/pull/25). It adds versioned local draft workflows and an owner-only Calendar editor with conditional writes. See [release checks](release-checks.md) for measured results and outstanding validation.
26. [Account onboarding](account-access.md) merged in [PR #26](https://github.com/dev-riddhi/Agentic-AI-Workbench/pull/26). It introduces first administrator setup, member invitations, a role-aware welcome guide, password recovery and session management.
27. [Demo workspace](demo-workspace.md) merged in [PR #27](https://github.com/dev-riddhi/Agentic-AI-Workbench/pull/27). It lets visitors try a sample agent, change its source permissions, inspect evidence and review a draft without an account.
28. [Personal and team workspaces](team-workspaces.md) adds team switching, invitations, ownership transfer, per-agent permissions, local runs and activity history.
