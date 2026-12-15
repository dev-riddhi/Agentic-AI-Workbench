# Try DeskLoom with sample data

[Account setup](account-access.md) · [Console architecture](frontend.md) · [Reviewed automation](reviewed-automation.md)

Select **Try the demo** on the [homepage](landing-page.md), the sign-in page or the welcome guide. You can also open [the local demo](http://127.0.0.1:3000/demo) directly. It works with the console alone. You need no account, model, provider registration or FastAPI process for the demo itself.

![A checklist with one selected source in the mobile sandbox](output/playwright/deskloom-sandbox.png)

## Create an agent

Use the default briefing or select **New sample agent**. Enter a fictional name, choose a briefing or checklist, grant at least one read permission and select **Create sample agent**. Change the source selection before each run. The checklist allows you to mark tasks as you inspect the sources. It uses fixed fictional content. Only Calendar and GitHub may be combined on one live agent today.

Expand **Sample run history** to inspect the last ten attempts, including unavailable sources and draft decisions. Creating another sample agent keeps earlier runs available in the current tab. Reset or reload to clear the sandbox. The browser exercise never connects a provider or creates a live account.

## Walk through a run

1. Choose which records a sample agent can read for Project Orbit. The preview changes immediately. Deselect Local notes and the release announcement instructions disappear.
2. Choose **Run demo agent**. Expand a citation under each finding to compare it with the original record. Use **Change sources** to run again with different permissions.
3. Choose **Review draft**. Only available records contribute text. Select **Approve draft** or **Reject draft** to finish. Both decisions stay in memory. No email is sent, no file is saved and no workflow is created.
4. Choose **Reset demo** to return to the initial selection or **Exit demo** to return through the `/start` sign-in gateway. A valid existing session takes you back to Agents. Exiting the demo does not sign you out.

Try **Simulate a GitHub outage**. Calendar and notes still contribute to the briefing. With only GitHub selected, the demo explains the missing results and offers no draft. With all sources deselected, the run button is disabled.

[View the partial briefing at phone width](output/playwright/demo-mobile.png)

## How the demo stays separate

- The [sample records](../frontend/app/demo/sample.ts) pair each fictional input with a fixed finding and draft sentence. The [interactive page](../frontend/app/demo/demo.tsx) uses the same filtered records throughout. This exercise illustrates a workflow and cannot evaluate an actual model or grant a connector permission.
- The [root providers](../frontend/app/providers.tsx) keep the theme preference and skip account restoration, notifications and runtime monitoring in the public demo. The page has no login identity or backend endpoints. Keep private routes out of the demo segment. Normal server-side authorization applies to every protected API.
- Entering and leaving the demo loads a new document. The [production response policy](../frontend/next.config.ts) for `/demo` blocks connection requests, form submission and framing. Normal console pages keep their own network behavior. The development server needs its hot reload connection. Use the production build when checking isolation.
- The demo shares the console origin and browser profile. Other tabs or existing scheduled work can continue independently. Use a separate browser profile when demonstrating on someone else’s computer. Keep the server bound to loopback.

## Verification

Follow the [browser fixture instructions](ci.md#reproduce-a-failure). [Guest navigation](../backend/test/connections.js) starts at sign-in. The [signed-in exercise](../backend/test/demo.js) uses a disposable account, checks for session reads and unexpected requests, compares cookies and storage, tests keyboard access to evidence and exercises both review outcomes, mobile layout, reset and exit.

A separate console-only Chrome check exercised all seven nonempty source combinations at 320 CSS pixels with dark theme and reduced motion. Each draft included only the selected source material. To repeat it, start the production console without an API, open `/demo` directly and compare the draft with each combination of checkboxes.

The [authenticated briefing preview](briefing-preview.md) remains available for people who want to evaluate a configured model with synthetic Calendar and GitHub records.
