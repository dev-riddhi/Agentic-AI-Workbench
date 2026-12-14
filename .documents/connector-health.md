# Check connector access

[Connections](connections.md) · [Backend](backend.md) · [Frontend](frontend.md) · [Roadmap](roadmap.md)

Use **Connections → provider → Agent access → Check access** to verify one agent's saved selection before a run. For local notes, choose a connected folder first. For uploaded files, open **Documents → Search contents → Agent access**. The row shows the permission, next run and time of the last check in your browser's time zone. Check each affected agent separately. For [combined briefings](combined-briefing.md), check each source from its own tab. Two agents using the same account can have different permissions and results.

![A scheduled agent's successful Notion access check using synthetic data](output/playwright/health.png)

## What to do with the result

| Result | Next action |
| --- | --- |
| Selection available | The selected metadata was accessible at the time shown. Content, model readiness and successful execution still need separate verification. |
| Some items unavailable | Check sharing in the source, then use **Edit** to remove or replace unavailable selections. Save and check again. |
| Scan incomplete or folder unavailable | Check the operator's folder approval and location. Reduce the folder size if the scan reached a limit. |
| Host configuration | Ask the operator to verify the client configuration and original token key before disconnecting. |
| Authorization failed | Check the account and consent. If necessary, disconnect and authorize again. Disconnecting removes all grants on that connection. |
| Request denied | Review provider permissions and service restrictions. A denial alone cannot establish that an item was deleted. |
| Couldn’t verify access | Wait before trying again. A timeout, rate limit or temporary provider error can leave the selection unverified. |
| Access paused | Switch off Gemini testing or disable the agent's ordinary tools before checking again. |
| Local-only mode | Hosted checks return `offline` without contacting the provider. Grants can still be revoked. |
| Access changed | Refresh Connections to load the current grant. Another session may have edited or revoked it. |

Checks leave schedules and permissions intact. Pause a schedule separately if it should wait for a repair. Results are snapshots held in the current view. Editing a grant, refreshing the page or switching providers clears them. An agent run still enforces its own permission checks.

## What each check reads

| Provider | What the check reads |
| --- | --- |
| [Uploaded documents](document-search.md) | Read up to eight local Markdown, plain-text, DOCX or [PDF](pdf-search.md) files and compare their digests with the approved revisions. Only [OCR grants](document-retrieval.md) repeat extraction. A missing or changed version requires selection review. |
| [Local notes](connections.md) | Verify the approved folder identity and match saved path digests against a bounded directory scan. Note bodies remain unopened. A limited scan can leave some paths unverified. |
| [Gmail](gmail.md) | Verify the label and, when saved, thread membership using message IDs, thread IDs and labels. An unavailable label also prevents checking its thread. No message bodies or attachments are requested. |
| [Drive and Docs](drive.md) | Check file identity, trash status, supported type, size and download capability. For folder selections, verify the original parent. No media download or Docs content request runs. |
| [Slack, Teams and Jira](work-connectors.md) | Resolve the channel or project ID and check eligibility. No message history or issue search runs. |
| [OneDrive and OneNote](work-connectors.md) | Resolve the file or page ID and check metadata and link format. No content download runs. |
| [GitHub](github.md) | Verify app permissions, installation access and selected repository identities. No issue or pull request query runs. |
| [Calendar](calendar.md) | Verify selected calendar identities, visibility, time zones and event access roles using the calendar list. No events are requested. |
| [Notion](notion.md) | Check page metadata, trash state and data source membership for rows. Metadata responses can contain titles and properties. The check makes no block reads. |

Hosted checks contact the provider and can renew credentials. No check invokes a model, writes a run record, or starts background polling. Opening the regular picker can still load its usual inventory. The check response omits names, IDs, provider error text, credentials and source content.

## API and implementation

The owner obtains the grant's `version` from `GET /api/v1/connections`. Send `POST /api/v1/connections/{connection_id}/grants/{agent_id}/check` with the JSON body `{"version":"<grant UUID>"}`. The server determines the provider and resources from the saved grant. There is no provider-specific prefix on this endpoint.

The [route](../backend/app/features/connections/routes.py) returns a private, non-cacheable response. The [health service](../backend/app/features/connections/health.py) checks both owners and the version before checking the selection and again after the request. A missing or foreign grant returns 404. A replaced version returns 409. Changes to inference mode or agent tools suppress the previous result.

A completed check returns `status`, `missing`, `checked_at` and `next_run_at`. Interpret `missing` only for `missing` status. A zero count during a provider failure does not establish access. The [shared UI](../frontend/app/connections/agent-access.tsx) maps these states to actions and discards results when the grant changes. This change needs no schema migration.

## Repeatable verification

Run the [focused backend and frontend checks](../README.md#focused-verification) first. The backend tests use synthetic fixtures to cover all eleven providers, metadata-only requests, inaccessible selections, owner isolation, configuration, authorization, temporary failures, paused access, stale versions and changes during a request.

The [browser fixture](../backend/test/browser_connections.py) requires a production frontend build configured for the loopback API on port 8000, Node, Chrome and the Playwright CLI installed by `npm ci` in `frontend`. See [continuous integration](ci.md). From the repository root, run the following after building the frontend.

```powershell
Set-Location backend
uv run python -m unittest test.browser_connections
```

The fixture starts Next.js and FastAPI on temporary loopback ports with a disposable SQLite database and scheduler startup disabled. [Playwright](../backend/test/connections.js) redirects browser API traffic to the fixture and blocks other origins. The test searches uploaded files, edits and revokes access, and opens a saved reference before and after deletion. It evaluates all three [briefing previews](briefing-preview.md) with a scripted model, then grants, checks and revokes permissions for all eleven providers. It edits selections and verifies that changing a reviewed source hides the save button. It also checks error handling for a temporary outage, rejected authorization and a missing Notion page at phone width. It confirms a paired grant, checks that changing scope requires confirmation again and verifies that Calendar still works after GitHub revocation. It checks the mobile Calendar and GitHub pickers and saved Calendar, GitHub and Slack links. In local-only mode, it checks that hosted editors are hidden while disconnect remains available. The fixture uses synthetic accounts and simulated providers. Live consent and model output quality remain separate checks.
