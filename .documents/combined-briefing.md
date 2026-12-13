# Calendar and GitHub morning briefing

One local agent can check today's meetings and recent issue and pull request updates in the same run. Calendar and GitHub are the only supported pair. Existing agents keep their previous access until the owner explicitly adds a second source.

![Review of two synthetic repositories and one calendar before saving](output/playwright/briefing.png)

Try the [briefing preview](briefing-preview.md) with sample data first. You can evaluate source coverage and citations without granting access.

## Try it manually

1. Follow the [upgrade checklist](access-and-scheduling.md#upgrade-checklist) before starting the updated API. Set up [Google Calendar](calendar.md) and [GitHub](github.md) with dedicated test accounts. Use local inference and a manual agent with all ordinary tools off.
2. Under **Connections → Calendar**, choose the agent, one calendar, **Today only** and **Times only**. Save and check access. Event links require title access and eligible events.
3. In **GitHub**, choose the same agent, a repository, **Last 24 hours** and **Metadata only**. Review both lists, time windows, permissions and the agent's next run. Confirm that the agent can combine the sources and choose **Save access**. Either provider can be added first.
4. Check access in each tab. The check only covers that tab. If a saved name cannot be resolved, check the original source and refresh, edit or revoke its selection. Saving a pair requires both lists to be visible.
5. Try the following agent instructions and open the saved run to check the answer and links.

> Prepare my morning briefing. Use calendar_agenda for day 0. Preserve time zones and tentative and all-day events. Use github_digest starting with slot 1 and follow next_slot. Separate open reviews from drafts and issues. Cite event references when supplied and use owner/repository#number for GitHub. If one source fails, summarize the other and say what you could not check.

6. After checking the manual run, set the schedule. For example, `Every 1 day at 03:30` runs at 09:00 in Kolkata. The scheduler uses UTC. Calendar uses each calendar's local date and the digest looks back from the same run start. Leave enough tool calls for the agenda, each repository and a final model turn. Results stay in Workbench.

## Read the source checks

The local model chooses which tools to call. A [runtime summary](../backend/app/features/connections/briefing.py) at the end of each completed paired answer shows the last check of today's agenda and each repository digest. Repository numbers follow the saved selection order. Later calendar days and individual description reads fall outside this summary.

| Example | Meaning |
| --- | --- |
| Calendar today — no events | The agenda returned successfully with no events and no partial flag. Times-only events still count. |
| GitHub — repo 1 no updates, repo 2 not checked | Only the first digest returned an empty result. The model skipped the second. |
| Partial | A provider limit or incomplete response may have excluded results. |
| Unavailable | Configuration was missing or the request failed, including a change to access. Check permissions before retrying. |

A completed run can have incomplete coverage. Review the checks alongside the model's claims. Saved answers and local output files can include text from both sources. Titles, descriptions and tool arguments are excluded from connector audit metadata. Links open the current event or GitHub item under the browser's signed-in account.

## Change or remove access

- Edit a source from its tab. Confirm the pair again when saving. Revoking a grant leaves the other source, scheduled trigger and saved results in place. Disconnecting an account removes that account's grants across agents. Pause the schedule separately if needed.
- A run starts with a fixed set of tools. The [policy](../backend/app/features/connections/policy.py) checks each request against its own connection and version before and after provider work. A later grant only becomes available on a new run. Revocation cannot erase information already returned to a model.
- The [catalog](../backend/app/features/connections/routes.py) includes the provider and version for each grant. When adding the second source, put the existing grant's `version` in the new request's `companion_version` field. When editing either paired source, send its own `version` and the other grant's `companion_version`. A stale or incomplete pair returns HTTP 409. Refresh and review both selections. Single-source callers can omit both fields.
- The [SQLite migration](../backend/alembic/revisions/combined_briefing.py) changes the primary key of `agent_grants` to `(agent_id, connection_id)`. It copies existing rows, including resource lists, actions and versions, and leaves credentials untouched. Startup applies it automatically. Downgrade refuses to drop a second grant. For recovery restore matching code, database and files from a backup.

## Verification

[Offline tests](../backend/test/test_briefing.py) use temporary databases, synthetic provider responses, a scripted model and the real run and scheduling paths. They cover migration, simultaneous first grants, stale edits, owner isolation, unsupported combinations, in-flight revocation, paused access, coverage and citations. The [browser regression](connector-health.md#repeatable-verification) checks the review screen, narrowing, independent revocation and saved links. Live Google and GitHub authorization and the quality of a specific local model require a separate trial.
