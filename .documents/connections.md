# Connections and local notes

[Backend](backend.md) · [Console](frontend.md) · [Roadmap](roadmap.md)

An operator can give a local agent a short list of Markdown and plain text files. The agent can find titles or read excerpts and cite specific lines. The source stays in its original folder. A separate connection is needed for each approved folder. Local notes use no background index, sync job or external account. [Gmail](gmail.md), [Drive and Docs](drive.md), [Notion](notion.md), [Calendar](calendar.md) and [GitHub](github.md) are separate optional providers.

Use [Check access](connector-health.md) beside an agent to verify its saved selection before a scheduled run. The same control is available for Gmail, Drive, Notion, Calendar, GitHub and the [five work connectors](work-connectors.md).

![Selecting two notes for a scheduled agent in the disposable workspace](output/playwright/connections.png)

## Try a shift handover

1. Stop the old API process and back up `backend/database/app.db` before upgrading. Start the backend normally. [Startup](../backend/database/database.py) applies the [local_notes migration](../backend/alembic/revisions/local_notes.py) after `access_schedule`. It creates two empty tables. Existing agents receive no permissions. Leave Gemini testing mode off and start a local model.
2. Create a dedicated local folder outside application storage. Add `Handover.md` with two lines such as “Open issue — printer offline” and “Next shift — check the service ticket”. Use UTF-8 and synthetic data. An Obsidian folder works as a directory of plain files. The adapter does not interpret plugins, front matter, embeds or links.
3. Sign in as the intended owner. Open **Connections → Set up a local folder** to find the account UUID. On the API host, put the following JSON in `backend/database/notes-folders.json`. Replace both placeholders. Merge into the existing object if other accounts already have approvals.

```json
{
  "<account UUID>": {
    "Shift notes": "D:/WorkbenchSamples/Shift"
  }
}
```

4. Keep this file private and writable only by the host operator. The default path is ignored by Git. For a separate configuration file set `WORKBENCH_NOTES_CONFIG` to its absolute path before starting the API. Use an absolute local directory and a 1–64 character alias starting with a letter or number. Use ASCII letters, digits, spaces, underscores and hyphens. Changes to the JSON take effect on the next lookup.
5. Create a manual agent with a local model and **all ordinary tools off**. Use the instructions below. In Connections, click **Refresh → Connect Shift notes**. Select that agent, check `Handover.md`, choose **Search and read text** and save. The default **Search titles only** allows listing and matching relative names.
6. Run the agent. Open its saved run and expand **Notes read during this run**. Compare the answer with the numbered excerpt. The list records successful reads. A model can still omit or misstate citations.

> Find Handover.md using notes_search. Use notes_read with the returned note ID, revision and line. Summarize unresolved issues and the next step. Cite the file name and line numbers for each claim. If you cannot read the source, say so.

## What access means

| Decision | Behavior |
| --- | --- |
| Host approval | A folder is approved for the account, including owner access to all eligible notes in that folder. Use a dedicated folder. Never include credentials, uploads, outputs or untrusted writable trees. This assumes a trusted local filesystem and host operators. |
| Connection | The browser submits an alias. The server resolves it against the authenticated owner's configuration and binds the connection to the path and directory identity. The browser never supplies a host path to a file operation. Removing approval suspends reads. Restoring the same folder can resume them. A different directory requires disconnecting and connecting again. |
| Agent grant | Each agent can use one folder and up to 32 selected paths. Grants apply to manual and scheduled runs. A replacement file at the same relative path is covered. A rename needs a new selection. Enabling another tool or switching to Gemini pauses notes access. |
| Revoke or edit | **Edit** to narrow a selection or permission. **Revoke** removes one grant. **Disconnect** deletes the connection and its grants. Check affected schedules in the confirmation. Schedules keep running. Reconnecting starts with no grants. |
| Data already read | Changes block subsequent tool dispatches. An in-flight read, a model's current context, a displayed excerpt and saved answers cannot be recalled. Results and generated outputs may contain note text. Manage them separately. Owners can still check citations after revoking an agent while the folder remains connected. |

## Execution and storage

The [API](../backend/app/features/connections/routes.py) returns folder aliases, availability, owned agents, next runs and grants. Use Refresh to reload host approvals and rescan the selected folder. If a source is unavailable, check the account UUID, path, permissions and directory identity. An empty folder is a valid connection.

The [runtime](../backend/app/runtime/agent_runtime.py) adds schemas for granted actions to the run's tool list. The [policy](../backend/app/features/connections/policy.py) binds the execution to the owner, agent, connection and grant version. It rechecks the database and host on every call. Replacing a grant invalidates the old run's access even if the same permissions are selected again. Notes are treated as untrusted model input. No ordinary tools are available in a notes-enabled run.

The [adapter](../backend/app/connectors/local_notes.py) bounds each scan to 2,048 entries, eight nested directory levels and 256 candidate files. It excludes dot names, hidden Windows entries, symbolic links, reparse points and multiply linked files. Each `.txt` or `.md` file must be at most 128 KiB. A partial listing calls for a smaller folder. Scans are synchronous and intended for small local collections.

- `notes_search` uses a literal, case-insensitive query and returns at most five results per page. Title-only matches contain the relative title and opaque ID. Read-enabled search includes content matching, a revision digest and the first matching line. An empty query lists selected notes.
- `notes_read` requires an ID and revision from search. Each excerpt starts at a one-based line and contains up to 40 lines and 2,400 characters. Long lines may be clipped. The adapter reports truncation. Token usage varies by tokenizer.
- The existing action record stores the execution, tool decision, matched IDs and source references for successful reads. Connector arguments and raw excerpts stay out of tool history and tool events. Final model responses follow the existing output retention rules.
- The [source viewer](../frontend/components/note-sources.tsx) fetches plain text on expansion and checks the original revision. A changed, missing or disconnected source is unavailable. No historical copy of the note is kept.

## Verification and next work

Run the [focused checks](../README.md#focused-verification). The [connector suite](../backend/test/test_connections.py) uses disposable SQLite, generated accounts and a scripted model in the real runtime. It checks isolation, title-only access, Unicode, repeated names, empty and invalid files, stale revisions, selection changes, bounded reads, deletion, switching mode, revoked grants between turns and citation history. Browser checks used a production frontend and synthetic data, including a seeded citation. Validate the prompt with your chosen GGUF before scheduling a workflow.

See the [Gmail pilot](gmail.md) for Google consent, credential storage and provider limits. Use separate agents for notes, mail, Drive and Notion. [Calendar and GitHub](combined-briefing.md) can share an agent. No send or draft operation is included.
