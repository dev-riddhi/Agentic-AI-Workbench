# Read-only Google Calendar

[Connections](connections.md) · [Access checks](connector-health.md) · [Scheduling](access-and-scheduling.md) · [Roadmap](roadmap.md)

For owner-approved title changes see [Calendar edits](reviewed-automation.md#optional-google-calendar-editor). The agenda connection remains read-only and cannot be reused for editing.

Prepare a local daily agenda from up to three selected calendars. Each agent gets a rolling window of one, three or seven calendar days. **Today only** and **Times only** are the defaults. Connecting a Google account grants no access to any agent.

![Choosing two calendars, a three-day window and optional titles for a scheduled agent](output/playwright/calendar.png)

## Configure a test account

1. Start with synthetic calendars and a dedicated Google Cloud project separate from Gmail and Drive. Enable the Google Calendar API. Configure the consent screen, add a test user as appropriate and create an OAuth web application client. Follow [Google's web server flow](https://developers.google.com/identity/protocols/oauth2/web-server).
2. Register the exact redirect URI `http://127.0.0.1:8000/api/v1/connections/calendar/callback`. Request only the [read-only scopes](https://developers.google.com/workspace/calendar/api/auth) below. Google authorizes the application to read calendars and events across the account. Workbench limits which calendars, days and fields each agent may use.

   - `https://www.googleapis.com/auth/calendar.calendarlist.readonly`
   - `https://www.googleapis.com/auth/calendar.events.readonly`

3. From `backend`, run `uv sync --locked`. This installs `tzdata` for systems without an IANA time zone database. Check the [upgrade guide](access-and-scheduling.md#upgrade-checklist) before updating an existing installation. Generate a dedicated key once in a private terminal.

   ```powershell
   uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```

4. Set `CALENDAR_CLIENT_ID`, `CALENDAR_CLIENT_SECRET` and `CALENDAR_TOKEN_KEY` in the backend process environment. Use the generated value as the token key. Keep secrets out of the frontend, repository, logs and database backups. Preserve the key across restarts. Review Google's [OAuth verification requirements](https://developers.google.com/identity/protocols/oauth2/production-readiness/sensitive-scope-verification) before wider deployment.
5. Start one API process and open `http://127.0.0.1:3000`. Disable Gemini testing, start a local model and choose **Connections → Calendar → Continue to Google**. Return in the same Workbench session. Check the primary calendar account shown after consent.

## Prepare a morning briefing

1. Create a manual agent with all ordinary tools disabled. A Workbench account can connect one Google Calendar account. You can add GitHub to the same agent for a [combined briefing](combined-briefing.md).
2. Select the agent in **Calendar**. Choose calendars and check the displayed time zones. The first selection becomes C1, the second C2 and the third C3. The agent receives these labels. The picker shows calendar names to the owner.
3. Choose the rolling window and permission. **Times only** includes intervals, all-day markers and status. **Times and titles** also allows event names and event references. Events marked private or confidential always omit names and links. Their timing can still be sensitive. Use a dedicated calendar if that timing must remain private.
4. Save access and use **Check access** beside the next run. This checks calendar membership, visibility, access role and time zone without requesting events. Run manually with instructions like these.

   > Call calendar_agenda with day 0. Summarize today's events by calendar and local time. Mark tentative events, all-day items and overlaps. Include the returned citations and note any incomplete results. Never guess missing details.

5. Open the saved run, compare the summary with the calendars and verify the links. A citation such as `2026-03-08 C1.2` identifies the second returned event on C1 for that local date. The link opens the current event in Google Calendar under the browser's signed-in account. A deleted or unshared event can become unavailable.
6. After verifying the manual result, edit the agent and choose a recurring schedule. Workbench timers use **UTC**. For 08:00 in Kolkata, use `Every 1 day at 02:30`. A fixed UTC timer can shift relative to local wall time across daylight-saving transitions. Confirm the displayed next run. The local runtime and API must be available. Review results in run history. This workflow sends no email or invitations.

## Boundaries and recovery

- [Calendar selection](../backend/app/connectors/calendar.py) uses the [calendar list](https://developers.google.com/workspace/calendar/api/v3/reference/calendarList/list). Up to two pages of 100 entries are considered. Hidden, deleted, free/busy-only or unsupported calendars are excluded. Saved references bind the connection, calendar ID and time zone via a digest. A zone change requires reselection.
- The only model operation is `calendar_agenda`. Day zero is anchored at the run's start in each calendar's own time zone. Calendars can therefore have different local dates. The model may follow `next_day` within the saved window. It cannot send calendar IDs, absolute dates or custom queries.
- [Event requests](https://developers.google.com/workspace/calendar/api/v3/reference/events/list) expand recurring instances, order by start time and exclude cancellations. Workbench clips overlapping intervals to local day boundaries. [All-day events](https://developers.google.com/workspace/calendar/api/v3/reference/events) use an exclusive end date. Each calendar contributes up to ten events per day from at most two result pages. A partial flag indicates incomplete coverage. Shared meetings may appear on several calendars. The connector checks an 18-second request budget per operation.
- Workbench requests no descriptions, guests, conference fields or attachments. With titles enabled, Google can return a private title to the backend, which removes it before model input. Titles themselves can contain personal information. Saved answers may repeat them. Tool history holds citation labels and validated event link tokens. Treat link tokens as sensitive identifiers. The model receives citation labels without those tokens.
- [Grant enforcement](../backend/app/features/connections/policy.py) rechecks ownership and version after retrieval. The reader verifies the selected calendars before and after event requests. **Revoke** blocks further requests for the agent. **Disconnect** removes local credentials and grants and requests Google revocation. If unsuccessful, remove access in [Google Account connections](https://myaccount.google.com/connections). Prior results and schedules remain. Pause schedules separately.

## Verification

Run the [focused checks](../README.md#focused-verification) and [browser regression](connector-health.md#repeatable-verification). The [Calendar suite](../backend/test/test_calendar.py) covers consent and scope changes, permissions, time zone changes, both daylight-saving transitions, recurrence expansion parameters, private and cancelled events, bounded reads, revocation and a scheduled briefing with a scripted model. The browser fixture uses synthetic calendars and a seeded event citation.

Before broader use, verify real OAuth and refresh, Google-generated recurring instances, actual event links, private event behavior, remote revocation and summary quality with a dedicated test account and a representative local model.
