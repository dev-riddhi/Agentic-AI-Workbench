# Continuous integration

[Workflow](../.github/workflows/ci.yml) · [Local verification commands](../README.md#focused-verification) · [Browser fixture](connector-health.md#repeatable-verification)

**Workbench CI** runs on pull requests, pushes to `main` and `development`, and manual dispatch. Open the PR's **Checks** tab or the repository's **Actions** tab to see the failing job and step. New commits cancel older runs for the same PR or branch. Each job has a 20-minute timeout.

| Check | Scope |
| --- | --- |
| Backend (ubuntu-24.04) | SQLite migration tests, [account and invitation tests](../backend/test/test_onboarding.py), [team authorization and local runs](../backend/test/test_teams.py), [approval, recovery and conditional calendar write tests](../backend/test/test_automation.py), isolated backend tests including [five synthetic work accounts](../backend/test/test_work_sources.py), [workspace pages and previews](scalability-redesign.md), concurrent [output writers](output-isolation.md) and [GGUF validation, network policy, sessions and cancellation](core-reliability.md), plus [OCR of a synthetic mixed PDF](document-retrieval.md), POSIX PDF limits, file formats, tool registry and OpenAPI generation |
| Backend (windows-2025) | Covers Windows paths and worker job limits. Real OCR is provisioned on Linux. The optional semantic model test requires locally prepared weights. Each platform reports separately even when the other fails. |
| Console and browser | Locked npm install, ESLint, generated Next.js route types, TypeScript, production build and the [Playwright regression](../backend/test/browser_connections.py) against that build on Ubuntu, including a stop request and [agent stream recovery](agent-streams.md), [two-tab chat and retry checks](chat-turns.md), output navigation at desktop and phone widths, keyboard paging, timeline and schedule previews, [draft approval and simulated Calendar changes](reviewed-automation.md), ranked DOCX retrieval, [source review and revocation](work-connectors.md), refresh rotation, [first-run setup, member signup, recovery and removal](account-access.md), [demo isolation and draft decisions](demo-workspace.md), [team switching and sharing across two accounts](../backend/test/teams.js) and local-only controls |

The workflow requests read-only repository contents, disables retained checkout credentials and uses hosted runners. It has no deployment step, provider credentials, live model requirement or access to a workstation database. Dependency installation and the Next.js font build require network access. Making these checks mandatory for merging is a separate repository setting.

The separate [DeskLoom public site workflow](../.github/workflows/site.yml) builds and tests the independent homepage and demo on pull requests. Its deployment job runs only for eligible builds on `main` with Pages enabled. See [publishing and verification](public-site.md).

## Reproduce a failure

Start with the [commands in the README](../README.md#focused-verification). Use uv 0.12.10, the Python version in [backend/.python-version](../backend/.python-version), Node 24 and Chrome. Run the frontend commands with `npm` on Linux. Use a clean checkout without private configuration.

- **Installation** — Check the lockfile and the package manager version. Update the corresponding lock in the same change as a dependency. Keep `uv sync --locked` and `npm ci` in CI.
- **Migration** — From `backend` run `uv run --no-sync python -m unittest -v test.ci.migrations` after syncing. The fixtures create temporary SQLite databases and check legacy data, rollback and reopening. Leave your working database alone.
- **Backend** — Rerun an individual failure by replacing `test.ci.regression` with its module, class or test name. For example, `uv run --no-sync python -m unittest -v test.test_pdf_search` exercises extraction and page references. On Windows, keep fixture paths fully resolved. The [temporary workspace](../backend/test/test_access_and_schedule.py) expands short directory names before approving the notes folder. The [connection tests](../backend/test/test_connections.py) check folder approval and alias length separately.
- **Browser** — Check that Chrome is installed, the console was built with `NEXT_PUBLIC_API_URL=http://127.0.0.1:8000/api/v1` or its localhost equivalent, and the locked CLI exists under `frontend/node_modules/.bin`. Run the browser fixture from `backend`. It launches temporary loopback servers, redirects browser API requests to the disposable fixture and closes the session after the test. No sign-in to real accounts is needed.

## Extend the checks

Add isolated modules to [test/ci.py](../backend/test/ci.py). Keep the migration classes separate from the ordinary regression suite. Unrestricted discovery would also include scripts that use local state or real services. Use simulated responses and temporary storage for new CI tests. The [file tool suite](../backend/test/test_all_new_tools.py) runs separately as a script.

When updating an action, verify its release tag and commit, then update the pinned SHA and adjacent version comment together. Keep installation and execution aligned with [uv's GitHub Actions guide](https://docs.astral.sh/uv/guides/integration/github/) and the [Playwright CLI](https://github.com/microsoft/playwright-cli). Check [workflow syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax) when changing triggers or permissions.
