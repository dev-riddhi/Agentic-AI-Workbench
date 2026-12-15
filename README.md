# DeskLoom · Local AI workspace

![DeskLoom](.documents/brand/banner.png)

Formerly Agentic AI Workbench. Existing installations keep their accounts, files, configuration names and repository URL. See [brand assets and compatibility](.documents/brand/README.md).

Run a local GGUF model, chat with it, or configure an agent to use tools and produce files. A Next.js console talks to a FastAPI service that supervises llama.cpp, schedules work and stores history in SQLite.

**Deployment scope** is a trusted single workstation with non-sensitive data. Google Drive, Gmail, Notion, Google Calendar, GitHub, Slack, Jira Cloud, OneDrive, OneNote and Teams connections, Gemini testing mode, model downloads and web tools can communicate externally. Document search supports selected Markdown, text, DOCX and PDF uploads with line and page references. Review the [remaining work and release requirements](.documents/remaining-work.md) before using private data, enabling scheduled actions or sharing an installation.

**Optional changes to live data** require a separate Calendar editor registration and the owner’s approval for each event title. Local email drafts can be downloaded after review. DeskLoom has no email send action.

See the [interactive workspace tour](.documents/product-tour.md) for a walkthrough with sample data. Explore the [local homepage](http://127.0.0.1:3000) for the interactive product tour, integrations and contact options. See the [landing page guide](.documents/landing-page.md) for screenshots and routing.

**Try it without an account.** Start [the console](#start-the-console) and open [the demo](http://127.0.0.1:3000/demo). Choose fictional sources, check citations and review a sample draft. The [demo guide](.documents/demo-workspace.md) includes screenshots and an outage exercise. The demo runs without an API or model.

## Public project website

The [static site](.documents/public-site.md) shares the tour, fictional demo, setup instructions and contact links. Visitors install DeskLoom from this repository and sign in on their own workstation. The API, database, model runtime and account pages stay local.

From `frontend`, run `npm ci`, `npm run build:site` and `npm run test:site`. Only `frontend/site/out` goes to GitHub Pages. See the [publishing checklist](.documents/public-site.md#publish-from-main).

## Project guides

- [Personal and team workspaces](.documents/team-workspaces.md) explains joining a team, sharing agent instructions, granting access, transferring ownership and checking activity.
- [Two-step verification](.documents/account-security.md) covers authenticator setup, backup codes and session management.
- [Login and signup with screenshots](.documents/login-signup.md) covers personal setup, team invitations and account recovery. [Download the PDF](.documents/DeskLoom-Login-and-Signup.pdf).
- [Account setup and security](.documents/account-access.md) explains the first administrator, member invitations, recovery and sign-out on all devices.
- [Phase 1 · Core reliability](.documents/core-reliability.md) explains GGUF validation, browser sessions, cancellation and network modes. Set `WORKBENCH_NETWORK_MODE=local-only` before API startup to disable hosted requests. The default is `connected`.
- [Phase 2 · Scalability and console design](.documents/scalability-redesign.md) covers Runs, source links, paginated searches, schedule previews and the 12,000-run benchmark.
- [Phase 5 · Reviewed automation](.documents/reviewed-automation.md) covers versioned draft workflows, the approval queue, optional Calendar title changes and [release checks](.documents/release-checks.md).
- [Phase 4 · Read-only connectors](.documents/work-connectors.md) covers Slack, Jira Cloud, OneDrive, OneNote and Teams setup, per-agent limits and dedicated account checks.
- [Phase 3 · Document retrieval](.documents/document-retrieval.md) covers ranked search, Word tables, optional local English OCR, offline embeddings and citation evaluation.
- [Continuous integration](.documents/ci.md) explains the pull request checks, local commands and failure recovery.
- [Backend architecture and API](.documents/backend.md) covers inference paths, scheduler, registered tools, file storage and API groups.
- [Output isolation](.documents/output-isolation.md) covers run-specific files, older links and deletion.
- [Run history](.documents/run-history.md) explains model and instruction details, output warnings and recovery.
- [Chat turns](.documents/chat-turns.md) covers retries, simultaneous tabs and recovering partial replies.
- [Agent streams](.documents/agent-streams.md) explains stop requests and finding a saved result after a disconnect.
- [Interrupted runs](.documents/run-recovery.md) explains how to check for side effects and release an agent after a crash.
- [Workspace redesign](.documents/workspace-redesign.md) covers the dashboard, run history and browser checks.
- [Frontend architecture](.documents/frontend.md) maps workspaces, client state and streams.
- [Engineering review](.documents/review.md) records findings, verification and release criteria.
- [Connections and local notes](.documents/connections.md) explains folder approval, per-agent permissions and line citations.
- [Read-only Gmail pilot](.documents/gmail.md) covers optional Google consent, encrypted credentials, test accounts and agent permissions.
- [Google Drive and Docs](.documents/drive.md) covers account setup, folder and file selection, text search and cited summaries.
- [Read-only Notion](.documents/notion.md) covers workspace consent, selecting pages and database rows, and checking block citations.
- [Google Calendar](.documents/calendar.md) covers read-only agendas, time zones, event citations and scheduled briefings.
- [Read-only GitHub](.documents/github.md) covers repository grants, issue and pull request digests, review requests and citations.
- [Document search](.documents/document-search.md) covers local keyword search, file version grants and line citations.
- [Briefing preview](.documents/briefing-preview.md) compares synthetic reports and checks a local model before you connect accounts.
- [Combined briefing](.documents/combined-briefing.md) shows how to give one local agent separate Calendar and GitHub permissions for a scheduled report.
- [Connector health](.documents/connector-health.md) covers on-demand permission checks, recovery steps and browser regression tests.
- [PDF search](.documents/pdf-search.md) explains page citations, extraction limits and how to interpret missing text.
- [Remaining work](.documents/remaining-work.md) prioritizes reliability, security, design, scaling and upcoming integrations.
- [Design and connector roadmap](.documents/roadmap.md) covers local notes, Gmail, other services and future features.

## Windows quickstart

Use Python 3.12+, [uv](https://docs.astral.sh/uv/), Node.js with npm (tested on Node 24) and PowerShell. Start in the repository root.

### Prepare the backend

```powershell
Set-Location backend
uv sync --locked
```

**Before upgrading**, stop the API and back up the database, uploads and outputs together. Follow the [upgrade and recovery guide](.documents/access-and-scheduling.md). The API applies migrations at startup. Set a private, randomly generated `JWT_SECRET_KEY` of at least 32 bytes for stable signing across restarts. An unset key is generated per process. Keep secrets out of Git.

Local inference also needs a compatible `llama-server.exe` and GGUF weights. The optional [Windows build script](backend/build_llama.ps1) uses Git, CMake, MSVC with the C++ workload and optionally CUDA or Vulkan. Review it first. It can install tools, fetch source and remove source files from its build checkout. From `backend/` run `.\build_llama.ps1 -DeviceBackend auto` to build.

```powershell
uv run uvicorn main:app --host 127.0.0.1 --port 8000
```

### Start the console

In another terminal from the repository root run the following commands.

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev -- -H 127.0.0.1 -p 3000
```

Open [the console](http://127.0.0.1:3000/start) or [the API reference](http://127.0.0.1:8000/docs). Administrators and members use the same sign-in page. Existing users can sign in with their current credentials. Invited members choose **Create account** and enter the private code from their administrator.

On an **empty installation**, choose **For myself** or **For my team**. Both create the first administrator and select a getting started guide. Run `uv run python -m database.accounts setup` from `backend` in a separate private terminal. Enter the one-time code within 15 minutes and create your administrator account with your own email and a passphrase of at least 15 characters. You can use DeskLoom on your own or invite members later. See [account setup and recovery](.documents/account-access.md).

As administrator, upload a complete, single-file GGUF in Model Hub. Start it under Runtime, check readiness and try Model Chat. For a first agent, choose a manual trigger and minimal tools. Review Runs and Outputs after it runs.

After setup, [devrun.ps1](devrun.ps1) and [run.ps1](run.ps1) start both services in development or production-build mode. Both default to loopback. Run one API process per database. Startup acquires a local lock and checks for interrupted runs before starting the scheduler.

## Focused verification

Run the [CI checks](.documents/ci.md) from the repository root with Python 3.12, uv, Node 24 and Chrome. The last step uses a production build and disposable accounts. Other scripts under `backend/test` can use local storage or live services.

```powershell
Set-Location backend
uv sync --locked
uv run --no-sync python -m unittest test.ci.migrations test.ci.regression
uv run --no-sync python -m test.test_all_new_tools
uv run --no-sync python -c "from main import app; print(len(app.openapi()['paths']))"
Set-Location ../frontend
npm.cmd ci
npm.cmd run lint
npm.cmd run typecheck
npm.cmd run build
Set-Location ../backend
uv run --no-sync python -m unittest -v test.browser_connections
```
