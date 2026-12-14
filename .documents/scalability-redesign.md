# Phase 2 · Scalability and console design

14 December 2026 · [Remaining work](remaining-work.md) · [Saved runs](run-history.md) · [Schedule rules](access-and-scheduling.md)

## Inspect a run

Open **Runs** for your active agents and saved history. The activity panel uses the console's existing [runtime snapshot](../frontend/context/runtime-context.tsx). It checks every 15 seconds while the tab is visible. The active count belongs to your account. All operators share the process limit. A failed check leaves the last successful check time visible.

Use **Refresh history** to fetch newly saved results. The list stays still while you read it. Filter by current agent name, rolling time period or outcome. **All issues** excludes completed and cancelled runs. **Awaiting review** includes only unreviewed interruptions. The summary covers every match and averages only recorded durations. An agent's **Action Traces** tab uses the same history, scoped to that agent.

![Runs in dark mode with synthetic activity and saved results](output/playwright/workspace-runs.png)

Open a row to see the request, result, [execution details](run-history.md), source references and files. The timeline follows recorded tool order. New calls include elapsed milliseconds through dispatch and result processing. Earlier calls can lack timing or an outcome. The saved timestamp describes persistence. It does not establish the exact start or finish of an interrupted task. **View tool traces** requests one full action on demand. Treat copied answers and trace contents as workspace data.

## Find files and configure schedules

- **Documents** links an attachment to the agent's Knowledge tab. A separate link identifies a saved search grant. A grant can point to an older file revision. Check access under **Search contents** before relying on it. Selecting sources across pages preserves their citation order, up to eight files. Editing access resolves the saved selection independently of the visible page.
- **Outputs** filters across the account by text, producing agent and format. The agent filter uses the ID, including when names match. File counts and total size cover search and agent matches across format tabs. The pager counts the selected format. Open the run link to trace a file back to its result.
- In **New agent** or the configuration tab, enter a UTC rule and choose a preview zone. The browser formats each occurrence independently, including local date and daylight saving changes. The preview starts in the browser's zone. Changing it leaves the UTC rule unchanged. A recurring rule previews three occurrences and a one-time rule previews one. An unchanged saved rule uses its existing anchor. Missed recurring slots coalesce into one overdue occurrence. Previewing writes nothing. Scheduler pauses, review holds and busy workers can delay dispatch.

## API and storage

All routes below use the authenticated account under `/api/v1`. The three list routes support `skip`, `limit` from 1 through 50, and literal `search`. The console requests 15 rows. Results sort by creation time and ID descending. Offset pages may move when records are added or removed.

| Route | Behavior |
| --- | --- |
| [GET /agents/history](../backend/app/features/agents/activity.py) | Optional `agent_id`, `outcome` and `days` from 0 through 365. Zero includes all dates. Two statements return totals and a projected page without prompts, answers or tool payloads. |
| [GET /documents/page](../backend/app/features/documents/pages.py) | Filename search with total and metadata. Two additional queries link the page to attachments and saved upload grants. |
| [GET /outputs/page](../backend/app/features/agent_outputs/pages.py) | Optional `agent_id` and `category`. Returns the selected page, matching format counts, bytes and producing agent choices. |
| [POST /agents/schedule-preview](../backend/app/features/agents/activity.py) | Accepts `trigger`, `schedule` and optional `agent_id`. Uses [the runtime parser](../backend/app/runtime/schedule_parser.py) and returns UTC occurrences plus an overdue flag. |

The previous array endpoints remain available. The two full action lists accept limits from 1 through 100. The per-agent list also accepts `action_id`. The [run detail endpoint](../backend/app/features/agents/dashboard.py) retains `tools` and adds `steps`.

Back up the stopped workspace using the [upgrade guide](access-and-scheduling.md). Upgrade API and console together. Startup applies [workspace_pages](../backend/alembic/revisions/workspace_pages.py) after `chat_turns`. Four SQLite indexes cover per-agent action history, document order, reverse attachment lookup and per-agent output order. Allow disk space and startup time for index creation. Downgrading to `chat_turns` drops these indexes. Existing action rows remain intact.

## Reproduce the measurements

From `backend` after `uv sync --locked`, run `uv run --no-sync python -m test.benchmark_workspace`. The [benchmark](../backend/test/benchmark_workspace.py) uses disposable SQLite data with 30 agents and 12,000 runs, each with a 1 KiB answer and 1 KiB of tool content. It warms each path, takes the median of nine reads including JSON serialization and samples Python allocations separately with `tracemalloc`.

| Windows workstation sample | SQL statements | Median ms | Peak Python KiB | JSON bytes |
| --- | ---: | ---: | ---: | ---: |
| Dashboard on main before this phase | 7 | 189.66 | 76 | 4,863 |
| Revised dashboard before indexes | 5 | 227.61 | 76 | 4,863 |
| Revised dashboard after indexes | 5 | 9.14 | 76 | 4,863 |
| 50 full actions for one agent | 6 | 6.14 | 415 | 119,986 |
| 50 summaries for the same agent | 2 | 2.38 | 94 | 11,097 |

The first row is the earlier baseline on `db75f7e`. The script reproduces the other four rows. Reducing statement count alone gave no latency improvement in this sample. The largest dashboard change followed index creation. History summaries reduced serialized bytes by about 91%. These measurements exclude HTTP, authentication, native SQLite memory, cold starts and concurrent users. Indexes also cost disk space and write work. Broad text searches, deep offsets, total counts, agent choices and large sets of grants can still grow with the workspace.

## Verification

Use the [standard CI commands](../README.md#focused-verification). The [page tests](../backend/test/test_workspace_pages.py) cover ownership, tied timestamps, literal filters, aggregate counts, limits, grant links, stored schedule anchors and index rollback. The [Chrome regression](../backend/test/connections.js) checks keyboard paging, retained focus, accessible status text, a 390-pixel viewport, both themes, 200% CSS zoom, run navigation and schedule previews. These checks exercise browser accessibility roles. A listening test with a screen reader, native browser zoom and sustained multi-user load remain separate checks.
