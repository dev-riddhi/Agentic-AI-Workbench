# Read-only work connectors

Phase 4 of 5 · [Remaining work](remaining-work.md) · [Health checks](connector-health.md) · [Account registry](../backend/app/connectors/accounts.py)

Slack, Jira Cloud, OneDrive, OneNote and Teams each give a local agent access to one source. The host needs configuration only for the providers it uses. There is no database migration. The automated checks use synthetic accounts. Live consent, real tenant policies and source links still need the [dedicated account checks](#dedicated-account-checklist).

## Grant a source

1. Start the single-process API and open `http://127.0.0.1:3000/connections`. Use local inference with connected networking. Choose the provider and review the account permissions before continuing. The provider may authorize substantially more data than the agent can read.
2. Sign in with a dedicated test identity. After consent, verify the workspace, site or Microsoft sign-in shown in Connections. An account alone gives no agent access.
3. Choose an agent without ordinary tools or another grant. Enter the source below and choose **Review source**. Verify the returned name and stable identifier. Editing the input clears the review.
4. Review the next run and choose **Save access**. Future source updates are included. Use **Check access** for a metadata check, then try a manual run before enabling a schedule. Ask for a short summary with exact references.
5. Open **Runs** and follow the references under **Connected sources**. A link opens the current item with the browser's provider session. Content may have changed since the run.

![Slack channel selection, account scope, limits and next scheduled run with synthetic data](output/playwright/work-sources.png)

| Provider | Owner input | Agent scope |
| --- | --- | --- |
| Slack | Channel ID such as `C01234567` from channel details | Joined, active, public, unshared channel. Reads ordinary messages from channel history. Skips subtypes and does not fetch reply threads. |
| Jira Cloud | Project key such as `REL` | One project pinned by numeric ID. Issue key, summary, status and update time. No comments, descriptions or attachments. |
| Teams | Copy a standard channel link containing `/l/channel/` and `groupId` | One team and channel ID. Top-level messages only. Deleted messages, replies, files and private or shared channels are excluded. |
| OneDrive | Relative path under **My files**, such as `Plans/Launch.md` | Pin one file by item ID. UTF-8 `.txt` or `.md` up to 128 KiB. No remote items or folder traversal. Renaming a different file to the old path does not transfer access. |
| OneNote | Page ID or **List recent pages** for up to 30 titles | One page by ID. Extract text from HTML up to 512,000 response bytes and 131,072 text characters. Images and embedded files are omitted. |

Slack and Teams use creation time and Jira uses update time. A read covers up to ten items in the seven days ending at the run start, with at most 600 characters each. Teams filters the first returned page. A busy channel can omit relevant items. A missing result cannot establish inactivity.

Document reads return up to 2,400 characters. A later passage requires the returned `version` and `next_offset`. A changed revision or content invalidates continuation. A fresh read starts at offset zero and can see the new content. Each passage can require another full provider download. Limits apply per read. Repeated reads can expose the entire approved document.

## Host setup

Keep registrations and keys separate by provider. Store credentials in the backend process environment or a private secret manager. Never put them in frontend variables, Git, screenshots or test fixtures. Use a new Fernet key per provider. With the backend dependencies installed, generate one privately using `uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. Preserve the key to decrypt existing connections. Restart the API after setup.

Use one of `SLACK`, `JIRA`, `ONEDRIVE`, `ONENOTE` or `TEAMS` in place of `<NAME>`.

| Setting | Value |
| --- | --- |
| `WORKBENCH_<NAME>_CLIENT_ID` | OAuth client ID for a separate web app |
| `WORKBENCH_<NAME>_CLIENT_SECRET` | Corresponding private client secret |
| `WORKBENCH_<NAME>_TOKEN_KEY` | Fernet key generated for that app |
| `WORKBENCH_<NAME>_REDIRECT_URI` | Exact registered callback. Defaults to `http://localhost:8000/api/v1/connections/<provider>/callback` with the lowercase provider name. Slack requires an HTTPS override. |
| `WORKBENCH_JIRA_SITE` | Required for Jira. Use one exact Cloud origin such as `https://example.atlassian.net` without a path or trailing slash. |

For example, register `http://localhost:8000/api/v1/connections/onedrive/callback` for OneDrive. For a provider requiring HTTPS, configure a trusted HTTPS endpoint on the workstation that forwards **only** its callback path to the local API. Keep callback query strings out of access logs. Keep the API and console on loopback. A public tunnel to the whole workstation is outside this deployment model.

### Registrations and permission review

- **Slack** uses [OAuth v2](https://docs.slack.dev/authentication/installing-with-oauth/) with user scopes `channels:read` and `channels:history`. Configure a user installation and HTTPS callback ending in `/api/v1/connections/slack/callback`. The adapter verifies the workspace and user, checks [channel metadata](https://docs.slack.dev/reference/methods/conversations.info/) and reads [channel history](https://docs.slack.dev/reference/methods/conversations.history/). Provider rate limits can affect scheduled reads. [Token rotation](https://docs.slack.dev/authentication/using-token-rotation/) is supported when a refresh token is issued.
- **Jira Cloud** uses [three-legged OAuth](https://developer.atlassian.com/cloud/jira/platform/oauth-2-3lo-apps/) with `read:jira-work` and `offline_access`. Select the configured site. The adapter checks accessible resources and uses that site's Cloud ID for [projects](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-projects/) and [issue search](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issue-search/). Site consent can cover multiple projects.
- **Microsoft** uses separate [authorization code registrations](https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-auth-code-flow) for organizational accounts, each with a Web redirect URI, PKCE, delegated `User.Read` for [identity](https://learn.microsoft.com/en-us/graph/api/user-get?view=graph-rest-1.0) and `offline_access`. Use organizational directories compatible with the `organizations` endpoint. Apply any required administrator consent. Consumer accounts and application permissions are outside this adapter.
  - OneDrive adds `Files.Read` for [file metadata](https://learn.microsoft.com/en-us/graph/api/driveitem-get?view=graph-rest-1.0) and [content](https://learn.microsoft.com/en-us/graph/api/driveitem-get-content?view=graph-rest-1.0).
  - OneNote adds `Notes.Read` for [page titles](https://learn.microsoft.com/en-us/graph/api/onenote-list-pages?view=graph-rest-1.0) and [page content](https://learn.microsoft.com/en-us/graph/api/page-get?view=graph-rest-1.0).
  - Teams adds `Channel.ReadBasic.All` for [channels](https://learn.microsoft.com/en-us/graph/api/channel-get?view=graph-rest-1.0) and `ChannelMessage.Read.All` for [messages](https://learn.microsoft.com/en-us/graph/api/channel-list-messages?view=graph-rest-1.0). Evaluate this broad account permission before authorizing.

## Access, data and failure handling

- [Account routes](../backend/app/features/connections/account_routes.py) hand off consent through a single-use ticket bound to provider, user and session for up to ten minutes. Restarting the process invalidates pending consent. [Encrypted credentials](../backend/app/connectors/work_oauth.py) are bound to the owner, provider, connection and OAuth client. Authorization failures can trigger one renewal attempt per reader. If rotation fails or the provider rejects a token, reconnect and regrant as needed.
- Under `/api/v1/connections/{provider}/{connection_id}`, [source routes](../backend/app/features/connections/work_routes.py) accept `POST /lookup` with `value` and return `ref` and `title`. OneNote adds `GET /pages`. `PUT /grants/{agent_id}` rechecks the supplied `ref` with the provider. Replacing a grant requires its current `version`. A stale selection requires a refresh. The UI displays the review before saving. Direct API clients must verify the selection themselves.
- [Runtime policy](../backend/app/features/connections/policy.py) exposes only the saved provider's `_read` tool. The model cannot supply resource IDs, projects, paths or URLs. The [reader](../backend/app/connectors/work_sources.py) checks access between calls and discards results when the grant changes. It uses a per-request timeout up to six seconds and checks an 18-second budget between reads. Token renewal and blocking I/O can outlast that budget. A failed or throttled read requires a later retry.
- The OneDrive content request accepts one HTTPS download redirect to a supported SharePoint or Microsoft file host. The second request omits the bearer token. The temporary URL stays out of saved links. Keep transport debug logging disabled.
- Model input includes untrusted source text. The saved tool audit includes provider links, reference IDs and coverage flags. Links can expose workspace names, file paths and identifiers. Answers can quote source material. The runtime checks returned reference IDs and warns about limited coverage. It cannot prove that each sentence is supported. Review the linked evidence.
- **Revoke** removes one agent's grant. **Disconnect** removes the local account, encrypted credentials and its grants. Slack also attempts token revocation when connected. Remove the app grant in the provider's own account controls to withdraw upstream access, including after a local-only disconnect. Prior results and schedules remain. Review stored outputs separately. An already delivered excerpt cannot be recalled.
- All hosted providers pause in local-only mode. Existing grants can still be revoked and accounts disconnected. Gemini testing also pauses connector reads. Calendar plus GitHub remains the only supported [two-source briefing](combined-briefing.md).

## Dedicated account checklist

Use an isolated test workspace and synthetic content per provider. No real tenant was used for the automated tests. Record provider, date, scope names and pass or fail privately. Omit tokens, raw callback URLs, tenant identifiers and source text.

1. Check approved permissions and cancel consent once. Reconnect, verify account identity and confirm a second Workbench user cannot see it.
2. Create a test source and an unselected control. Review and save only the first. Verify metadata, perform a manual run and open each cited item. Confirm the control stays absent.
3. Check time and size limits. Change a document between passages, unshare a page, archive a channel or withdraw project access. Confirm stale access fails or requires review.
4. Exercise an expired credential, grant replacement from a second tab, revocation during a read and one scheduled run. Check local-only denial before reconnecting.
5. Disconnect locally and remove provider consent. Verify the account is gone and review retained answers. Clean up test data and any test schedules.

For the synthetic suite run `uv run python -m unittest test.test_work_sources` from `backend`. The [tests](../backend/test/test_work_sources.py) exercise OAuth handoffs, scopes, renewal, grants, content limits, redirects and run history. The [Chrome fixture](connector-health.md#repeatable-verification) exercises all five source reviews, access checks and revocation in the production console.
