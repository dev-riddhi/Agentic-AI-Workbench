# Read-only GitHub digests

[Connections](connections.md) · [Access checks](connector-health.md) · [Scheduling](access-and-scheduling.md) · [Roadmap](roadmap.md)

Use a local agent to summarize recent issue and pull request activity across up to three selected GitHub.com repositories. **Metadata only** and **Last 24 hours** are the defaults. Agents can report outstanding review requests, draft status and review decisions. They cannot comment, approve, merge or run repository code.

![Selecting two synthetic repositories for a seven-day digest with descriptions enabled](output/playwright/github.png)

## Set up a dedicated GitHub App

1. Start with test repositories containing synthetic issues and pull requests. [Register a GitHub App](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app). Use the exact [user authorization callback](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/about-the-user-authorization-callback-url) `http://127.0.0.1:8000/api/v1/connections/github/callback`. Leave webhooks and automatic user authorization during installation off. Workbench starts the browser flow separately.
2. Under [repository permissions](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/choosing-permissions-for-a-github-app), give **Issues** and **Pull requests** read-only access. Keep **Metadata** read-only. Leave additional permissions disabled. The connector checks installation permissions and refuses broader access. Install the app on selected repositories. A repository owner or organization administrator may need to approve installation or permission changes.
3. Use expiring [GitHub App user tokens](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-a-user-access-token-for-a-github-app). Workbench requests `offline_access` and uses S256 PKCE. The user and app must both have access. This integration uses the app client ID and client secret. Keep the GitHub CLI session, personal tokens and app private keys out of this configuration.
4. Set `WORKBENCH_GITHUB_CLIENT_ID`, `WORKBENCH_GITHUB_CLIENT_SECRET` and `WORKBENCH_GITHUB_TOKEN_KEY` in the backend process environment. From `backend`, generate the Fernet key once in a private terminal.

   ```powershell
   uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```

   Keep these values off the frontend and out of source control. Preserve the key independently of database backups. This change uses the existing connection tables and backend dependencies.
5. Restart a single API process. Open `http://127.0.0.1:3000` in the same Workbench session. Turn off Gemini testing and start a local model. Choose **Connections → GitHub → Continue to GitHub**. Check the login after consent. A Workbench account can connect one GitHub identity. Authorizing it gives no agent access.

## Prepare a daily digest

1. Create a manual agent with ordinary tools disabled. You can also use an agent with Calendar access for a [combined briefing](combined-briefing.md). Choose that agent under GitHub.
2. Filter repositories by name. Select up to three. The numbered list below the picker gives the order the agent sees. A new repository in the installation requires an explicit selection.
3. Choose the last 24 hours, 7 days or 30 days. The rolling interval ends when the run starts. It applies to **last update time**, so older open issues and outstanding reviews can fall outside it.
4. Save **Metadata only** for titles, issue and PR numbers, update times, states, draft flags, review decisions and outstanding request counts. **Include descriptions** also permits a bounded excerpt of the opening issue or PR description. This permission does not include comments, repository files or diffs. Descriptions can contain pasted code and sensitive text.
5. Click **Check access** to verify repository membership without requesting issues or pull requests. Run the agent manually with instructions such as the following.

   > Call github_digest starting at slot 1 and follow next_slot for each selected repository. Summarize recently updated issues and pull requests. List open PRs awaiting reviews separately from drafts and changes requested. Cite owner/repository#number. If descriptions are allowed, use github_read with the same slot, number and updated timestamp for relevant items. Explain any incomplete results.

6. Open the saved run and check the links against GitHub. A review request count covers the PR as a whole. It does not identify the current user as the requested reviewer. A missing decision is unknown. Links open current items under the browser's signed-in account. The references list includes items returned by the digest even if the final answer omitted them.
7. After checking the result, use [UTC scheduling](access-and-scheduling.md) for a daily briefing. For example, `Every 1 day at 03:30` runs at 09:00 in Kolkata. Review results in run history. This workflow publishes nothing to GitHub.

## Limits and safeguards

- **Inventory** uses [GitHub App installations](https://docs.github.com/en/rest/apps/installations) accessible to the user. The picker inspects up to five installations and the first 100 repositories per installation. A partial inventory is flagged. Repository keys bind the connection, installation ID, numeric repository ID and full name. Renames, transfers and reinstallations can require reselection.
- **Digest** uses a fixed [GraphQL repository query](https://docs.github.com/en/graphql/reference/repos) with up to ten recently updated issues and ten pull requests per repository, then applies the time window locally. GitHub can send older metadata to the backend. The model sees only items in the window. A partial flag indicates that the limit may have excluded matching items. Use GitHub directly to review the full queue.
- **Descriptions** require a current digest entry. The reader repeats the metadata query, checks access again before requesting a body and validates repository, type, number and update timestamp on return. It passes at most 2,400 characters to the local model. An update timestamp is a change signal. Workbench keeps no historical copy. [Query definitions](../backend/app/connectors/github.py) accept no model-supplied GitHub URLs or query text.
- **Transport** pins the [REST API version](https://docs.github.com/en/rest/about-the-rest-api/api-versions) to `2026-03-10`. The connector checks an 18-second budget before provider requests, uses five-second HTTP timeouts, caps decoded responses at 2 MB and discards partial GraphQL responses with errors.
- **Storage** uses [encrypted credentials](../backend/app/connectors/github_oauth.py) tied to the Workbench owner, connection, GitHub account and OAuth client. A 401 can trigger a single [token renewal](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/refreshing-user-access-tokens). Tool records contain repository names, item numbers, types and update timestamps. They omit titles, descriptions and model arguments. Saved prompts and final answers can still contain source text.
- **Revocation** removes an agent's grant. Disconnect deletes the local connection and its grants and requests [token revocation](https://docs.github.com/en/rest/apps/oauth-applications#delete-an-app-token). The app installation remains. For complete removal, review authorized GitHub Apps in account settings and remove any unwanted installations. Existing schedules and saved results remain. Pause schedules independently.

## Verification

Run the [focused backend checks](../README.md#focused-verification) and [browser regression](connector-health.md#repeatable-verification). [GitHub tests](../backend/test/test_github.py) use disposable accounts and simulated responses. They cover consent, rotation, repository isolation, metadata-only access, changed descriptions, time windows, review status, revocation and scheduled summaries with a scripted model. The browser test uses synthetic repositories and a seeded PR link.

Both fixed queries were checked against GitHub's [public GraphQL schema](https://docs.github.com/en/graphql/overview/public-schema). Live installation and consent, actual organization restrictions, token refresh and revocation, review data, link behavior and summary quality with a representative GGUF model still need a dedicated trial.
