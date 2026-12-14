# Personal and team workspaces

[Account setup](account-access.md) · [Upgrade checklist](access-and-scheduling.md#upgrade-checklist) · [Console](frontend.md)

A Workbench account starts with a **Personal workspace**. Agents, documents, connections, scheduled jobs, saved outputs, conversations and automation approvals there belong to that account. **Workspaces** opens the switcher and lists incoming invitations. Each team has its own URL, membership list, shared agents and activity history. Different tabs can show different teams. Selecting Personal workspace returns to your own Agents page.

![Managing access to a shared agent](output/playwright/teams.png)

## Create a team and share an agent

1. Sign in, select **Workspaces**, give the team a name and choose **Create team**. You become its owner. The short identifier distinguishes teams with the same name.
2. In **People**, enter an existing Workbench account email, then confirm your own password. The person receives an in-app invitation that lasts 24 hours. They can check the inviter’s email in **Workspaces** and choose **Join team** or **Decline**. No email is sent. For a new user, an installation administrator first follows [account enrollment](account-access.md#invite-a-member).
3. Under **Shared agents**, choose **New shared agent**. Enter a name and instructions or choose **Copy personal instructions**. Review and remove private details before saving. This creates an independent definition. Future personal edits do not update the copy. Tools, schedules, documents, connection grants and execution history stay personal.
4. Choose the agent and set a permission for each active member. Confirm your password to apply the change. By default only managers see a new agent. Members can refresh their team page after a permission change.
5. Start a local model from Runtime using an installation administrator account. A member with run access can submit a prompt. The answer appears only in that view. Select **Activity** as a team manager to inspect changes and run outcomes.

[View a member’s run on a phone](output/playwright/teams-mobile.png)

## Who can do what

| Team role | Permissions |
| --- | --- |
| Owner | All team controls. Can appoint or demote admins, transfer ownership and close the team. |
| Admin | Read, run, edit, create and delete shared agents. Grant agent access, invite and remove ordinary members, withdraw pending invitations and read activity. |
| Member | See the active roster and assigned agents. Each agent can be hidden, view only, run or edit. Run includes view. Edit includes run. Members cannot grant access. |
| Invited | See the invitation and accept or decline it. Team contents are unavailable until acceptance. |

Team roles are independent from the installation administrator flag. Installation administrators have no implicit team membership. The personal sidebar and notifications stay tied to the signed-in account. All active members see names. Managers also see account emails. Invitations disclose the inviter’s email and reveal whether a specified account can be invited. Use only on a trusted installation.

**Transfer and departure.** Verify the recipient before transferring ownership. The recipient immediately becomes owner and the previous owner becomes an admin. A unique database index and one transaction protect the owner slot. An owner must transfer ownership before leaving. Admins and members can leave from People. Removing a member clears their grants, and rejoining starts with no access. Demoting an admin cancels outstanding invitations they issued and resets their agent access.

**Account administration.** The installation directory blocks deletion of owners and changes to active team members’ credentials. Use password change or host-assisted recovery for those accounts. Removing a non-owner account also removes its team memberships and grants. **Close team** requires the owner’s password and removal of all other active members. Closing permanently deletes team definitions, invitations and activity. Back up first.

## Execution and isolation

- [Shared agents](../backend/app/features/teams/agents.py) make one manual request to the supervised llama.cpp process on loopback, even if Gemini testing is enabled for personal use. There is no tool execution, remote fallback, automatic model startup or shared scheduling. Only the agent’s instructions and the current prompt are supplied. The model process and host remain trusted.
- The [team policy](../backend/app/features/teams/policy.py) checks the authenticated session, membership and applicable permission on the server. Each mutation uses a SQLite write transaction. The run releases that transaction during inference, then rechecks session, membership, permission changes and instruction revision before returning a result. Revocation cannot undo work already submitted or erase content someone already viewed. Refresh or leave the page to clear previously displayed results.
- The activity feed stores actor and target names and IDs, event type, UTC time, applicable member ID and agent revision. Before acceptance, invitation events refer to the invitation ID and withhold the invitee’s profile name and account ID. It excludes passwords, instructions, prompts and generated text. Managers can page through 30 events at a time. Host logs and backups have separate retention. The history is local and can be changed by someone with database access. A crash can leave a start event without a matching outcome.
- Limits for the workstation pilot include 25 owned teams at creation, 100 memberships including pending invitations per team, 100 shared agents per team, 8,000 characters per prompt or instruction and two concurrent team requests. Results from timed-out reads are discarded. The model can continue computing after the caller stops waiting.
- These are application-level boundaries within one trusted workstation and one SQLite database. Continue using non-sensitive data. Hosted multitenancy, separate organization storage, shared connector credentials, independent model servers and an external audit archive remain future work.

## Upgrade and verification

Stop services and back up the [database and files](access-and-scheduling.md#upgrade-checklist). Deploy the matching console and API. Startup applies [team_spaces](../backend/alembic/revisions/team_spaces.py) after `account_codes`. Existing personal resources stay in place. Downgrading drops the five team tables including activity. Restore the full backup to recover team data.

The [membership routes](../backend/app/features/teams/routes.py) and [agent routes](../backend/app/features/teams/agents.py) live under `/api/v1/teams`. Team IDs in URLs select a workspace. Personal routes continue to use the authenticated owner.

Run `uv run python -m unittest test.test_teams` in `backend`. [API tests](../backend/test/test_teams.py) cover migrations, cross-team denial, invitation races, transfer, per-agent permissions, run revocation, loopback requests and activity pagination. The [browser test](../backend/test/teams.js) uses two disposable accounts and a simulated model response. See [CI](ci.md) for the production build and browser fixture. Validate actual model behavior on a configured workstation separately.
