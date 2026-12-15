# Frontend architecture and operator flows

[Automation](../frontend/app/automation/page.tsx) provides an owner review queue, draft workflows, optional Calendar edits and decision history. See the [review guide](reviewed-automation.md).

[Backend and API](backend.md) · [Engineering review](review.md) · [Product roadmap](roadmap.md)

The console uses the Next.js 16.3.4 App Router, React 19, TypeScript, Tailwind CSS 4 and next-themes. It runs separately from FastAPI. The browser contacts the API directly. The root [setup guide](../README.md) uses a loopback API and a single workstation.

## Shell and state

[Root layout](../frontend/app/layout.tsx) loads Geist and Geist Mono with `next/font/google`. Build environments may need font access. [Global styles](../frontend/app/globals.css) define light and dark variables, backgrounds, surface effects and typography. [Shared UI](../frontend/components/ui) includes badges, buttons, skeletons and modals.

```text
RootLayout
  Providers (theme from the system or saved preference)
    / → public product tour and contact links
    /demo → public simulation with sample records only
    other routes → AuthProvider (session and profile)
      ToastProvider (feedback)
        NotificationProvider (recent items and live events)
          NavigationShell (pathname and session)
            login, standalone page, or RuntimeProvider + Sidebar + Header + workspace
```

[NavigationShell](../frontend/components/layout/navigation-shell.tsx) recognizes protected path prefixes and renders the login component when signed out. The shell uses a desktop sidebar at 1024 CSS pixels and above. Smaller screens use a native modal drawer. Chat keeps its own scroll container. The [sidebar](../frontend/components/layout/sidebar.tsx) stores its collapsed preference locally. The [header](../frontend/components/layout/header.tsx) supplies workspace context, notifications, theme selection and the [runtime snapshot](../frontend/context/runtime-context.tsx). The client gate controls rendering. The API must authorize each operation separately.

| Route | Main task | Implementation notes |
| --- | --- | --- |
| [Homepage](../frontend/app/page.tsx) | Explore Workbench | [Public product tour](landing-page.md) rendered independently of the API and session. |
| `/start`, `/login`, `/auth/login` | Start a session | The `/start` gateway sends authenticated users to Agents and signed-out visitors to `/login`. The other paths share [sign-in, enrollment and recovery](account-access.md) |
| [Demo](../frontend/app/demo/page.tsx) | Explore a sample agent | [Interactive demo](demo-workspace.md) with fixed citations, outage simulation and draft decisions. A full document navigation applies the demo network policy. |
| [Workspaces](../frontend/app/workspaces/page.tsx) | Switch to a team or personal agents | [Team console](../frontend/app/workspaces/team-console.tsx) uses the team ID in the route, refreshes on tab return and keeps local prompts and replies out of browser storage. See [roles and permissions](team-workspaces.md). |
| [Welcome](../frontend/app/welcome/page.tsx) | Start using DeskLoom | Administrators can switch between personal and team guides. Members see how to join a team. Reopen the guide from My account |
| [Agents](../frontend/app/agents/page.tsx) | Find, create or open an agent | Requests an owner-scoped [dashboard](../frontend/lib/api/dashboard.ts) with search, pagination, last outcomes, five recent runs, up to five pending [interruption reviews](run-recovery.md) and activity for seven UTC dates. Reloads every 20 seconds |
| [New agent](../frontend/app/agents/new/page.tsx) | Compose instructions, select model, schedule, tools and documents | Fetches models and documents independently with `Promise.allSettled`. Serializes trigger text in the client. [Tool choices](../frontend/lib/use-tools.ts) match the API registry against local descriptions and icons |
| [Runs](../frontend/app/runs/page.tsx) | Monitor active agents and find saved work | [Run history](../frontend/components/run-history.tsx) shares [pagination](../frontend/components/paged-list.tsx) with files and attachments. [Schedule previews](../frontend/components/schedule-preview.tsx) in the builder and editor show local times while keeping rules in UTC. See the [Phase 2 guide](scalability-redesign.md) |
| [Agent console](../frontend/app/agents/%5Bid%5D/page.tsx) | Edit configuration, submit a task, inspect activity and outputs | Maintains transient messages, step detail, tool calls and a stream abort controller. Historical actions use [saved run details](run-history.md). The [review panel](../frontend/components/interrupted-run.tsx) links to Outputs, shows the current schedule and requires confirmation. Storage errors retain the live response within the [stream size limit](agent-streams.md) |
| [Run detail](../frontend/app/agents/%5Bid%5D/runs/%5BactionId%5D/page.tsx) | Inspect one saved action | Links from Agents and agent history use the action ID. Shows the [execution details](../frontend/components/run-context.tsx), request, outcome, duration, ordered tool outcomes and available timings, linked files and [expandable note excerpts](../frontend/components/note-sources.tsx) checked against the saved revision. Gmail, Calendar, GitHub, Drive and Notion links open in a separate tab. Drive sources show the version and extracted lines. Notion sources show the edit time and extracted lines and link to the first block of an excerpt |
| [Outputs](../frontend/app/outputs/page.tsx) | Search generated work and inspect, download or remove files | Table and card views show the filename and short run ID. [Run links](output-isolation.md) open saved history. The delete prompt identifies the same file and run. Previews can be truncated |
| [Briefing preview](../frontend/app/connections/preview/page.tsx) | Compare three [sample briefings](briefing-preview.md) and evaluate a local model | The [client](../frontend/lib/api/briefing-preview.ts) requests fixed examples. The page keeps each scenario's result in memory and displays individual checks alongside the reference report |
| [Connections](../frontend/app/connections/page.tsx) | Manage local notes, [Gmail, Calendar and GitHub accounts](../frontend/app/connections/account-panel.tsx) and [Drive and Notion permissions](../frontend/app/connections/document-panel.tsx) | [Typed client](../frontend/lib/api/connections.ts) loads the catalog and selected folder. The [GitHub editor](../frontend/app/connections/github-permissions.tsx) filters repositories locally and separates metadata from description access. The [Calendar editor](../frontend/app/connections/calendar-permissions.tsx) shows time zones and selection order, with one-day and times-only defaults. The [Drive picker](../frontend/app/connections/drive-picker.tsx) previews a folder selection before saving. The [Notion picker](../frontend/app/connections/notion-picker.tsx) searches titles and selects pages or individual database rows. The [account client](../frontend/lib/api/account.ts) handles hosted connection status, consent and revocation. The [agent access row](../frontend/app/connections/agent-access.tsx) shows the next run, checks saved selections on demand and presents recovery steps. The [combined briefing review](../frontend/app/connections/save-access.tsx) lists both selections and requires explicit confirmation for Calendar and GitHub. Grant editors require ordinary tools to be disabled |
| [Documents](../frontend/app/documents/page.tsx) | Upload, inspect and manage source files | Multipart upload, measured sizes, storage availability, download and deletion. [Search contents](../frontend/app/documents/document-search.tsx) supports [literal, ranked and semantic retrieval](document-retrieval.md), optional OCR and per-agent access for selected uploads. [Saved references](../frontend/components/document-sources.tsx) open revision-checked excerpts. See [document search](document-search.md) and [PDF page references and warnings](pdf-search.md) |
| [Model Hub](../frontend/app/models/page.tsx) | Register a local GGUF file or request a Hugging Face download | Model Hub shows installation status and disables downloads in local-only mode. Runtime selects ready models by ID |
| [Model Chat](../frontend/app/chat/page.tsx) | Converse with a selected model | Lists and loads persisted conversations. Uses [versioned turns](chat-turns.md), incremental token rendering, draft restoration and a final conversation snapshot |
| [Runtime](../frontend/app/runtime/page.tsx), [Operations](../frontend/app/operations/page.tsx) | Inspect workers and local model process, tune startup, test inference | Operations renders the same runtime page. The header and console share a 15-second runtime check, paused when hidden. A failed check clears the displayed runtime state |
| [Settings](../frontend/app/settings/page.tsx) | Manage system preferences, profile and users | Testing mode selects an external inference provider. Saved limits require corresponding runtime enforcement |

## Browser to API contract

[client.ts](../frontend/lib/api/client.ts) uses `NEXT_PUBLIC_API_URL` or `http://localhost:8000/api/v1`. Include the API prefix. A public frontend variable is visible to the browser. Keep provider credentials on the server.

1. [Auth context](../frontend/context/auth-context.tsx) initializes from browser storage, checks the current profile and manages login and logout. The access token lives in tab memory. A reload uses `/users/session/resume` with the cookie and matching session marker. Local storage contains session markers and the account ID. The [refresh credential](core-reliability.md) uses an HttpOnly cookie. Protected pages wait for a verified profile. A connection failure offers retry or local sign-out without showing protected data. Model Hub, Runtime, Operations, system settings and the directory require an administrator. Members can manage their name, password and sessions in Settings. Administrators can also [invite members](../frontend/app/settings/account-panel.tsx).
2. Axios attaches the bearer token, clears JSON content headers for multipart bodies and has a 30-second default timeout. Concurrent 401 responses can wait on one token refresh. Login, logout and refresh calls skip that interceptor. The shell listens for refresh activity.
3. [Agent streaming](../frontend/lib/api/agent-stream.ts) and [chat streaming](../frontend/lib/api/chat.ts) use native fetch. They have separate authentication, reconnect and cancellation behavior. Axios refresh logic does not run for these streams.
4. The API modules under [lib/api](../frontend/lib/api) use handwritten [TypeScript types](../frontend/lib/api/types.ts). Compare each changed response against FastAPI OpenAPI and actual stream frames. The stream payloads need explicit tests beyond OpenAPI.

### Event handling

| Channel | Browser behavior | Recovery constraint |
| --- | --- | --- |
| Agent | POST a prompt. Decode UTF-8 across reads and parse newline-separated `data:` frames. Use the execution ID from `agent_started` and the terminal result. Render tool calls and outputs as they arrive | `error` is a terminal failure or interruption. `[DONE]` closes the transport. Stopping signals one execution and keeps reading. After connection loss the [status panel](../frontend/components/execution-check.tsx) checks the original execution ID and links to saved history |
| Chat | Send a UUID and the viewed revision. Append tokens to the matching assistant entry and reconcile with the saved conversation | On conflict restore the draft and refresh history. After a disconnect check the saved turn. Explicit retries use the original request and UUID |
| Notifications | [Account notifications](../frontend/context/notification-context.tsx) subscribe using the Axios fetch adapter, load history and deduplicate live events. Signing out unmounts the subscription | Each reconnect rechecks credentials and reloads up to 50 recent entries |

## Development checks

Run from `frontend/` with the lockfile installed. Consult [AGENTS.md](../frontend/AGENTS.md) and the installed Next.js guides before changing App Router behavior.

```powershell
npm.cmd run typecheck
npm.cmd run lint
npm.cmd run build
```

Run the [browser regression](connector-health.md#repeatable-verification) to exercise grants, diagnostics, narrowing and revocation across all eleven connectors. The [work account panel](../frontend/app/connections/work-panel.tsx) separates provider permissions from the source an agent may read. See [source review and setup](work-connectors.md). See the [workspace verification notes](workspace-redesign.md) for this change. For future UI reviews, exercise initial loading, absent model, stopped scheduler, stale network, successful run, cancellation, provider error, expired session and missing output. Check keyboard-only operation and both themes at phone and desktop widths. The [review](review.md) distinguishes executed checks from these proposed tests.
