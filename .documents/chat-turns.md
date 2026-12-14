# Recovering a chat reply

[Backend](backend.md#models-and-chat) · [Console](frontend.md) · [CI checks](ci.md)

A turn is a submitted message and its reply. The console assigns a UUID before sending. A second submission with identical text gets a new ID. Retrying an uncertain delivery uses the original ID and generation settings.

## In Model Chat

| What you see | What to do |
| --- | --- |
| Another tab has changed the chat | Read the latest reply. Your unsent text is back in the composer. Edit it or send it when ready. |
| Reply in progress | Wait for the current turn to finish. The console checks saved history automatically. After three failed checks, choose **Check again** to resume. Another conversation can have its own active reply. |
| Interrupted reply | Read the available text as a partial answer. You can ask a new question. Generation does not resume automatically. |
| Reply failed | No usable answer was confirmed. Check model readiness before submitting a new turn. |
| Save unconfirmed | Choose **Check history** to read the saved chat. **Retry same request** can start generation if the original never arrived. It returns the current chat without generating again if the server already accepted that ID. |

![Synthetic conversation with a partial answer and controls for an unconfirmed message](output/playwright/chat-turns.png)

**Stop** closes the browser stream and checks saved history. A provider can still finish while a stop is in flight. A blocked provider call can delay cleanup. The final saved status is the best record of what happened. Unsent drafts and the retry payload live in tab memory. After a reload, check saved history before sending again.

## API contract

Use `GET /api/v1/chat/{conversation_id}` to obtain `revision` and `active_turn_id`. Send the following fields to either `POST /api/v1/chat/{conversation_id}/messages` or `POST /api/v1/chat/{conversation_id}/stream`. Replace the example revision with the version you read.

```json
{
  "turn_id": "36ee3e14-faf0-461c-b82b-6784302a6539",
  "expected_revision": 2,
  "message": "Summarize the meeting notes"
}
```

- The ID is scoped to an owned conversation. An identical retry returns the current snapshot, including a pending or interrupted reply. The server compares the trimmed message, system prompt, temperature and token limit. It omits the request fingerprint from API responses.
- A changed request under an existing ID, a different turn during generation or a stale revision returns 409. Reload before deciding whether to submit a new request. Deletion also returns 409 while a reply is active. Foreign conversations return 404.
- Older callers can omit both fields. The server generates an ID and still enforces one active turn. Safe redelivery requires reusing the ID. Stale-tab protection requires sending the revision. An unanswered legacy or create-time user message with matching text can be adopted once.
- Stream events carry `turn_id`. A new generation sends `started`, then `token` events, then `done` with a saved conversation or an `error`. A replay sends a snapshot with `replayed` set. A bare `[DONE]` or a dropped connection leaves the outcome uncertain.

## Persistence and limits

[Turn storage](../backend/app/features/chat/turns.py) uses a conditional SQLite update to save the user message and the pending assistant entry together. The revision advances at admission and finalization. Inference runs outside the write transaction. Both endpoints share the same admission and completion rules. The active ID guards every checkpoint and final write.

Streaming saves the first nonempty token and checkpoints on subsequent tokens at most once per second. Normal completion, provider failure and disconnect attempt a final save. After an abrupt process exit, startup marks the last checkpoint interrupted under the [single-process lock](run-recovery.md). Text generated since that checkpoint may be lost. If storage becomes unavailable, restore access and restart the API to recover unresolved turns.

The [controller](../backend/app/features/chat/controller.py) excludes interrupted pairs from later local model context. Gemini testing mode continues to receive the current question and system instruction only. Conversation history still uses a single JSON column. Long conversations cost more to read and rewrite. Measure sustained traffic and large histories before expanding deployment.

## Upgrade and verification

Stop the API and [back up the installation](access-and-scheduling.md) before upgrading. Startup applies [chat_turns](../backend/alembic/revisions/chat_turns.py) after `run_recovery`. It adds a revision counter and an indexed active ID. Existing messages keep their original shape. Downgrade refuses active turns and discards version counters. Restore the matching backup when rolling back.

From `backend` run `uv run python -m unittest -v test.test_chat_turns`. The [isolated tests](../backend/test/test_chat_turns.py) exercise competing writers, duplicate and distinct submissions, access controls, provider inputs, interrupted writes and rollback. The [browser regression](../backend/test/connections.js) uses two tabs and simulated providers. It also drops a response after commit and checks the saved turn count and provider call count after retry.
