# DeskLoom workspace tour

[Desktop tour](output/playwright/deskloom-tour.png) · [Screens](../frontend/public/tour) · [Landing page](landing-page.md)

The homepage starts with a local agent workflow. **Tour** opens real screenshots of the production UI with synthetic accounts and simulated providers. Use the screen names, swipe horizontally or select **Next screen**. The magnifier zooms to the control being discussed. **Full screen** opens a native dialog with left and right arrow navigation. Escape returns to the page. **Replay tour** returns to the first screen.

## What the visitor learns

1. Check the Agents overview and start a morning briefing.
2. Write instructions that require source references and explicit reporting of missing information.
3. Review the UTC schedule. Scheduling in the live app needs a running host, scheduler and model.
4. Share one calendar with the agent.
5. Select a GitHub repository and review the combined access before saving.
6. Compare a sample briefing with the preview's source list. The separate built-in preview evaluates fixed examples, independent of real accounts.
7. Explore a separate document search with a reference to the travel policy.
8. Create a shared team agent. Keep personal data separate from the shared definition.

**Follow a run** explains how the Next.js console, FastAPI authorization, local runtime and SQLite history fit together. The homepage also describes drafts, shared access and the limits of local inference. The sample walkthrough and the live workspace have separate entry points.

## Recreate product media

Install locked frontend and backend dependencies as for the [browser checks](ci.md). Use Chrome and build the production console with `NEXT_PUBLIC_API_URL=http://127.0.0.1:8000/api/v1`. From `backend` run `uv run python -m test.record_tour`. Review changes in `frontend/public/tour` before committing. Time, names of sample files and generated IDs can vary.

The [fixture](../backend/test/record_tour.py) creates a fresh temporary database, simulated scheduler status, model responses and provider accounts. The [capture script](../backend/test/capture-tour.cjs) authenticates before capture, uses a separate browser context and reroutes API traffic to the fixture's ephemeral listener. It blocks other origins. No existing account, production installation, API key or personal browser profile is needed. The script captures the application as rendered and encodes images as WebP with the existing frontend dependencies.

After a layout change, recheck every magnifier position with keyboard and touch, test the small viewport and verify the dialog closes. The signed-in [Chrome test](../backend/test/demo.js) verifies that the public experience preserves session state.
