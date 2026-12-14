# Reviewed automation

Phase 5 of 5 · [Release checks](release-checks.md) · [Roadmap](roadmap.md) · [Scheduling](access-and-scheduling.md)

Open **Automation** in the sidebar. The review queue contains pending requests for the signed-in owner. History includes approvals, rejections, expired requests and uncertain outcomes. Refresh to pick up scheduled drafts or decisions made in another tab. Every draft and Calendar change needs a separate decision.

![Reviewing a synthetic local email draft](output/playwright/approval.png)

## Prepare a local email draft

1. Open **Draft workflow** and select an agent. Enter one plain email address, a subject and a message containing `{{result}}` exactly once. Workbench replaces that token with the saved answer as plain text. It never evaluates expressions.
2. Optionally enable preparation after successful scheduled runs. This uses the agent’s existing schedule. The current workflow at run completion determines what gets prepared. Leave this off for manual preparation.
3. Choose **Save version**. To reuse one of the last ten versions, copy it into the form and save the change. Versions are immutable. Saving a revision supersedes pending drafts for that agent. Existing approved messages retain their original contents.
4. Choose one of the last ten completed runs, then **Prepare draft**. A workflow version can prepare one draft per run. Save a revised version to correct a rejected or expired draft. Drafts over 32,000 characters, empty results and failed runs are excluded. A scheduled preparation error leaves the original result intact and records a warning in the API log.
5. Verify the recipient, subject and entire body in **Review queue**. Follow **View run** to compare the source. Treat model output and retrieved text as untrusted. Check for private text and misleading claims.
6. Within 24 hours, choose **Reject** or **Approve draft**. Approval makes **Download draft** available here and in History. The plain-text `.eml` file has one recipient, a subject and an unsent marker. Email applications differ in how they open saved messages. There is no mailbox access, remote Gmail draft, send action, automatic delivery or attachment support.

Draft preparation and download work in local-only mode. A schedule may prepare a draft. It cannot approve it or change a calendar.

## Optional Google Calendar editor

The [agenda connection](calendar.md) stays read-only. The owner can separately register an editor. Leave these variables unset to keep editing disabled. Use only a dedicated account with disposable data until [live checks](release-checks.md) pass.

- Set up a separate Google Cloud project and Web OAuth client with Calendar API enabled. Use `http://127.0.0.1:8000/api/v1/connections/calendar_edit/callback` as the exact redirect URI. Start in `http://127.0.0.1:3000/automation`.
- Set `CALENDAR_EDIT_CLIENT_ID`, `CALENDAR_EDIT_CLIENT_SECRET` and a separate Fernet `CALENDAR_EDIT_TOKEN_KEY` privately on the API host. See the [Calendar guide](calendar.md) for key generation. Restart the API. Keep keys, OAuth codes and credentials out of logs and Git.
- Review the [Google scope definitions](https://developers.google.com/workspace/calendar/api/auth) before authorizing. `calendar.calendarlist.readonly` identifies the primary calendar. `calendar.events.owned` grants broad permissions, including creation and deletion of events on owned calendars. The Workbench editor implements only a title change on the primary calendar. This account stays outside the agent connector registry. Agent grants and model calls cannot select this operation.
- Use connected networking and local inference. Open **Calendar edits**, choose **Connect editor** and confirm the intended account. **List upcoming events** checks up to the first 50 [events](https://developers.google.com/workspace/calendar/api/v3/reference/events/list) within 30 days. The editor accepts ordinary confirmed timed events organized by the primary account. It excludes guests, omitted attendee lists, recurring or locked events, private copies, all-day entries and unsupported metadata. Calendar viewers may still see changed titles.
- Select an event and enter its new title. **Prepare change** reads the event again and creates a request valid for 15 minutes. Check the account, event ID, date, time and old and new titles. **Review live update** opens a second confirmation. **Update event** makes the live change. No event times, attendees or descriptions are sent in the [patch](https://developers.google.com/workspace/calendar/api/v3/reference/events/patch).
- **Disconnect** removes local credentials and requests Google revocation. Pending edits for that connection can no longer execute. Reconnecting creates a new identity. Reject the old requests and review any desired change again. Verify upstream revocation in Google, especially after an offline disconnect. A write already accepted for dispatch can finish.

## Decisions and recovery

The [routes](../backend/app/features/automation/routes.py) verify ownership and bind a digest to the request ID, owner, agent where applicable, action type, exact payload and expiry. Clients submit the digest and one decision. Changed fields require a new request. SQLite serializes competing decisions. The [migration](../backend/alembic/revisions/reviewed_actions.py) adds `workflow_versions` and `action_requests`. No existing account acquires write permission.

The [editor](../backend/app/features/automation/calendar.py) rechecks eligibility and account access. It commits a unique claim on the account, event and revision before a write. The [conditional request](https://developers.google.com/workspace/calendar/api/guides/version-resources) carries the reviewed ETag in `If-Match`. No database lock is held while calling Google.

| History state | Meaning and next action |
| --- | --- |
| Draft approved | The local message can be downloaded. It has not been sent. |
| Title updated | Google returned the expected event, exact title and a new revision. |
| Rejected, expired or superseded | The request cannot be approved. Prepare a new version if needed. |
| Event changed | The conditional update failed. Check the latest event before preparing another change. A change detected before dispatch leaves the original request pending for rejection or expiry. |
| Update in progress | Refresh History before acting. Startup recovery marks interrupted attempts as uncertain. |
| Outcome unknown | Never repeat a write automatically. **Check current title** makes a read-only request. If it cannot confirm the title, inspect the provider directly. The original claim remains consumed. |
| Title matches on recheck | The expected title exists on a newer revision. Another editor may have made that change. |

History includes plaintext draft content, addresses, event identifiers, titles and timestamps in the local database. Protect the database and all backup copies. Deleting an agent removes its local workflow versions and draft records. Calendar review history is independent of the agent and remains after editor disconnect. Expiry blocks action and does not erase records. Downloaded files and provider changes must be managed separately.
