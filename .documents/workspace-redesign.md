# Workspace redesign

[Frontend map](frontend.md) · [Backend map](backend.md) · [Account setup](access-and-scheduling.md) · [Roadmap](roadmap.md)

The first screen after sign-in now answers three questions. Which agents are active? What ran recently? When is the next scheduled run? The screenshots below use a temporary installation with fictional data.

![Desktop Agents dashboard in the light theme](output/playwright/agents-desktop.png)

[Phone layout in the dark theme](output/playwright/agents-mobile.png) · [Sign-in screen](output/playwright/login.png)

## Review path

1. Open **Agents**. The summary counts all your agents. The chart covers today and six preceding UTC dates. Each bar counts saved actions, including unsuccessful runs. Hover for the date and totals. An empty day has a baseline marker.
2. Search by agent or model, or filter by running, scheduled or manual. These filters narrow the agent list. The summary and five most recent runs remain account-wide. Scheduled means a next occurrence is stored. Paused legacy timers and consumed one-time schedules have no upcoming run. The builder uses UTC and the dashboard converts to browser time.
3. Select the last outcome or a recent run to inspect its saved request, result, recorded tool names, duration and linked output files. **Open** goes to the agent console. The options menu contains deletion, with a separate confirmation.
4. Open the provider control to check the configured provider, local model, scheduler and last successful check. Hosted testing mode sends inference requests to Gemini. Current runtime state cannot identify which provider produced an older result.
5. Open **Documents** to upload, search, download or delete files. The API reports measured size and storage availability. Attaching a file is a reference. The tool must still read the file. Uploaded files are not automatically indexed.
6. In **New agent**, select files and review the enabled tools. Templates can select supported tools. The builder and agent editor intersect the server registry with known UI definitions. Concurrency and retries are marked as planned. Changes to existing permissions appear after the server accepts them.

## Integration notes

Deploy the frontend and backend together. This change adds no schema migration or new dependencies. Installations upgrading from before PR #2 still need the [account and scheduling upgrade](access-and-scheduling.md).

| Interface | Behavior |
| --- | --- |
| `GET /api/v1/agents/dashboard` | Takes `search`, `group`, `skip` and `limit` up to 50. The console requests 10 agents at a time. Owner-scoped queries return counts, day buckets and run summaries without prompts, final text or tool payloads. The console refreshes every 20 seconds and cancels outdated filter requests. |
| `GET /api/v1/agents/{id}/actions/{action_id}` | Requires ownership and a matching saved action. Output references match both the agent and action. The console URL uses `/agents/{id}/runs/{actionId}`. An account must have access even if it knows the URL. |
| `GET /api/v1/runtime/status` | Adds `provider`. A shared React context checks visible workspaces every 15 seconds and refreshes after runtime and settings changes. A failure displays unavailable status. |
| `GET /api/v1/models/status` | The registered model list remains visible when the local server executable is absent. Installation and server readiness are separate states. |
| `GET /api/v1/documents/` | Status is `stored` or `unavailable`. A missing or unreadable size is null. Consumers should distinguish this from a zero-byte file. |

## Verification

- Run the [focused checks](../README.md#focused-verification). All 35 backend tests passed, including account boundaries, date aggregation, literal search, pagination, saved run links, document metadata and model catalog behavior. TypeScript, production build and ESLint passed with zero lint errors or warnings.
- Browser checks used a production build against a disposable FastAPI service and SQLite database. Sign in, switch themes, open the phone menu, dismiss it with Escape, filter agents, open a failed run and inspect the recovery message. Stop the disposable API and check that the dashboard offers retry. Reload a protected page with the API offline and verify it offers retry or local session removal.
- Layout checks covered Agents, New agent, agent detail, Documents, Outputs, Runtime, Model hub, Settings and Chat at 360, 768 and 1440 CSS pixels. The final pass found no horizontal overflow at the document or workspace container level. This check does not cover every dialog, table or long user-supplied value.

## Limits and follow-up

Running counts depend on runtime rows, which can be stale after an unclean shutdown. Saved actions do not capture every intermediate event, and a claim without a saved action is absent from the chart. The output list summarizes loaded records. Document search currently loads metadata in batches into the browser. Larger collections will need server-side filtering. Full screen-reader testing, real GGUF inference, hosted inference, interruption recovery and load testing remain open. The next feature milestone is read-only local notes with explicit file grants and source citations.
