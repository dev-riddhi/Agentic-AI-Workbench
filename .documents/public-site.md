# Publish the DeskLoom project site

[Mobile homepage](output/playwright/public-home-mobile.png) · [Installation section](output/playwright/public-install.png) · [Workflow](../.github/workflows/site.yml) · [Local account guide](login-signup.md)

DeskLoom has two builds. The project website explains the software and gives visitors a place to try a sample task or contact the maintainers. People download the source from [GitHub](https://github.com/dev-riddhi/Agentic-AI-Workbench) and run the workspace on a trusted machine.

| Visitor action | Public site | Installed workspace |
| --- | --- | --- |
| Explore the homepage | Read features, see the tour and play the captioned recording | Same tour plus a sign-in link |
| Try the demo | Fictional records in the tab. Exit returns to the homepage | Exit opens the local session gateway |
| Install or ask a question | Windows instructions, account PDF, individual and team email links | Follow the local setup guide |
| Sign in, invite members or run agents | Unavailable | Local console, FastAPI, SQLite and model runtime |

The public contact links open the visitor’s mail app. They address the two published contacts and suggest the subject. Visitors choose whether to send a message. The website has no contact database or account service. The web host still receives ordinary requests for pages and assets. Connected tools on an installed workstation can make external requests under the [runtime policy](core-reliability.md).

## Publish from main

1. A repository admin or maintainer opens [Settings → Pages](https://github.com/dev-riddhi/Agentic-AI-Workbench/settings/pages). Under **Build and deployment**, set **Source** to **GitHub Actions**. See [GitHub’s configuration guide](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site).
2. Merge the reviewed change into `main`. The [public site workflow](../.github/workflows/site.yml) builds and checks the static files. Pull requests only run verification. If Pages is disabled, the main build leaves a notice and skips publication.
3. If you enabled Pages after merging, open [DeskLoom public site](https://github.com/dev-riddhi/Agentic-AI-Workbench/actions/workflows/site.yml), choose **Run workflow**, select `main` and run it. Use the URL reported by the deployment. The expected default is `https://dev-riddhi.github.io/Agentic-AI-Workbench/`.
4. Verify the public URL in a signed-out browser. Play the tour, run and exit the sample agent, open the PDF and check both contact subjects. Confirm `login/`, `start/` and `api/v1/users/setup` under the site path return 404. Add the confirmed URL to the repository’s About section.
5. Future changes to the frontend, the PDF or this workflow publish following a successful site check on `main`. To roll back, revert the relevant change through review and let the workflow publish the corrected export.

Only the deployment job receives Pages and identity-token write permissions. The artifact contains `frontend/site/out`. Keep the repository root, backend, local console build, environment files, models and user data out of the publishing source. The [Pages limits](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits) cover acceptable uses. Use this as a software project site. Reassess hosting before offering commercial services.

## Search and sharing

- Both pages have static HTML, titles, descriptions and canonical URLs. The homepage adds social previews and structured project data. The build creates `sitemap.xml` with the homepage and demo.
- Once live, verify the exact URL prefix in Google Search Console and [submit the sitemap](https://developers.google.com/search/docs/crawling-indexing/sitemaps/build-sitemap). The default sitemap is `https://dev-riddhi.github.io/Agentic-AI-Workbench/sitemap.xml`. [Discovery does not guarantee indexing](https://developers.google.com/search/docs/crawling-indexing/sitemaps/overview).
- A project subfolder cannot control the host’s [robots.txt](https://developers.google.com/search/docs/crawling-indexing/robots/create-robots-txt). The export generates this file only for a root domain.
- For a custom domain, configure the host and DNS separately. Set the Actions **repository variable** `DESKLOOM_PUBLIC_URL` to the full HTTPS URL, including any project path, and rerun the workflow. Rebuild after any address change. The URL controls canonical links, scripts, the tour, demo navigation and sitemap. Use no credentials or query strings.

## Verify before publishing

From the repository root, with Node.js 24, npm and Chrome installed, run the following in PowerShell. The build downloads fonts. No Python service or credentials are required.

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run build:site
npm.cmd run test:site
```

The [static project](../frontend/site/app/layout.tsx) imports only the homepage and demo with its own layout. It skips the authentication, notification and runtime providers. The [packaging script](../frontend/site/package.mjs) copies named public files, including the account guide. The static documents use a meta policy to restrict network connections and form submissions. A custom host can additionally set HTTP response headers such as `Content-Security-Policy: frame-ancestors 'none'`.

The [verification script](../frontend/site/verify.mjs) checks the export, metadata, PDF and missing private routes. It serves the build temporarily on loopback and runs [Playwright](../frontend/site/browser.js) with external requests blocked. It exercises navigation, responsive layouts, contact options, video playback, a sample run and the return trip. Screenshots stay in `frontend/site/.next` outside the published files.
