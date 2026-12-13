# Google Drive and Docs

[Connections](connections.md) · [Gmail](gmail.md) · [API](backend.md) · [Roadmap](roadmap.md)

Use a dedicated test account containing synthetic files. An operator connects Google Drive, selects up to six files for an agent, and chooses title search or text access. The local model can use text from approved files to write a cited summary. Opening a saved run shows which versions and lines were read.

![Choosing a document and two files from a folder for a scheduled agent](output/playwright/drive.png)

## Consent boundary

Google's `drive.readonly` permission lets Workbench view and download files across the connected Drive account. **Workbench enforces the narrower file selection for each agent.** The permission allows the server to browse folders and use both the Drive and Docs read endpoints. No Google write scope is requested.

Google classifies this permission as restricted. Review [Drive scopes and verification requirements](https://developers.google.com/workspace/drive/api/guides/api-specific-auth) before handling private data or distributing the app. Use a separate Google Cloud project from Gmail. Google explains that [revocation can invalidate tokens across the project](https://developers.google.com/identity/protocols/oauth2/web-server#tokenrevoke). Workbench rejects an identical Gmail client ID but cannot establish that two different clients belong to separate projects.

## Set up the workstation

1. In a dedicated Google Cloud project, enable **Google Drive API** and **Google Docs API**. Configure consent and add your test user where applicable. Create a web application OAuth client. Register the exact redirect URI `http://127.0.0.1:8000/api/v1/connections/drive/callback`.
2. Supply `DRIVE_CLIENT_ID` and `DRIVE_CLIENT_SECRET` to the API process. Set `DRIVE_TOKEN_KEY` to an independent Fernet key. Keep credentials and the key in a private host secret store, outside source control and frontend configuration. Back up the key separately from SQLite. A missing key disables access.
3. Start one API process and the console using the [repository guide](../README.md). Start the console at `http://127.0.0.1:3000` and keep the API at `http://127.0.0.1:8000`. Use that exact console origin so the callback returns to the initiating login session. Keep request headers, query strings and bodies out of logs.
4. Turn Gemini testing off, start a local model and open **Connections → Drive & Docs → Continue to Google**. Confirm the intended account and permission. A connection alone gives no agent access.

For a disposable session, run these commands from `backend/` after supplying the client ID and secret. The key generation line is for a new temporary configuration. Omit it when using a persistent key.

```powershell
uv sync --locked
$env:DRIVE_TOKEN_KEY = uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
uv run uvicorn main:app --host 127.0.0.1 --port 8000 --no-access-log
```

The pilot reuses the encrypted credential field introduced with Gmail. Upgrading from PR #5 needs no new database migration. Older installations should follow the [backup and upgrade instructions](access-and-scheduling.md).

## Try a cited summary

1. Create an agent with ordinary tools switched off. An agent can use one connection at a time. Revoke any previous grant first.
2. Select the agent in **Drive & Docs**. Browse **My Drive**. Check individual files or open a folder and click **Add this folder**. Review the selected names below the picker. Remove any files you do not want to share.
3. **Search titles only** gives the agent names, IDs and version metadata. **Search and read text** also allows content matching and reading excerpts. Save the grant. It applies to manual and scheduled runs.
4. Run a task like the one below. Open the saved run and compare the summary with **Drive sources read during this run**. These are successful tool reads. Review model citations for accuracy.

> Use drive_search to find the term launch in the selected files. Follow next_page when present. Use drive_read with each matching file ID, version and starting line. Summarize decisions and open issues. Cite each claim with the title, version and extracted line numbers. Identify missing or truncated material.

| Selection | What happens later |
| --- | --- |
| Individual file | The grant follows its ID through renames and moves while Drive permits access. Replacing it with another file of the same name gives no access to the replacement. |
| Add this folder | Saves a snapshot of the supported direct files with their parent folder ID. Each file must still belong to that folder. New files and nested folders require a new selection. For multi-page or larger folders, choose individual files. |
| Updated file | Edits are included. A read requires the version returned by search. If it changes before or during retrieval, search again. |
| Deleted, trashed or restricted file | The reader skips unavailable matches or reports a failed request. Edit the selection to remove unavailable entries. |
| Revoke or disconnect | Revoking an agent blocks subsequent calls. Disconnect removes the local credential and all grants on that connection, then requests Google revocation. If Google cannot confirm removal, use [Google Account connections](https://myaccount.google.com/connections). Schedules, previously returned text and saved answers remain. |

## Data flow and limits

- The [shared account routes](../backend/app/features/connections/account_routes.py) use provider-specific redirects, one-use state and tickets and authenticated session checks. Google flows also use PKCE. The [credential layer](../backend/app/connectors/google_oauth.py) binds encrypted data to the owner, connection, client and provider. Gmail and Drive use separate environment variables. Restarting the API expires in-progress consent flows.
- The [file picker](../frontend/app/connections/drive-picker.tsx) browses 30 items per page. The [selection API](../backend/app/features/connections/drive_routes.py) rechecks ownership, download permission, file type and parent membership. Shortcuts, PDFs, Sheets, Slides, shared-drive browsing and recursive folder grants are outside this pilot.
- The [reader](../backend/app/connectors/drive.py) checks up to three selected files per search page. It matches literal case-insensitive text locally. Model queries are never forwarded as Google search expressions. Empty queries list selected names. Reads are on demand with no background index.
- The [Docs API](https://developers.google.com/workspace/docs/api/reference/rest/v1/documents/get) provides body text across [nested tabs](https://developers.google.com/workspace/docs/api/how-tos/tabs). Tab names appear as bracketed headings. Paragraphs and table cell text count towards extracted lines. Images, comments, suggestions, headers and footnotes are omitted. Plain text and Markdown downloads must be UTF-8.
- Each file is limited to 256 KiB of extracted text. Each Google JSON response is capped at 2 MB. One read returns at most 40 lines and 2,400 characters. HTTP operations use five-second timeouts and each Drive operation has an 18-second budget for starting requests. Retry rate limits later.
- The runtime checks the grant again after Google responds. Tool history records file identifiers, source titles, versions, extracted line ranges and outcomes. It omits raw tool queries and excerpts. A final summary or generated output may reproduce content. Drive links open the **current** file under Google's own access controls. Workbench keeps no historical file copy.

## Verification

Run the [focused checks](../README.md#focused-verification). The [Drive tests](../backend/test/test_drive.py) use temporary accounts, SQLite, simulated provider responses and a scripted model inside the real agent loop. Cases include legacy Gmail credentials, cross-provider consent, cross-user isolation, title-only access, folder changes, download restrictions, nested tabs, tables, malformed text, stale versions, revocation during retrieval and source history.

Browser verification used a production build and a disposable backend with simulated Google consent and synthetic files. It covered individual and folder selection, editing, revocation, disconnect and a seeded run link. Live OAuth, actual Google documents and GGUF citation quality still require a test-account trial.
