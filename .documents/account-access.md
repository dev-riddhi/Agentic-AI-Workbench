# Getting started and account security

[Login and signup in screenshots](login-signup.md) · [Printable PDF](DeskLoom-Login-and-Signup.pdf) · [Quickstart](../README.md#windows-quickstart) · [Access matrix](access-and-scheduling.md) · [Security and runtime policy](core-reliability.md)

DeskLoom is designed for one trusted workstation. Individuals create the administrator account during installation and can use it on their own. An administrator can invite additional members. Everyone uses the same sign-in page. The API assigns the role and checks permissions on each authenticated request.

![The shared sign-in screen on a configured workstation](output/playwright/access-login.png)

To explore the product before setup, select **Try the demo**. The [demo workspace](demo-workspace.md) uses sample records and leaves accounts unchanged.

## First installation

1. Complete the [backend and console setup](../README.md#windows-quickstart). Choose **Sign in** on the homepage or open `http://127.0.0.1:3000/start`. An empty account directory opens **Set up DeskLoom** automatically. Select **For myself** or **For my team**. Both paths create an installation administrator with a personal workspace. Create a team separately in **Workspaces**.
2. In a private terminal on the host, from `backend`, run `uv run python -m database.accounts setup`. Copy the 43-character code into the setup form. It expires in 15 minutes. Generating another code replaces the previous one.
3. Enter your name, email and a unique passphrase of at least 15 characters. Select **Create administrator account**, then sign in. DeskLoom uses the email as a local identifier. No email is sent.
4. Follow the getting started guide to import a model, try a manual agent run or connect a source. Open **Settings → My account** to revisit the guide. A compatible local model and runtime must be installed separately.

![First administrator creation on a disposable installation](output/playwright/access-setup.png)

The local command stores a digest of the code. It cannot create an account on its own. The setup endpoint rechecks that the account directory is empty while claiming the code. After the first account exists, setup is unavailable. There is no public self-registration or client-selectable role.

## Invite a member

In **Settings → Members**, enter the member’s email and your current administrator password. Choose **Create invitation**. Share the code privately with the intended person, then choose **Hide code**. The raw value is only returned when issued. Check the recipient’s identity before sharing it. Anyone with the address and code can claim the invitation.

The recipient chooses **Create account** on the sign-in page and enters that address, the code, their name and their own password. The resulting account is a member. Invitations expire after 24 hours. Reissuing an invitation for the same address replaces the previous code. **Withdraw** cancels an outstanding invitation. Removing the issuer’s administrator access also blocks redemption. Removing a member requires the administrator’s current password and permanently deletes the account, its agents and stored workflows.

Members can run their own agents, use available models, manage their files, connect sources and review their own requests. Administrators also manage installation settings, membership, models and runtime controls. Use [team workspaces](team-workspaces.md) to invite existing accounts to shared agents. Team membership is separate from installation access. Hosted tenant isolation and single sign-on remain future work. Keep the services on loopback.

## Passwords, sign-out and recovery

- **Settings → My account** allows a display-name change, password change or sign-out on every device. A password change requires the current password. Changing or resetting a password revokes sessions and cancels outstanding invitations issued by the account and any outstanding password reset code. Active [two-step verification](account-security.md) and its backup codes survive password changes.
- **Forgot password?** requires a recovery code. A trusted host operator runs `uv run python -m database.accounts reset` in a private terminal from `backend`, enters the exact existing account email and shares the code securely after verifying the requester. A new code replaces the old one. Enter the email, code and new password within 15 minutes. Recovery preserves the role. Sign in again afterward.
- Protect OS access to the API service, terminal, database, backups and secrets. Someone who can operate the backend as its service user can issue recovery codes. Use dedicated OS permissions and a separate trusted browser profile for each person. Avoid shared clipboard history, screen recordings and terminal logging when handling codes.
- **Sign out everywhere** invalidates server sessions. Already open streams and running jobs can continue until their next authorization check. Disconnect personal provider accounts separately when appropriate.

## Upgrading an existing installation

Stop the services and follow the [upgrade checklist](access-and-scheduling.md#upgrade-checklist). Update frontend and API together. The [account_codes migration](../backend/alembic/revisions/account_codes.py) adds a code table and leaves existing accounts and passwords intact. Existing passwords continue to work. New passwords require 15–1,024 characters. Sign in again if an old browser session cannot resume. A schema downgrade removes outstanding codes. Backups can contain earlier authorization state. Protect and review restored credentials.

An existing administrator can continue using their original email. For legacy databases with accounts but no administrator, only the trusted host operator should use `uv run python -m database.seed` after confirming that `admin@example.com` is the intended bootstrap account. That command sets its password and grants administration. It refuses to add a fallback administrator when a different administrator already exists. Use the recovery command for routine resets.

## Implementation notes

- The [setup choice](../frontend/app/auth/login/page.tsx) selects a [welcome guide](../frontend/app/welcome/page.tsx) in memory for the immediate sign-in. It does not change the enrollment request or assign a role. The verified user profile determines which guides appear. Administrators can switch guides. Members see how to find team invitations.
- To refresh the guide images, build the console and run the [browser regression](../backend/test/browser_connections.py) with `DESKLOOM_CAPTURE_GUIDE=1`. It uses disposable accounts and saves `access-*.png` under `.documents/output/playwright`. Review the images before publishing.

- [Account routes](../backend/app/features/user/routes.py) handle setup status, session-bound browser requests, invitations, profile updates and session revocation. The [code service](../backend/app/features/user/codes.py) separates enrollment, invitation and recovery purposes. Code-issued identities and expirations are checked at redemption. Invalid account request responses omit submitted values.
- The existing JSON login and refresh API remains available to local integrations. Administrator-only directory creation continues to create members. Direct creation, deletion and changes to a member’s email or password now require the administrator’s `current_password` in the JSON body. Update API clients, including clients that send `DELETE /api/v1/users/{user_id}`. The directory cannot change administrator credentials or active team member credentials. Owners must transfer or close their teams before account removal. Unknown fields such as `is_admin` are rejected.
- The [console client](../frontend/lib/api/client.ts) holds bearer access tokens in memory. It stores session markers and an account ID locally. Resume requires the matching HttpOnly cookie, an approved origin and console headers. Refresh rotates credentials while preserving the seven-day absolute deadline. Reloading keeps the original access window and provider consent binding until rotation is due. Same-origin scripts remain part of the trusted application.
- These decisions draw on [NIST password guidance](https://pages.nist.gov/800-63-4/sp800-63b.html), [OWASP authentication guidance](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html) and [OWASP recovery guidance](https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html). Independent review, phishing-resistant factors, comprehensive compromised-password screening and hosted deployment controls remain separate work.
- From `backend`, run `uv run python -m unittest test.test_onboarding test.test_core_policy.Sessions`. The [tests](../backend/test/test_onboarding.py) cover concurrent enrollment, reissue, expiry, revocation, role enforcement, changed credentials and session rotation. The [Chrome fixture](../backend/test/browser_connections.py) uses a separate disposable database for account creation, member signup, recovery, global sign-out and member removal.
