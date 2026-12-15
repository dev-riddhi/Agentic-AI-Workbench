# DeskLoom homepage

[Desktop](output/playwright/deskloom-1440.png) · [Phone](output/playwright/deskloom-390.png) · [Preview](output/playwright/deskloom-preview.png) · [Contact](output/playwright/home-contact.png) · [Full demo](demo-workspace.md)

[Guided product tour](product-tour.md) · [Brand kit](brand/README.md)

## Hosted website

The [static site build](public-site.md) publishes the homepage and fictional demo. Visitors can read installation guidance, open the account PDF or contact the maintainers. The GitHub link replaces sign-in. The demo returns to the homepage. Accounts and live workspaces run on the visitor’s installation.

## Installed console

Previously, opening the root URL started session restoration or sign-in. Visitors had to reach the login screen to discover the demo. Now [the homepage](../frontend/app/page.tsx) introduces a concrete use case and works with only the Next.js console running.

| Route | What happens |
| --- | --- |
| `/` | Anyone can see the product tour, explore sources, read setup guidance and choose an inquiry type. |
| `/demo` | Run the fictional Orbit exercise, inspect evidence, simulate an outage and review a sample draft. |
| `/start` | **Sign in**, **Open DeskLoom** and **Exit demo** return through the original session gateway. A valid session continues to Agents. |
| `/login` and `/auth/login` | Existing account setup, invitation, sign-in and recovery routes remain available. |

The homepage example pairs Calendar with GitHub, the supported [combined briefing](combined-briefing.md). The interactive preview reuses the [fictional demo records](../frontend/app/demo/sample.ts). It makes no inference or provider requests. Most live connections need a dedicated agent and host configuration. See [project guides](../README.md#project-guides) for limits. Use a trusted workstation and non-sensitive data.

Both public email addresses are visible in the [contact component](../frontend/app/landing/tour.tsx) and in the rendered page. Choosing **Individual** or **Team** changes the suggested subject for either recipient. The link opens the visitor’s email application. DeskLoom collects no message and sends no email.

## Design decisions

- Lead with “Your workspace, woven together.” and one specific morning task.
- Extend the existing stacked icon into a three-layer 3D object with a machined enclosure, circuit board and local controls.
- Pair Geist with a serif second line. Use a light surface and a darker band to separate the hands-on example.
- Let visitors change the sample source and check the original text alongside the finding.
- Keep installation, demo and existing-account entry separate. Give individuals and teams the same route to the maintainers.

The [motion component](../frontend/app/landing/engine.tsx) projects rounded plate geometry onto SVG. The first frame renders with the page. Pointer position changes the view, and the controls change layer spacing or pause motion. Reduced motion starts paused. Offscreen animation stops. The illustration uses its own fixed material colors, the only findings reported by the 21st design checker on the page components. No third-party rendering library, model download or remote embed is needed.

The design review used [Unslop by Damir Sokolovsky](https://github.com/heydamir/unslop) ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)) and public 21st references for [floating layers](https://docs.21st.dev/%40themeocean/components/animated-3d-perspective-hero-with-floating-glass-layers) and [3D presentation](https://docs.21st.dev/%40eugeneshilow/components/agentic-factory-3d). DeskLoom uses original geometry, controls and copy.

## Workflow illustration and metadata

The original stack did not show inputs or results. The woven D now sits on its lid. Calendar and GitHub feed a combined brief. Research and Inbox are separate examples using a PDF or Gmail. Select a workflow to update the animated paths, labels and explanation. Motion and spacing controls are independent. All examples are illustrative and require no access.

Set `DESKLOOM_PUBLIC_URL` to the site's absolute HTTPS origin **at build time** for canonical, Open Graph and Twitter card metadata. The default local build omits public URLs. Use the [brand kit](brand/README.md) for social previews.

## Verification

1. Follow the [console instructions](../README.md#start-the-console), build with `npm.cmd run build` and serve with `npm.cmd run start -- -H 127.0.0.1`. Open [the homepage](http://127.0.0.1:3000) with the API stopped. Inspect the headline, controls, mobile menu and contact links.
2. Run the [browser regression](ci.md#reproduce-a-failure) against the production build. The [signed-in test](../backend/test/demo.js) blocks unexpected requests, checks cookies and session reads, verifies source selection, contact subjects, reduced motion, layer controls and return to the console. The guest test exits the demo to sign-in.
3. Production response headers on both public documents restrict connections, framing and form submissions. Full-page navigation to `/start` restores the console’s network behavior. Keep private features outside public segments and continue enforcing authorization in the API. Development hot reload requires its own connection.

Hero screenshots use reduced motion. Layout checks cover widths from 320 through 1,440 CSS pixels. A separate Chrome check verified that the plate geometry changes with motion, stays fixed while paused, resumes on request and pauses when the system preference changes. See [the product tour](product-tour.md) for the video and sandbox. Physical iOS and Android devices and Safari still need a release check.
