# Read-only Notion

[Backend](backend.md) · [Local notes](connections.md) · [Gmail](gmail.md) · [Drive and Docs](drive.md) · [Roadmap](roadmap.md)

Use a dedicated workspace with synthetic pages. The operator enables a Notion OAuth connection, the owner chooses what to share with Workbench in Notion, then the owner selects up to six individual pages or database rows for an agent. Connecting alone grants no agent access.

![Scheduled agent with a page and one row selected from a Notion database](output/playwright/notion.png)

## Configure the API host

1. Create a dedicated public OAuth connection using the [Notion authorization guide](https://developers.notion.com/guides/authorization/overview). Enable only **Read content** under [capabilities](https://developers.notion.com/reference/capabilities). Check this in the Notion dashboard before connecting. Workbench cannot enforce the dashboard configuration. Keep the client secret on the backend.
2. Register the exact redirect URI `http://127.0.0.1:8000/api/v1/connections/notion/callback`. This pilot requires loopback support. Use the UI at `http://127.0.0.1:3000` in the same browser session. If the provider rejects the redirect, leave the pilot disabled until an appropriate deployment is configured.
3. Set `NOTION_CLIENT_ID` and `NOTION_CLIENT_SECRET` in the backend process environment. Generate a separate Fernet key once and store it privately as `NOTION_TOKEN_KEY`. From `backend`, run the following command in a private terminal.

   ```sh
   uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```

   Keep the key across restarts and separate from the database and source tree. Changing the client ID or key makes existing credentials unreadable. No additional migration or dependency is needed on top of the Drive pilot.
4. Restart the API as a single process. Turn Gemini testing off and start a local model. Open **Connections → Notion → Continue to Notion**. Select the test workspace and share only the pages and databases needed. [Sharing a parent can expose descendants to the connection](https://developers.notion.com/guides/authorization/overview). Review the workspace name on return.

## Try a cited summary

1. Create a manual agent with ordinary tools disabled. Each Workbench user can connect one Notion workspace. Each agent can use one connection across all providers.
2. Choose the agent in **Connections → Notion**. Search titles or browse pages. Open a database to select individual rows. Check the selected names and next scheduled run. New rows and child pages require separate selections.
3. Save **Search titles only** to list and match selected page titles. This permission makes no block requests. To summarize page content, choose **Search and read text** instead. Row reads cover the page body. Workbench excludes non-title database properties from model input.
4. Run the agent with instructions like the following.

   > Use notion_search to find Launch brief. Check next_page if necessary. Use notion_read with the returned page_id, edited and line. Summarize the next milestone and its owner. Cite the page title and extracted line numbers. Report any missing information or partial results.

5. Open the saved run. **Notion pages read during this run** links to the first block of each excerpt in Notion and shows the edit time and extracted lines. Check the claims yourself. A successful read does not establish that the answer is accurate. The link opens the current page under the viewer's Notion permissions.

## Access changes and retention

- **Edit** narrows or expands a grant for subsequent runs. **Revoke** removes that agent's grant. **Disconnect** deletes the local connection and all its grants and attempts [remote token revocation](https://developers.notion.com/reference/revoke-token). If this fails, remove the connection in Notion. Reconnecting starts without grants.
- Manual and scheduled runs share permissions. Revocation blocks further tool calls. It cannot retract text already returned to the model. Schedules and prior results remain. Pause schedules separately when needed.
- Workbench stores encrypted credentials, selected IDs and grant metadata. Tool history includes matched IDs and read references with titles, edit times, page and block IDs and line ranges. Tool arguments and raw excerpts stay out of that history. Saved prompts and final answers can contain sensitive text.
- Pages are read on demand. Edits to a selected page are included on future reads. A row must remain in its selected data source. An ordinary page is selected by ID and can remain accessible after a move if still shared. Remove the grant to stop access.

## Implementation and limits

| Component | Behavior |
| --- | --- |
| [Consent](../backend/app/connectors/consent.py) and [credentials](../backend/app/connectors/notion_oauth.py) | Single-use state and callback ticket bound to provider, owner and session. The ten-minute flow expires on API restart. The backend exchanges the code and binds encrypted tokens to the client, owner, provider and connection. On a 401 it attempts one token rotation per operation, checks workspace and bot identity and retries once. |
| [Owner picker](../frontend/app/connections/notion-picker.tsx) | The owner's title filter goes to [Notion search](https://developers.notion.com/reference/post-search). A database entry represents a data source. Opening it [queries rows](https://developers.notion.com/reference/query-a-data-source) in batches of 25. Search results may lag recent sharing changes. The API may return other properties to the backend. Only selection metadata reaches the picker. |
| [Agent policy](../backend/app/features/connections/policy.py) | The run starts with a grant snapshot. Workbench checks ownership, grant version, allowed tools and local inference mode before use and rechecks access after retrieval. The agent cannot browse the workspace. |
| [Page reader](../backend/app/connectors/notion.py) | `notion_search` tests a literal query locally over two selected pages per call. An empty query lists titles. `notion_read` requires the selected page ID and matching edit time. The reader checks sharing, trash status, row membership and edit time around retrieval. Edit times can signal a change. Workbench keeps no immutable revision. |
| [Block traversal](https://developers.notion.com/reference/get-block-children) | Extract supported text including headings, lists, to-dos, quotes, code and table cells. Skip child pages, child databases, synced blocks and attachments. Stop after five block requests per page, 100 blocks, three nested levels below the root or 100,000 characters. Return up to 40 lines and 2,400 characters per read. Treat `skipped` and `truncated` as incomplete coverage. |
| Transport | The backend pins [Notion-Version](https://developers.notion.com/reference/versioning) to `2026-12-01`. It caps JSON responses at 1.5 MB, uses five-second HTTP timeouts and checks an 18-second budget before starting page requests. For [rate limits](https://developers.notion.com/reference/request-limits), follow the displayed retry delay or try fewer pages. |

## Verification

Run the [focused checks](../README.md#focused-verification). The [Notion suite](../backend/test/test_notion.py) uses a disposable database, simulated provider responses and a scripted model in the agent loop. It covers consent replay, token rotation, disconnect during renewal, ownership, row moves, missing pages, bounded reads, grant changes during retrieval and citation retention.

Browser checks used a production frontend with simulated consent, a synthetic workspace and a seeded run. Before wider use, verify the redirect, token refresh, remote revocation, real page and database response shapes, block links and summary quality with a dedicated test integration and a representative local GGUF model.
