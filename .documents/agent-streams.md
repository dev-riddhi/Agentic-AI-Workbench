# Checking a run after a disconnect

[Agents](frontend.md) · [Run history](run-history.md) · [Crash recovery](run-recovery.md) · [Verification](ci.md)

## Using the agent console

- **Stop run** asks the worker handling this execution to stop. The stream stays open for the final result. Wait for a saved outcome. A request can arrive while a model or tool is still working, or after the task has completed.
- **Live updates stopped** means the connection ended without a result. After the opening event, the tab remembers the execution ID in session storage. It checks the same run on the server and shows **View saved run** when history is available. Reloading the agent page in that tab resumes the check. It never submits the task again.
- **Outcome unconfirmed** appears after three consecutive failed lookups. Choose **Check again** after restoring connectivity. Check **Action Traces**, **Outputs**, the output folder and any affected services before starting another run. If the connection failed before the opening event, or tab storage was cleared or blocked, use those views to identify the result manually.
- **Interrupted** means startup or worker recovery found an unresolved execution. [Review the interruption](run-recovery.md) before resuming the agent. A disconnected browser alone does not establish that the process crashed.

![Synthetic agent console after a reload with a link to the exact saved result](output/playwright/agent-stream.png)

## Stream contract

The [stream controller](../backend/app/features/agents/controller.py) dispatches one worker for `POST /api/v1/agents/{id}/run/stream`. The [buffer](../backend/app/features/agents/stream.py) stores serialized events in order. When the consumer stalls, the worker keeps executing and can commit its outcome without waiting for the reader.

| Limit | Behavior |
| --- | --- |
| 32 queued frames, each up to 64 KiB | The opening frame retains execution and agent IDs even if large fields are omitted. Oversized or excess progress updates increment `skipped_events` on the terminal frame. |
| One reserved terminal frame up to 1 MiB | `completed` or `error` includes `action_id` when persistence is confirmed. Large frames omit details first and set `details_omitted`. If still too large, only the first 32,768 answer characters are included and `truncated` is true. Check saved history for the full answer. An unsaved remainder may be lost. |
| 15 seconds per server write | A blocked write times out. Closing the response signals cancellation for that worker. An abandoned stream can still have a saved outcome. |
| Heartbeat around every 5 seconds while idle | The [browser](../frontend/lib/api/agent-stream.ts) aborts after 20 seconds without stream activity. A terminal event establishes the outcome even if the final `[DONE]` marker is lost. A bare `[DONE]` or EOF leaves the outcome uncertain. |

These limits bound queued frame payloads to 3 MiB per stream. They exclude temporary serialization, the frame in transit, tool data, model context, history and HTTP buffers. Four shared agent slots limit concurrent work. The stream buffer is per request.

## Status and cancellation

The [console](../frontend/components/execution-check.tsx) checks `GET /api/v1/agents/{id}/executions/{execution_id}` without repeating the POST. Active runs return `running` or `cancelling`. A saved result returns its status and `action_id`. Missing or inaccessible executions return 404. The lookup returns no prompts, model responses or tool results. Checks are spaced two seconds apart with an eight-second request timeout. The client remembers only the pending execution ID per agent in this tab.

Both the agent console and Runtime send `execution_id` with the stop request. A stale ID returns 409. An explicit stop allows the stream to deliver the actual result. Leaving the page closes the connection and requests cooperative cancellation. The worker keeps its slot until it exits.

The [runtime](../backend/app/runtime/agent_runtime.py) checks cancellation around model calls, before provider fallback and before tool dispatch. Agent generation requests have a timeout of at most 30 seconds within the remaining run budget. Local model discovery is capped at five seconds. Registered tools with a numeric `timeout` parameter use the shortest of their default, a positive requested timeout and the remaining run budget. [Bounded reads](core-reliability.md) let the agent stop waiting during inference and ordinary read-only tools. Their workers keep capacity until they exit. Network timeouts also apply to individual operations. Blocking filesystem work, ongoing transfers and tools that lack cancellation support can outlast a stop request. A stop cannot reverse an earlier effect.

## Verification

From `backend` run `uv run python -m unittest -v test.test_agent_stream`. The [tests](../backend/test/test_agent_stream.py) submit 10,000 progress updates without a consumer, check frame sizes, stall an ASGI write, interrupt inference and verify one saved cancellation, released capacity and owner-only lookup. They also cover stale stop requests, tool dispatch boundaries and provider budgets. The [browser regression](../backend/test/connections.js) stops simulated inference through the real API and separately simulates a missing terminal frame. It reloads the tab and verifies the saved link and submission count. Live provider latency and sustained multi-client load need separate measurement.
