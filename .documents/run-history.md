# Reading a saved run

[Agent execution](backend.md#agent-execution) · [Console](frontend.md) · [Scheduling](access-and-scheduling.md)

Open [Runs](scalability-redesign.md), a recent run in **Agents** or a row in an agent’s **Action Traces** tab. Read **Execution details** beside the answer. The header describes the runtime now. The details panel describes the selected run, even after someone changes the agent or stops the model.

![Synthetic scheduled run with a saved answer, a missing output and the instruction fingerprint expanded](output/playwright/run-history.png)

## What ran?

| Field | How to read it |
| --- | --- |
| Provider | The inference route selected for the run. Local requests use llama.cpp, testing mode uses Google Gemini and injected callers are marked custom. A route can be selected before a request succeeds. |
| Responding model | The local server's response model or, if omitted, the matched server identifier. Gemini uses the returned model version when present and otherwise the successful request target, including a fallback. Consecutive repeats are collapsed. An empty list means no model identity was confirmed. |
| Requested | The original catalog name or requested Gemini model when it differs from the response. A filename can differ from a catalog name even without a fallback. |
| Trigger | Manual, recurring schedule or one-time schedule. Starting a scheduled agent yourself counts as manual. A scheduled run includes the claimed due time in UTC, displayed in the browser's time zone. |
| Instruction revision | Expand the short ID to compare the full SHA-256 of the exact UTF-8 agent instructions. Editing instructions changes the fingerprint. A fingerprint cannot restore the old text. The user prompt, model weights, generated system prompt, grants and tool definitions are outside this digest. |

Earlier records show **Unknown execution details**. The application leaves their metadata empty instead of guessing from current settings.

## If saving fails

| Outcome | What survived | What to do |
| --- | --- | --- |
| `output_failed` | History and the answer were saved. A file operation or output registration failed. Other files may be available. | Open the run, check its linked files and inspect the output folder. Verify storage availability and access before retrying. |
| `history_failed` | The server could not confirm the history commit. The live response returns no output IDs. Very large answers can be [truncated in the stream](agent-streams.md). The worker checks for an unresolved claim or marker. Startup repeats this check. | Copy the answer before leaving the console. Check history, files and any actions already taken. Reconcile the execution ID before running again. |
| `interrupted` | Recovery found an execution marker or claim without a confirmed outcome. | [Check for side effects and review the run](run-recovery.md) before releasing the agent. |

File writes and database transactions have different lifetimes. The [runtime](../backend/app/runtime/agent_runtime.py) stages output metadata in call order, tracking renames and removals in [each execution’s directory](output-isolation.md). [Run persistence](../backend/app/runtime/run_history.py) checks files, flushes the action and inserts linked outputs inside a savepoint. If output registration fails, the output batch rolls back and the action can still commit with a warning. A database rollback cannot undo a file write or an external action. The application does not automatically replay these runs.

## API and migration

The synchronous run, terminal stream event, runtime start endpoint, action history, latest actions and saved detail include `run_context`. Its fields are `provider`, `requested_model`, `models`, `trigger`, `scheduled_for`, `instruction_revision` and `execution_status`. The last field preserves the execution outcome before storage. Use the top-level `status` for the overall result. For example, `execution_status` can be `completed` while `status` is `output_failed`. Storage failures produce an `error` event with separate `error` and `response` fields. A transport close or HTTP 200 alone cannot establish success.

Follow the [backup and upgrade steps](access-and-scheduling.md) before updating. Startup applies the [run_history migration](../backend/alembic/revisions/run_history.py) after `combined_briefing`. It adds one nullable JSON column to `agent_actions`. Downgrading removes that metadata. Keep a backup if you need it later.

## Verify

From `backend` run `uv run python -m unittest test.test_run_history test.test_run_outcomes test.test_access_and_schedule`. The [history tests](../backend/test/test_run_history.py) use temporary databases and simulated provider responses. They cover migration in both directions, settings changes, fallback models, triggers, ownership, cancellation and storage failures. The [browser regression](connector-health.md#repeatable-verification) checks earlier runs, a scheduled run at phone width and an unsaved response. The [recovery suite](run-recovery.md#verification) covers a process exit during simulated inference. Live provider accuracy needs separate validation.
