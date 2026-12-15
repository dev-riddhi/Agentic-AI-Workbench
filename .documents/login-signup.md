# DeskLoom login and signup guide

[Download the illustrated PDF](DeskLoom-Login-and-Signup.pdf) · [Windows setup](../README.md#windows-quickstart) · [Account security](account-security.md)

Open [DeskLoom on this workstation](http://127.0.0.1:3000/start). Everyone chooses their own password. The project maintainers do not issue logins. Each installation has its own accounts.

| What do you have? | Where to go |
| --- | --- |
| A new, empty installation | [Create the first account](#first-account) |
| An account invitation code | [Sign up as a member](#member-signup) |
| An account on this workstation | [Sign in](#sign-in) |
| An invitation to a team inside DeskLoom | [Join a team](#team-workspaces) |
| A forgotten password | [Recover access](#password-recovery) |

## First account

Choose **For myself** to start with personal agents or **For my team** to see how to invite colleagues. Both create one installation administrator with a personal workspace. You can change guides later. Creating a team is a separate action.

![First-run setup options](output/playwright/access-choice.png)

1. On the host, open a second private PowerShell terminal in `backend`. Leave the API running. With the backend environment already installed, run the following command.

   ```powershell
   .\.venv\Scripts\python.exe -m database.accounts setup
   ```

2. Enter your full name and email. Paste the entire 43-character setup code within 15 minutes. Generating a new code replaces the previous one.
3. Choose a unique passphrase of at least 15 characters, enter it twice and select **Create administrator account**. [Sign in](#sign-in) with that email and password.
4. For personal use, open **Model hub** to import a local model and start it in **Runtime Controls**. For a team, follow the invitation steps below. Reopen either guide from **Settings → My account → View getting started guide**.

![Administrator form with the team guide selected](output/playwright/access-setup.png)

If you expected to sign in or redeem an invitation and see an empty installation instead, select **I have an invitation or account**. Check with your administrator that you are on the correct workstation. Opening the local URL on another computer points to that computer.

## Invite a new user

An installation administrator can open **Settings → Members**, enter the recipient’s email, confirm their own administrator password and select **Create invitation**. Share only the code and intended address privately with the verified recipient. Select **Hide code** and sign out before handing over the workstation. Use separate trusted browser profiles.

![Installation administrator’s team guide](output/playwright/access-welcome.png)

![Invite a new account in Settings before generating a code](output/playwright/access-invite.png)

DeskLoom sends no email. The one-time code expires after 24 hours. Reissuing it for the same email invalidates the previous code. Use **Withdraw** to cancel a pending invitation. If the person already has an account, go straight to [team workspaces](#team-workspaces).

## Member signup

1. Open the sign-in page on the same installation. Select **Create account** below **Sign in**.
2. Enter your full name, the exact invited email and the private invitation code. Choose and confirm your own passphrase of at least 15 characters.
3. Select **Create account**. When **Account created** appears, sign in with your email and password. Your personal workspace is ready. Ask the team owner for a separate team invitation if needed.

![Signup form for an invited member](output/playwright/access-signup.png)

## Sign in

Administrators, team owners and members use the same form. Enter the email and password you chose, then select **Sign in**. If prompted, enter a fresh six-digit authenticator code or one unused backup code and select **Sign in** again. **Use another account** clears the form.

![Shared login form with Create account and Forgot password](output/playwright/access-login.png)

Immediately after signup, signing in with the same address opens your getting started guide. Returning users open **Agents**. Sign out when finished.

## Team workspaces

1. Any signed-in account can open **Workspaces**, enter a team name and select **Create team**. That person becomes the team owner. Being an installation administrator does not make someone the owner of every team.

   ![Create a team from Workspaces](output/playwright/access-team.png)

2. The owner or a team admin opens **People**, enters an existing local account email, selects **Invite member** and confirms their own password.

   ![Invite an existing account to the team](output/playwright/access-people.png)

3. The recipient signs in, opens **Workspaces**, checks the team and inviter, then chooses **Join team** or **Decline** within 24 hours. No signup code is needed.

   ![Team invitation with Join team and Decline](output/playwright/access-join.png)

4. If a shared agent is missing, ask a team owner or admin to grant access to that agent. They can choose hidden, view, run or edit. Personal documents and connections stay in the personal workspace. See [team permissions](team-workspaces.md).

## Password recovery

The trusted host operator verifies the requester’s identity, then runs the following command privately from `backend` and enters the account email.

```powershell
.\.venv\Scripts\python.exe -m database.accounts reset
```

Select **Forgot password?** on the sign-in page. Enter the email, private recovery code and new passphrase twice within 15 minutes. Select **Reset password** and sign in again. Reset ends existing sessions. Active two-step verification remains required. Follow the [authenticator guide](account-security.md) for backup codes.

![Recovery form with no credentials entered](output/playwright/access-reset.png)
