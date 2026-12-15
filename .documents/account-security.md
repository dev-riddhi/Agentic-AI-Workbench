# Account security

Use **Settings → My account** to review active sessions, end a different session or enroll an authenticator. A browser label comes from a coarse user-agent match. It does not prove device identity. The activity list shows the latest 20 of up to 50 sign-in and security events per account. It records a timestamp, action and client label, without raw user-agent strings, codes or IP addresses. It is not a full audit log.

## Before enabling verification

1. Back up the database and existing secrets before upgrading. The API applies the `account_security` migration on startup. Existing users retain their passwords and sessions. Authentication remains password-only until enrollment succeeds.
2. In a private terminal in `backend` run `uv run python -m database.accounts key` once. Store its output as `WORKBENCH_MFA_KEY` in the API service environment. Use the same value after restarts. Keep it out of Git, logs, frontend variables and database backups. Protect a separate backup of the key. Restart the API.
3. Select **Set up authenticator** and confirm your password. Scan the locally generated QR code or enter the secret into a trusted authenticator. Both represent the same secret. Confirm with your password and a fresh code within ten minutes in the same session. Restarting setup supersedes a pending enrollment.
4. Save the eight backup codes somewhere separate from your authenticator. Each works once. They appear only immediately after enrollment or replacement. Enabling, disabling and replacing codes end other sessions.

To replace a lost phone, sign in with a backup code and disable verification with your password and a **different** unused backup code. Set up the replacement device. Replace backup codes before the supply runs low. If the server key is lost, restore it or use backup codes. A [password reset](account-access.md) leaves active two-step verification in place. There is no administrator bypass if both the authenticator and all backup codes are lost. Downgrade refuses to remove active factors.

## API and limits

Both sign-in routes validate the password first. A 401 with `Second factor required.` asks the client to resubmit the credentials with `verification_code`. The server accepts a six-digit [TOTP](https://www.rfc-editor.org/rfc/rfc6238) for the current, preceding or following 30-second period only when newer than the last accepted period, or a single-use backup code. Keep clocks synchronized. Claims and session issuance share the SQLite write transaction. Secrets use Fernet encryption. The database stores SHA-256 digests of random 80-bit backup codes.

Under `/api/v1/users/me/security`, GET returns status, sessions and activity. POST `/setup` accepts `current_password`. POST `/factor/enable`, `/factor/replace` and `/factor/disable` also require `code`. DELETE `/sessions/{family}` revokes another session across refresh rotations. Identifiers are scoped to the signed-in user. Use ordinary sign-out for the current session.

New passphrases require at least 15 characters excluding surrounding whitespace, with a maximum of 1,024 total. A small local list and a repetition check catch some predictable choices. Comprehensive breached-password screening remains open. Authenticator codes can be phished. See [NIST password guidance](https://pages.nist.gov/800-63-4/sp800-63b.html) and [OWASP MFA guidance](https://cheatsheetseries.owasp.org/cheatsheets/Multifactor_Authentication_Cheat_Sheet.html).

From `backend` run `uv run python -m unittest test.test_security test.test_core_policy.Sessions test.test_onboarding`. The [browser fixture](../backend/test/browser_connections.py) exercises enrollment and backup sign-in against a disposable installation with a temporary key.
