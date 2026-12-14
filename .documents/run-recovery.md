# Reviewing interrupted agent runs

[Run history](run-history.md) · [Access and scheduling](access-and-scheduling.md) · [CI checks](ci.md)

An **Interrupted** run has no confirmed result. It might have stopped before the first model call or after a tool wrote a file. Workbench keeps that agent on hold across restarts. Other agents can still run.

If you lost a browser connection, [check the execution ID](agent-streams.md) first. A run can finish before its result reaches the browser.

## Before releasing a hold

1. Open **Agents → Interrupted runs → Review run**. The list shows your five oldest pending reviews and a total. Review each interruption for the affected agent.
2. Check **Outputs**, the files in `backend/outputs` and any affected services. Use the execution ID and time when available. A file can exist without a link in history. If an effect is uncertain, leave the review open.
3. Check the agent's current timer. After the final review, a later occurrence that is already due can start on the next scheduler poll. Change the agent to manual first if it should stay unscheduled.
4. Choose **Mark reviewed → Confirm review**. Cancel leaves the hold in place. Refresh after an uncertain response. The saved record stays interrupted with a review time.
5. Start a new run separately only if you need one. Check the current instructions, permissions and prompt first. A consumed one-time occurrence stays consumed. Review never resubmits an interrupted prompt or reverses an earlier effect.

![Synthetic interruption with the review button, output checks and upcoming schedule](output/playwright/run-recovery.png)

## How recovery works

| Point of interruption | What the next startup does |
| --- | --- |
| Before a schedule claim commits | The occurrence remains eligible if the schedule still matches. |
| After the claim, before registration | Creates a review using the claim's execution ID and scheduled time. Execution details may be unavailable. |
| After manual or scheduled registration, before the result commits | Uses the marker's start time and initial [run context](run-history.md). A matching claim and marker produce one review. The marker contains no prompt, tool results or model responses. |
| After the result commits | Keeps the existing outcome. The transaction that saved it also removed the matching marker. |

[Startup](../backend/main.py) obtains exclusive ownership before migration and [reconciliation](../backend/app/runtime/recovery.py). It checks claims against actions for the same agent and execution, saves interruptions and clears stale activity in one transaction before starting the scheduler. It skips deleted agents. Older running rows can lack execution IDs. When a legacy row and unmatched claims exist for one agent, the claims supply the reviews because the row cannot identify a separate execution. An isolated legacy row gets a review with an unknown execution ID.

The [runtime](../backend/app/runtime/agent_runtime.py) rejects work before inference if it cannot persist the start. After a worker exception or unconfirmed save, it tries to reconcile that execution alone. If storage remains unavailable, restore database access and restart the API. Keep the live answer if you see a history warning. Startup cannot reconstruct an unsaved answer or every tool call.

## Capacity and API behavior

- A workstation shares four active agent slots across manual, streamed and scheduled work, with one slot per agent. Saturated scheduled work remains due for another poll. The limit covers agent execution, excluding chat, downloads and open HTTP connections.
- `GET /api/v1/agents/dashboard` returns `review_count` and `review` for the current owner. Run detail includes `reviewed_at` and the agent's current `next_run_at`. The latter can change after the page loads.
- The owner submits `POST /api/v1/agents/{id}/actions/{action_id}/review` with `{"acknowledge":true}`. The update applies once to a pending interruption. A stale review returns 409. The last pending review releases the agent. The original claim stays in place.
- Synchronous starts return 409 for an active or held agent, 429 at capacity and 503 on registration failure. A stream can return an `error` event before `agent_started`. Check its status and message.

## Upgrades and limits

Stop the API and [back up the database, uploads and outputs](access-and-scheduling.md) together. Startup applies [run_recovery](../backend/alembic/revisions/run_recovery.py) after `run_history`, adding a nullable review time and an index. A downgrade refuses outstanding reviews. Dropping the column discards review times, so a later upgrade can require review again.

Run one API process per local database. SQLite holds a lock in `database/app.db.runtime.lock` for the API lifespan. The file can remain after exit. If startup cannot acquire the lock, check for a running API and directory permissions. Leave the lock file in place. Graceful shutdown requests cancellation and waits for workers. A blocking tool can delay exit. This does not provide distributed coordination or guarantee that external effects happen exactly once.

## Verification

From `backend` run `uv run python -m unittest -v test.test_recovery`. The [tests](../backend/test/test_recovery.py) terminate a child process during simulated inference, reopen temporary SQLite state twice, check ownership and hold enforcement, exercise competing work and test rollback. The [browser regression](../backend/test/connections.js) checks cancellation, confirmation at phone width and the reviewed state after reload. These checks use synthetic data and simulated providers.
