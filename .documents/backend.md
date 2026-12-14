# Backend architecture and API guide

[Engineering review](review.md) · [Frontend](frontend.md) · [Design and connectors](roadmap.md)

The workbench lets an operator install a model, talk to it directly, or give an agent instructions, tools and a trigger. The principal record of work is an agent action with a linked set of outputs. A chat turn follows a separate path. The current deployment fits one trusted workstation with one API process. Use non-sensitive test data while the [release blockers](review.md) are open.

## Components and data flow

```mermaid
flowchart TD
    UI[Next.js console] -->|REST and POST streams| API[FastAPI /api/v1]
    API --> Chat[Chat controller]
    API --> Agent[Agent controller]
    API --> Hub[Model Hub and runtime controls]
    API --> Data[Documents, outputs, identity and settings]
    Scheduler[In-process scheduler] --> Loop[AgentRuntime]
    Agent --> Loop
    Loop --> Registry[Assigned tools]
    API --> Grants[Connections and grants]
    Loop --> Grants --> Notes[Approved local notes]
    Grants --> Mail[Gmail read-only API]
    Grants --> GitHub[GitHub issues and pull requests]
    Grants --> Calendar[Read-only Google Calendar agendas]
    Grants --> Notion[Notion pages and database rows]
    Grants --> Drive[Drive and Docs read-only APIs]
    Loop --> Provider{Inference provider}
    Chat --> Provider
    Provider -->|local| Llama[llama-server]
    Provider -->|testing| Gemini[Google Gemini]
    Hub -->|ModelRuntime| Llama
    Hub -->|download| HF[Hugging Face]
    Hub --> Files[Local files]
    Registry --> Files
    Registry --> Network[Web and API services]
    Registry --> Notify[Notification manager]
    Notify -->|SSE| UI
    Notify --> DB[(SQLite)]
    Loop --> DB
    Chat --> DB
    Data --> DB
    Data --> Files
    Hub --> DB
```

Start in [main.py](../backend/main.py). The application lifespan acquires the database's runtime lock, calls `init_db()`, [reconciles interrupted work](run-recovery.md) and starts the scheduler. On shutdown it requests cancellation and waits for agent workers before releasing the lock. Importing the runtime alone leaves the scheduler stopped. [app/router.py](../backend/app/router.py) mounts fifteen routers. Most features split HTTP handling, Pydantic schemas, controller logic and database queries across `routes.py`, `schemas.py`, `controller.py` and `model.py`. SQLAlchemy entities live in [database/models](../backend/database/models).

Run commands from the backend directory. [database.py](../backend/database/database.py) upgrades the SQLite file at `database/app.db` through the [tracked revisions](../backend/alembic/revisions) in a write transaction. Read the [upgrade guide](access-and-scheduling.md) before starting a previous installation.

| Data | Representation | Lifetime |
| --- | --- | --- |
| [Team workspaces](team-workspaces.md) | `teams`, `team_members`, `shared_agents`, `shared_permissions`, `team_events` | Per-team roles, 24-hour invitations, manual agents, member permissions and indexed activity history |
| Identity | `users`, `refresh_tokens`, `account_codes` | Password hashes, expiring and revocable sessions, digests of single-use codes |
| [Connections](connections.md) | `connections`, `agent_grants` | Owner, alias, folder identity digest or encrypted hosted account credentials, grant version, operations and selected IDs |
| Configuration | `agents`, `agent_tools`, `agent_documents`, `settings` | Agent ownership, model reference, trigger, limits and associations. Settings rows hold JSON |
| Catalog | `ai_models`, `documents` | File metadata, with model files under `AI_MODELS_DIR` (default `models`) and uploads under `UPLOAD_DIR` (default `uploads`) |
| Execution | `schedule_claims`, `runtime`, `agent_actions`, `agent_outputs` | Durable occurrence claims, execution markers and interruption reviews, historical prompts, results, tool calls and [isolated output files](output-isolation.md) under `backend/outputs/<owner>/runs/<execution>/` |
| Interaction | `conversations`, `notifications` | Versioned JSON message histories, an indexed active turn ID and persisted notification records |
| Process state | Python objects | Thread registry, cancellation events, notification subscriptions, download progress, model process handle and a 500-line log buffer disappear on restart |

## HTTP reference

Use `http://127.0.0.1:8000/docs` and `/openapi.json` for exact request, validation and response schemas. The following paths are relative to `/api/v1`. Slash aliases are grouped. `GET /` outside this prefix only checks that the API responds. It does not establish model readiness.

| Feature | Primary operations |
| --- | --- |
| [Team workspaces](../backend/app/features/teams/routes.py) | `GET, POST /teams`, `GET, DELETE /teams/{team_id}`. Each team has invitation, membership, activity and [agent management and execution](../backend/app/features/teams/agents.py) endpoints. See the [access guide](team-workspaces.md). |
| [Users](../backend/app/features/user/routes.py) | `POST /users/login` with email and password. `POST /users/refresh` and `POST /users/logout` take a refresh token. `GET /users/me` returns the profile. `GET, POST /users/` and `GET, PUT, PATCH, DELETE /users/{user_id}` handle directory entries. See [account access](account-access.md) for enrollment, invitations, password confirmation, profile changes and session revocation |
| [Agents](../backend/app/features/agents/routes.py) | `GET, POST /agents/`, `GET, PUT, PATCH, DELETE /agents/{id}`, `GET /agents/tools`, `GET /agents/running`, `GET /agents/actions/latest`. See [history and schedule preview](scalability-redesign.md#api-and-storage) for `GET /agents/history` and `POST /agents/schedule-preview`. Use `GET /agents/dashboard` for the filtered activity view and `GET /agents/{id}/actions/{action_id}` for one saved result. Under `/agents/{id}` use `GET` for `documents`, `thread-status`, `executions/{execution_id}` and `actions` or `POST` for `run`, `run/stream`, `stop` and `actions/{action_id}/review` |
| [Models](../backend/app/features/ai_model/routes.py) | `GET /models/`, `GET, DELETE /models/{id}`, `POST /models/upload`, `POST /models/download`, `GET /models/{id}/progress`, `GET /models/check` or `/models/status`. Under `/models/runtime` use `POST` for `start` and `stop` or `GET` for `status` and `logs` |
| [Runtime](../backend/app/features/runtime/routes.py) | `GET /runtime/overview` and `/runtime/status`. Under `/runtime/models` use `GET` for `status` and `logs` or `POST` for `start`, `stop` and `test`. `GET /runtime/agents` and `/runtime/agents/status` show activity. The runtime status response includes the configured inference provider. `POST /runtime/agents/scheduler/start` and `/stop` control dispatch. The per-agent `/runtime/agents/{agent_id}/start` and `/stop` operations run the agent synchronously and request cancellation respectively |
| [GitHub](../backend/app/features/connections/github_routes.py) | Under `/connections/github` use the shared account endpoints for consent, status and disconnect. Use `GET /{id}/repositories` for the inventory and `PUT, DELETE /{id}/grants/{agent_id}` to manage permissions. To save, supply `repositories` with one to three keys, `days` of 1, 7 or 30 and a boolean `descriptions` |
| [Calendar](../backend/app/features/connections/calendar_routes.py) | Under `/connections/calendar` use the shared account endpoints for consent, status and disconnect. Use `GET /{id}/calendars` for the inventory and `PUT, DELETE /{id}/grants/{agent_id}` for the rolling agenda grant. To save, supply `calendars` with one to three keys, `days` of 1, 3 or 7 and a boolean `titles` |
| [Notion](../backend/app/features/connections/notion_routes.py) | Under `/connections/notion` use shared account endpoints for status, consent and disconnect. Send `POST /{id}/browse` with optional `query`, `source` or `cursor`. Drive and Notion share [selection routes](../backend/app/features/connections/selection_routes.py) for `GET, PUT /{id}/grants/{agent_id}`. Use `DELETE` on the same path to revoke |
| [Drive and Docs](../backend/app/features/connections/drive_routes.py) | Under `/connections/drive` use the [shared account endpoints](../backend/app/features/connections/account_routes.py) for status, consent and disconnect. Use `GET /{id}/files?parent=root` with optional `cursor` and `GET, PUT, DELETE /{id}/grants/{agent_id}` to review or change file access |
| [Gmail](../backend/app/features/connections/gmail_routes.py) | Under `/connections/gmail` use `GET` for account status, `POST /start`, `GET /callback` and `POST /finish` for consent. Use `GET /{id}/labels`, `GET /{id}/threads?label=INBOX&page=1`, `PUT, DELETE /{id}/grants/{agent_id}` and `DELETE /{id}` to disconnect |
| [Briefing preview](../backend/app/features/connections/preview_routes.py) | Authenticated GET and POST under `/connections/briefing-preview`. GET returns three [fixed examples](../backend/app/features/connections/preview.py). POST evaluates one example with the managed local model and simulated tools. It creates no agent or run records. See the [checks and limits](briefing-preview.md) |
| [Combined briefing](combined-briefing.md) | The catalog includes each grant's provider and version. Add a second source with the current companion grant's version in `companion_version`. Editing a pair requires both that field and the current source's `version`. [Migration](../backend/alembic/revisions/combined_briefing.py) preserves existing grants under the new agent and connection key |
| [Work connectors](../backend/app/features/connections/work_routes.py) | [Delegated consent](../backend/app/connectors/work_oauth.py), metadata lookup and one stable selection per grant. The [readers](../backend/app/connectors/work_sources.py) expose five scoped tools. See [limits and setup](work-connectors.md). |
| [Reviewed automation](../backend/app/features/automation/routes.py) | [Versioned draft workflows](reviewed-automation.md) and owner decisions use the [reviewed_actions migration](../backend/alembic/revisions/reviewed_actions.py). The [calendar editor](../backend/app/features/automation/calendar.py) stays outside the agent registry. Interrupted remote attempts require a read-only check. |
| [Connector health](../backend/app/features/connections/health.py) | Use the grant version from the catalog with `POST /connections/{connection_id}/grants/{agent_id}/check`. The [health guide](connector-health.md) covers results, owner checks and access changes during retrieval |
| [Connections](../backend/app/features/connections/routes.py) | `GET, POST /connections` for catalog and folder approval by alias. Under `/connections/{id}` use `GET /notes`, `GET /notes/{note_id}?revision=...&line=1`, and `PUT, DELETE /grants/{agent_id}`. Use `DELETE /connections/{id}` to disconnect |
| [Document search](../backend/app/features/documents/search_routes.py) | Under /documents use GET /search/options for [retrieval capabilities](document-retrieval.md), POST /search with selected IDs, query, mode and OCR choice, PUT or DELETE /grants/{agent_id} for agent access, and GET /{document_id}/excerpt for revision-checked citations. See the [API guide](document-search.md) |
| [Documents](../backend/app/features/documents/routes.py) | `POST /documents/` takes multipart `file`. `GET /documents/` lists metadata. `GET /documents/page` includes attachment and grant links. `GET, DELETE /documents/{id}` and `GET /documents/{id}/download` operate on a stored document |
| [Outputs](../backend/app/features/agent_outputs/routes.py) | `GET /outputs/` supports pagination, agent, type and search filters. `GET /outputs/page` adds category totals and agent choices. `GET, DELETE /outputs/{id}`, `GET /outputs/{id}/preview` and `GET /outputs/{id}/download` manage generated results |
| [Chat](../backend/app/features/chat/routes.py) | `GET, POST /chat/`, `GET, DELETE /chat/{conversation_id}`, `POST /chat/{conversation_id}/messages` and `POST /chat/{conversation_id}/stream` |
| [Settings](../backend/app/features/settings/routes.py) | `GET, PUT, PATCH /settings/`. Testing mode also has a dedicated `/settings/is_testing` update route. Settings are shared across the installation |
| [Notifications](../backend/app/features/notifications/routes.py) | `GET, POST, DELETE /notifications/`, `PATCH /notifications/{id}/read`, `POST /notifications/mark-all-read` and `GET /notifications/stream` |

The [network policy and browser sessions](core-reliability.md) apply to the API and agent workers. The console uses `POST /users/session/login`, `resume`, `refresh` and `logout`. Bearer access tokens have a 30-minute lifetime. Refresh tokens have a seven-day lifetime and rotate on refresh. Requests verify the session and account in SQLite. The [access matrix](access-and-scheduling.md) separates personal resources from shared administrative controls.

## Agent execution

1. Create an agent with a valid model UUID. The builder serializes a schedule as `Every 1 day at 09:00` or `Once on 2027-01-15 at 09:00`. Use `manual` for predictable testing. Manual and scheduled starts share four slots and exclude agents awaiting interruption review. The scheduler polls indexed UTC due times about once a minute. [Dispatch](../backend/app/runtime/schedule_dispatch.py) commits the next time and a unique occurrence claim before execution.
2. Send `{"prompt":"Summarize the selected notes"}` to the agent run or stream operation. The synchronous controller executes inline. The streaming controller uses a daemon worker, a [bounded stream buffer](agent-streams.md) and a cancellation event. Both stop routes accept an execution ID to reject stale requests. Scheduled runs also use daemon threads. Pausing scheduling allows manual work and leaves already dispatched work running.
3. [AgentRuntime](../backend/app/runtime/agent_runtime.py) loads the configuration, selects the local or Gemini provider once for the run, filters the tool registry and builds the prompt. It commits a runtime marker with the execution ID and initial context before inference or tool calls. The local adapter requires one advertised model matching the catalog name, filename or filename stem.
4. The loop requests text, parses a JSON tool call or final answer, checks assignment, calls the handler and appends the result to the next turn. It checks the elapsed time and tool budget between turns. Model and read-only tool waits use [bounded read workers](core-reliability.md). Late responses are discarded. Mutations and connectors can outlast the deadline. `concurrency` and `retries` are stored configuration fields.
5. The runtime removes the matching marker in the same transaction that [saves the run](run-history.md) with its provider, model responses, trigger and instruction fingerprint. File tools stage metadata until the final action transaction. A completed response can generate a Markdown deliverable when a tool has produced no file. Failure or cancellation skips that fallback. The database transaction covers the action and linked output records. Files written to disk may remain after a rollback.

Example creation body using an illustrative UUID, to be replaced by the installed model ID.

```json
{
  "name": "Shift summary",
  "instructions": "Summarize the supplied shift notes and flag missing information.",
  "model_id": "11111111-1111-4111-8111-111111111111",
  "trigger": "manual",
  "max_execution_time": 10,
  "max_tool_calls": 5,
  "tools": ["create_file"],
  "document_ids": []
}
```

`max_execution_time` is measured in minutes. The SSE stream carries `agent_started`, `reasoning_step`, `model_output` and optional `tool_call` / `tool_result` events. The opening and terminal events share `execution_id`. The terminal event type is `completed` on success or `error` with a status of `failed`, `timed_out`, `tool_limit`, `cancelled`, `output_failed` or `history_failed`. Preserve the `response` alongside any storage warning. Setup errors such as `review_required`, `busy`, `capacity` and `registration_failed` can arrive before the opening event. Check `skipped_events`, `details_omitted` and `truncated` before relying on live details. Use the saved `action_id` when available. Ignore heartbeat comments. `data: [DONE]` ends the transport and conveys no outcome.

## Models and chat

[ModelRuntime](../backend/app/runtime/model_runtime.py) supervises one local `llama-server` subprocess per API process. Typical defaults are loopback port 8080, 4096 context tokens and 99 requested GPU layers. Controls include threads, CPU MoE, K/V cache types, memory locking and mapping. Only `mmap=true` adds `--mmap`. When omitted, the binary controls the default. Check both `running` and `ready`.

[Model ingestion](../backend/app/features/ai_model/controller.py) accepts a multipart GGUF file with optional name and quantization. A download takes a Hugging Face `repo_id` and optional filename, name and quantization. A 202 response can precede completion. Progress is held in memory. [Model validation](core-reliability.md) runs in a separate process before publishing a staged file or replacing a running model. Invalid files fail the import. Startup marks interrupted downloads as failed. Review [build_llama.ps1](../backend/build_llama.ps1) before use. It can install prerequisites, fetch source and prune its checkout after building. Supported switches include `-DeviceBackend auto|cpu|cuda|vulkan`, `-SkipPrereqs`, `-CustomCmakeFlags` and `-ForceRebuild`.

[Chat](../backend/app/features/chat/controller.py) creates a conversation from `model_id` with optional title and initial message. Send `message`, a stable `turn_id` and the `expected_revision` from the conversation. Optional generation settings include `system_prompt`, `temperature` and `max_tokens`. Local chat checks the selected file and readiness. Only an administrator can start or replace the model. Testing mode routes inference to Gemini. [Turn storage](chat-turns.md) admits one reply per conversation across both endpoints. Streaming checkpoints partial text, then sends a saved snapshot. Startup resolves interrupted turns before serving requests. Direct chat has no agent tool loop.

## Tools and knowledge

The [document search tool](../backend/app/connectors/uploads.py) adds `documents_search` only to eligible local agents with an explicit uploads grant. A completed run without supporting results or valid line references returns an insufficient-evidence message. Saved run details expose `document_sources` for on-demand excerpt checks. [PDF search](pdf-search.md) uses a separate [limited worker](../backend/app/connectors/pdf_worker.py). PDF sources carry a one-based page in addition to the extracted line. OCR grants recheck the recognized text. Other grant health checks compare file revisions without parsing.

The [active registry](../backend/app/tools/__init__.py) contains 15 static tool names. [Local notes](connections.md) adds dynamic `notes_search` and `notes_read` schemas after checking grants for eligible local runs. The [Gmail pilot](gmail.md) uses the same policy for `gmail_search` and `gmail_get_thread`. [Drive and Docs](drive.md) adds `drive_search` and `drive_read` for explicitly selected files. [Notion](notion.md) adds `notion_search` and `notion_read` for selected pages and database rows. [Google Calendar](calendar.md) adds `calendar_agenda` with a bounded day offset, optional titles and event references. [GitHub](github.md) adds `github_digest` and optional `github_read` for approved repositories. The [account registry](../backend/app/connectors/accounts.py) maps each hosted provider to its credential handler, display name and revocation token. The only supported pair is [Calendar and GitHub](combined-briefing.md). Other connectors require a dedicated agent. Legacy importable helpers and file format helpers are separate.

| Group | Registered functions |
| --- | --- |
| Read and inspect | `read_file`, `search_files`, `get_file_metadata` |
| Generate and change outputs | `create_file`, `create_pdf_from_markdown`, `edit_file`, `delete_rename_file` |
| Network | `web_search`, `fetch_webpage`, `extract_webpage_content`, `browse_links`, `search_news`, `search_images`, `query_apis` |
| Notify | `system_notification` |

The [file tools](../backend/app/tools/file/file_security.py) resolve writes relative to the active execution. Read tools can inspect those results and account uploads. The [output API](../backend/app/features/agent_outputs/storage.py) resolves a stored path separately using the owning agent and the saved execution.

The [document controller](../backend/app/features/documents/controller.py) copies uploaded files and stores metadata. Attaching a document creates a relationship. Owners grant [line-level search](document-search.md) separately. Ordinary read tools have broader access and disable the dedicated search permission. There is no embedded vector store or automatic nearest-neighbor lookup in this flow. File metadata returns `stored` or `unavailable` and an unknown size is null.
