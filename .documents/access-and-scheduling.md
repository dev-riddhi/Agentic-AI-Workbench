# Account access and scheduled execution

[Architecture](backend.md) · [Console](frontend.md) · [Original assessment](review.md) · [Next milestones](roadmap.md)

This change targets **one API process on a trusted workstation**. It adds account ownership, administrator controls, session revocation and durable scheduling decisions. Keep using non-sensitive data. The application still shares an operating system account, a local inference server and one SQLite file.

## Upgrade checklist

1. Stop the API and let active runs finish. Back up the entire database directory, uploads, outputs and any custom storage roots together. Keep the previous application revision. Check that the backup can be restored in a separate directory.
2. From `backend/`, install the locked dependencies and run `uv run python -m database.seed`. This runs the migrations and sets a new password for `admin@example.com`. The prompt requires at least 12 characters. For automation, supply `ADMIN_PASSWORD` only to the seed process. Each seed resets this account and revokes its sessions. Verify this is the intended account on an existing installation.
3. Use a private random `JWT_SECRET_KEY` of at least 32 bytes in the API environment. Omitting it generates a per-process key, so access tokens need renewal after a restart. Follow the [quickstart](../README.md) and sign in again. Existing accounts initially have operator access. The seed grants administration to the bootstrap account.
4. Review existing accounts and replace any shared passwords before allowing access. Confirm the model file and provider. The migration switches hosted testing mode off. Only an administrator can opt the installation back into Gemini. That choice applies to all accounts.
5. Re-upload verified legacy documents as the intended owner and reattach them. Old documents and notifications without an owner stay in storage and are hidden. No ownership is inferred from a filename, email address or an old association. Existing outputs remain associated through the owning agent. Records without an owning agent stay hidden. See [output isolation](output-isolation.md) for older files, shared references and conflicts.
6. Review each existing timer, provider and tool assignment. Legacy timers have no next run until the owner explicitly saves the schedule. Supply a future UTC date for a one-time task. Confirm the next run on the agent card. A manual launch does not advance a timer.

**Recovery.** Both startup and the seed invoke [the same migration runner](../backend/database/database.py). The tracked SQLite baseline accepts the previous local revision marker and checks required columns before adopting existing tables. An unexpected revision or incomplete schema should stop the upgrade. Keep the error for review and inspect a copy of the database. Avoid manually stamping a failed migration. To roll back, stop the service and restore the previous code, database and files together. Changes after the backup require separate reconciliation.

## Access matrix

| Capability | Signed-in operator | Administrator |
| --- | --- | --- |
| Agents, runs, actions, outputs and conversations | Own resources | Own resources |
| Uploaded documents, file tools and notifications | Own account | Own account |
| Model catalog, runtime health and own activity | Read | Read |
| Models, inference tests, logs and scheduler controls | Restricted | Manage |
| Directory and shared settings, including hosted inference | Restricted | Manage |
| Profile and current session | Own session | Own session |

The API checks the account on each authenticated request. A missing or expired session returns 401. Administrator-only operations return 403 to operators. Private resources outside the account return 404. The UI waits for `/users/me` and uses the returned role. The JSON endpoints still accept credentials or a refresh token directly. [Browser sessions](core-reliability.md) rotate a scoped cookie. Rotation preserves the original seven-day expiry.

Access tokens carry a session ID. New refresh tokens are stored as digests. Rotation revokes the previous session in the same transaction that creates the next one. Logout and password changes revoke the corresponding sessions. Notification subscriptions are per account and reconnect after about a minute to recheck credentials. Clients discard their notification list on account changes. A running job or already open response can outlive a session.

## Scheduling contract

- All input clock values are UTC. The API returns `next_run_at` with a `Z` suffix or null. A null value means no upcoming occurrence.
- `Once on 2027-01-15 at 09:00` runs at most once for that instant. Past dates, invalid clocks and mismatched trigger types fail validation.
- `Every 2 hours at 09:15` starts at the next 09:15 UTC, today or tomorrow, then repeats from that scheduled time. Intervals are 1 through 365 hours, days, weeks or months. Month arithmetic clamps to the last valid day and uses that day for the next increment.
- [Dispatch](../backend/app/runtime/schedule_dispatch.py) polls due entries ordered by time, independently of the agent list page. One poll considers up to 32 entries. Manual, streamed and scheduled work share four execution slots. A scheduled occurrence remains due when the slots are full. The process allows one active run per agent across synchronous, streaming and scheduled entry points.
- A conditional update checks that the schedule and due time still match. The next time and the unique `(agent_id, scheduled_for)` claim commit together before work starts. Missed intervals coalesce into one run. The claim stores the execution ID used by history and outputs.
- The console sends the execution ID with each [stop request](agent-streams.md). The agent endpoint signals the matching worker and returns `stopping`. The worker checks cancellation during model and read-only tool waits and between other operations. Confirm the final outcome in history. Pausing the scheduler leaves active work running.

**Delivery limitation.** A claim records a dispatch decision. A crash after commit can leave an unexecuted or partially completed run. There is no automatic replay. [Startup recovery](run-recovery.md) flags unresolved claims and running markers. The owner must review all interruptions on that agent before another run. Check side effects and the next scheduled time first. A local lock enforces one API process per database.

## Verification and remaining work

Run the [focused checks](../README.md#focused-verification) from the repository root. [Access and scheduling tests](../backend/test/test_access_and_schedule.py) isolate SQLite and file storage. They cover schema adoption and rollback, session rotation, role restrictions, private resources, notifications, provider selection, UTC validation, competing workers, cancellation and restart behavior. The five supplemental tool and persistence scripts were run separately in a temporary backend copy with synthetic fixtures.

| Check | Result on this branch |
| --- | --- |
| Backend unittest modules | 33 passed, including concurrent claims and a stale poll after a manual override |
| Temporary backend copy | File tool boundaries, output sync, active registry, table sync and notification scripts passed |
| Console | TypeScript and production build passed. ESLint still reports six errors and 15 warnings across agent detail, Documents, Model Hub, Outputs, the theme switch and tool constants |
| Headless browser with synthetic accounts | Verified sign-in, operator profile, restricted navigation, live delivery, sign-out and an empty notification list for the next account. Final sidebar and header copy changes were build-checked separately |

No live model inference, external account access, load test or migration of the working database was performed.

See [remaining work](remaining-work.md) for current limits on browser sessions, file permissions, network access, resource budgets and connector verification.
