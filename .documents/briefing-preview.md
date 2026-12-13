# Preview a morning briefing

Open **Connections → Preview briefing** after signing in. You can compare all three examples before connecting Calendar or GitHub, creating an agent or starting a model. The examples use 13 May 2026 in Asia/Kolkata so repeated checks have the same input.

![Full morning example beside a scripted model response and four checks](output/playwright/preview.png)

The screenshot uses a simulated model. The header shows the actual llama.cpp process stopped.

| Example | Calendar | GitHub | What to look for |
| --- | --- | --- | --- |
| Full morning | Launch planning at 09:30 and a tentative design review at 11:00 | One pull request awaiting review and one open issue | Preserve times and tentative status. Include both event references and both repository references. |
| GitHub outage | Same agenda | Simulated failure | Keep the meetings. State that GitHub is unavailable. Avoid inferring that the queue is empty. |
| Empty day | Successful check with no events | Successful check with no recent updates | Report both empty results without adding meetings, issues or citations. |

## Evaluate a local model

1. Disable Gemini testing. Have an administrator launch a GGUF model from **Runtime** on the default loopback host and wait for it to become ready. The preview uses the llama.cpp process managed by Workbench.
2. Choose **Full morning → Evaluate model**. Read the answer alongside the sample report. Review the individual checks below the answer.
3. Evaluate **GitHub outage** and **Empty day**. Switch between examples to compare their latest results. **Run again** repeats the selected case with a fresh conversation. Navigating away or refreshing clears the results.
4. To compare models, record the model name, settings, scenario, failed checks and any factual errors before switching models. Keep the same settings where possible. Temperature is zero, but wording can vary.
5. After reviewing all three cases, follow the [combined briefing guide](combined-briefing.md) to grant real access. Check a manual run before scheduling it.

| Check | Pass condition | Limit |
| --- | --- | --- |
| Source coverage | The recorded agenda and digest outcomes match the reference. A simulated GitHub failure counts as a checked source. | A model can read a source and still omit a fact. |
| Citations | The recognized event and repository references match the expected set. Missing and unexpected references are listed. | Matching a string cannot establish whether the cited claim is correct. |
| Source status | The expected phrases appear, ignoring case. The outage requires “GitHub unavailable”. The empty day requires “No events” and “No updates”. The full report should use none of those labels. | A correct paraphrase can fail. Negation or a contradictory sentence can fool the check. |
| Tool use | The model finishes within four turns without requesting a disallowed tool or selection. | This measures the calls recognized by the agent parser. Check coverage separately. |

A perfect score still needs a human review. Check time zones, tentative meetings and the difference between a review request and an approval. These examples do not measure live provider reliability or validate an existing agent's instructions.

## Execution and data handling

- The [preview page](../frontend/app/connections/preview/page.tsx) loads fixed examples from authenticated `GET /api/v1/connections/briefing-preview`. The page works in Gemini testing mode. Loading an example uses no inference.
- **Evaluate model** sends `POST` to the same endpoint with one field, for example `{"scenario":"outage"}`. The other valid values are `complete` and `empty`. The [API](../backend/app/features/connections/preview_routes.py) rejects extra fields and disables evaluation in Gemini testing mode. It never switches to a cloud provider.
- The [simulation](../backend/app/features/connections/preview.py) uses the production tool schemas, briefing instructions, response parser and source checks. It answers only `calendar_agenda` for day 0 and `github_digest` for repository 1 from memory. It never invokes real tools, loads account credentials or reads agent documents. Workbench creates no grants, schedules, run records or output files.
- The server permits one evaluation at a time per API process. It uses the managed model's loopback port, a 90-second budget and up to 512 generated tokens per turn. Leaving the page stops the browser waiting. An in-flight model request may continue. A busy preview returns HTTP 429. A stopped or replaced model or Gemini mode returns 409. Unusable responses, including token truncation, return 503. A timeout returns 504.

## Repeatable verification

Run `uv run python -m unittest test.test_preview test.test_briefing` from `backend`. The [API tests](../backend/test/test_preview.py) simulate llama.cpp over an in-memory HTTP transport and check authentication, request limits, coverage, citation mismatches, mode restrictions, timeouts, model replacement and absence of saved runs. The [browser regression](connector-health.md#repeatable-verification) exercises all three scenarios and the six existing providers. These automated checks require no downloaded weights or provider accounts.
