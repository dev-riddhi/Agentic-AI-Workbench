import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowUpRight, CalendarDays, GitPullRequest, Mail, ShieldCheck, Unplug } from "lucide-react";
import { useToast } from "@/context/toast-context";
import type { Catalog, Grant } from "@/lib/api/connections";
import { gmail, type Label } from "@/lib/api/gmail";
import { accountError, type AccountStatus } from "@/lib/api/account";
import { AgentAccess, schedule } from "./agent-access";
import { calendar, type CalendarList } from "@/lib/api/calendar";
import { CalendarPermissions, calendarSummary } from "./calendar-permissions";
import { github, type RepositoryList } from "@/lib/api/github";
import { GitHubPermissions, githubSummary } from "./github-permissions";
import { GmailPermissions } from "./gmail-panel";

type Inventory = { type: "gmail"; labels: Label[] } | { type: "calendar"; list: CalendarList }
  | { type: "github"; list: RepositoryList };
const providers = {
  gmail: { api: gmail, title: "Gmail", service: "Google", icon: Mail, resources: "labels" },
  calendar: { api: calendar, title: "Google Calendar", service: "Google", icon: CalendarDays, resources: "calendars" },
  github: { api: github, title: "GitHub", service: "GitHub", icon: GitPullRequest, resources: "repositories" },
};
type Props = { provider: keyof typeof providers; data: Catalog; reload: () => void };
type Agent = Catalog["agents"][number];

function sourceSummary(grant: Grant) {
  return grant.provider === "calendar" ? "Calendar · " + calendarSummary(grant) : "GitHub · " + githubSummary(grant);
}

export function AccountPanel({ provider, data, reload }: Props) {
  const { api, title, service, icon: Icon, resources } = providers[provider];
  const isCalendar = provider === "calendar";
  const isGitHub = provider === "github";
  const partner = isCalendar ? "github" : isGitHub ? "calendar" : null;
  function companion(agentId: string) {
    const grant = data.grants.find(g => g.agent_id === agentId && g.provider === partner);
    if (grant) return { grant, summary: sourceSummary(grant) };
  }
  const [account, setAccount] = useState<AccountStatus>();
  const [inventory, setInventory] = useState<Inventory>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [selected, setSelected] = useState("");
  const { toast, confirm } = useToast();
  const id = account?.id;
  const grants = data.grants.filter(g => g.connection_id === id);
  const agents = data.agents.filter(a => grants.some(g => g.agent_id === a.id));
  const agent = data.agents.find(a => a.id === selected);

  useEffect(() => {
    const request = new AbortController();
    const { signal } = request;
    api.status(signal).then(async result => {
      if (signal.aborted) return;
      setAccount(result);
      if (result.id && result.configured && !data.testing) {
        const choices: Inventory = isGitHub
          ? { type: "github", list: await github.list(result.id, signal) }
          : isCalendar
            ? { type: "calendar", list: await calendar.list(result.id, signal) }
            : { type: "gmail", labels: await gmail.labels(result.id, signal) };
        if (!signal.aborted) setInventory(choices);
      }
    }).catch(err => { if (!signal.aborted) setError(accountError(err)); });
    return () => request.abort();
  }, [api, data.testing, isCalendar, isGitHub]);

  async function connect() {
    if (window.location.origin !== "http://127.0.0.1:3000") {
      toast.error("Open the console on http://127.0.0.1:3000 to return to this session after consent.");
      return;
    }
    setBusy(true);
    try {
      window.location.assign(await api.start());
    } catch (err) {
      toast.error(accountError(err));
      setBusy(false);
    }
  }

  async function remove(target?: Agent) {
    if (!id) return;
    const affected = (target ? [target] : agents).map(a => `${a.name} · ${schedule(a)}.`).join(" ");
    if (!await confirm({
      title: target ? `Revoke ${title} access for ${target.name}?` : `Disconnect ${title}?`,
      message: `${affected} Schedules and saved summaries remain. Other connections keep their permissions. ${target ? "Future requests will be blocked." : `All ${title} grants will be removed and revocation requested from ${service}.`}`,
      confirmText: target ? "Revoke access" : "Disconnect", danger: true,
    })) return;
    setBusy(true);
    try {
      if (target) {
        await api.revoke(id, target.id);
        toast.success(title + " access revoked");
      } else {
        const result = await api.disconnect(id);
        if (result.revoked) toast.success(title + " disconnected");
        else toast.warning(`Disconnected locally. Remove Workbench access in your ${service} account.`);
      }
      reload();
    } catch (err) {
      toast.error(accountError(err));
      setBusy(false);
    }
  }

  return <div className="grid gap-5 items-start lg:grid-cols-[minmax(0,1fr)_18rem]">
    <section className="wb-panel min-w-0">
      <div className="flex flex-wrap items-center gap-3 p-5 sm:p-6">
        <span className="p-3 rounded-xl bg-[var(--tint)] text-[var(--accent)]"><Icon size={22}/></span>
        <div className="min-w-0 flex-1"><h2 className="font-semibold text-lg">{title}</h2>
          <p className="wb-muted">{account?.login ?? account?.email ?? (id ? "Account unavailable" : "Read-only access")}</p>
        </div>
        {id && <button className="wb-button" disabled={busy} onClick={() => remove()}><Unplug size={15}/>Disconnect</button>}
      </div>
      {error && <p className="px-6 pb-5 text-amber-800 dark:text-amber-300" role="alert">{error}</p>}
      {!account && !error && <p role="status" className="px-6 pb-5">Checking configuration…</p>}
      {account && !account.configured && <div className="space-y-3 p-6 border-t border-[var(--line)]">
        <h3 className="font-semibold">Host setup required</h3>
        <p className="wb-muted leading-6">{id ? "Restore the original encryption key and OAuth client or disconnect the account."
          : isGitHub ? "Configure a GitHub App with read-only Issues and Pull requests permissions and a private token key on the backend."
          : "Set up a Google OAuth web client and a private token encryption key on the backend host."}</p>
        <p className="wb-muted">See <code>.documents/{provider}.md</code> for the callback address and setup steps.</p>
      </div>}
      {account?.configured && !id && <div className="space-y-4 p-6 border-t border-[var(--line)]">
        <h3 className="font-semibold text-base">Connect a {service} account</h3>
        <p className="wb-muted leading-6">{isGitHub
          ? "Install the Workbench GitHub App on selected repositories first. Authorize your GitHub account to choose repositories for each agent."
          : isCalendar
          ? "Google grants Workbench read access to your calendar list and events. You choose calendars, dates and title access for each agent."
          : "Google grants Workbench read access to your entire mailbox. Workbench applies label and thread limits to each agent."} No agent gets access until you save a permission.</p>
        <button className="wb-button wb-primary" disabled={busy || data.testing} onClick={connect}>Continue to {service} <ArrowUpRight size={16}/></button>
      </div>}
      {!!agents.length && <div className="p-5 sm:px-6 space-y-4 border-t border-[var(--line)]">
        <h3 className="wb-kicker">Agent access</h3>
        {agents.map(a => {
          const grant = grants.find(g => g.agent_id === a.id)!;
          const paired = companion(a.id);
          const [label, thread] = grant.resources;
          const labels = inventory?.type === "gmail" ? inventory.labels : [];
          const mailbox = labels.find(l => l.id === label)?.name ?? label;
          return <AgentAccess key={grant.version} agent={a} grant={grant} busy={busy}
            paused={a.has_tools || data.testing} canEdit={!!inventory}
            summary={partner ? sourceSummary(grant) + (paired ? " / " + paired.summary : "")
              : `${mailbox} · ${thread ? "Read thread " + thread : "Search headers only"}`}
            edit={() => setSelected(a.id)} revoke={() => remove(a)}/>;
        })}
      </div>}
      {id && !data.testing && account?.configured && !error && !inventory && <p role="status" className="px-6 pb-5">Checking {resources} with {service}…</p>}
      {id && inventory && <div className="p-5 sm:p-6 space-y-4 border-t border-[var(--line)]">
        <h3 className="font-semibold text-base">Agent permissions</h3>
        <label className="block font-medium">Agent
          <select className="wb-input mt-2 font-normal" value={selected} onChange={e => setSelected(e.target.value)}>
            <option value="">Choose an agent</option>
            {data.agents.map(a => {
              const taken = data.grants.some(g => g.agent_id === a.id && g.connection_id !== id && g.provider !== partner);
              return <option key={a.id} value={a.id} disabled={taken}>{a.name}{taken ? " · Uses another connection" : a.has_tools ? " · Tools enabled" : ""}</option>;
            })}
          </select>
        </label>
        {!agent || agent.has_tools ? <p className="wb-muted">Use an agent with all ordinary tools off. <Link className="wb-link" href={agent ? `/agents/${agent.id}?tab=tools` : "/agents/new"}>{agent ? "Edit tools" : "Create agent"}</Link></p>
          : inventory.type === "github"
            ? <GitHubPermissions key={agent.id} agent={agent} id={id} list={inventory.list} reload={reload} companion={companion(agent.id)}
                grant={grants.find(g => g.agent_id === agent.id)}/>
          : inventory.type === "calendar"
            ? <CalendarPermissions key={agent.id} agent={agent} id={id} list={inventory.list} reload={reload} companion={companion(agent.id)}
                grant={grants.find(g => g.agent_id === agent.id)}/>
            : <GmailPermissions key={agent.id} agent={agent} id={id} labels={inventory.labels} reload={reload}
                grant={grants.find(g => g.agent_id === agent.id)}/>}
      </div>}
    </section>
    <aside className="wb-panel space-y-4 p-5 text-sm leading-6">
      <h3 className="font-semibold flex items-center gap-2"><ShieldCheck size={18} className="text-[var(--accent)]"/>Read-only pilot</h3>
      {partner && <p className="rounded-lg bg-[var(--tint)] p-3">For a combined briefing, choose the same agent in Calendar and GitHub. Review both sources before saving.</p>}
      {isGitHub ? <>
        <p className="wb-muted">Agents see recent issue and pull request titles, states and review requests. Each repository includes up to 10 issues and 10 pull requests.</p>
        <p className="wb-muted">Include descriptions to let your local model read excerpts. Saved answers may repeat text. Run history links back to GitHub.</p>
        <p className="wb-muted">No code, diffs or comments are requested. Agents cannot post, approve or merge.</p>
      </> : isCalendar ? <>
        <p className="wb-muted">Each day starts at midnight in the selected calendar’s time zone. Your next briefing includes new events within the rolling window.</p>
        <p className="wb-muted">Times only shares start, end and status. With titles enabled, saved answers can include event names and runs can link to events. Private and confidential events hide titles and links.</p>
        <p className="wb-muted">Descriptions, guest lists and conference fields are excluded. Agents cannot send invitations or change events.</p>
      </> : <>
        <p className="wb-muted">Agents search recent subjects and senders in one label. You can also let them read one conversation.</p>
        <p className="wb-muted">Google receives mailbox requests. Your local model processes the returned text. Saved results may include email content.</p>
        <p className="wb-muted">No sending, drafts, attachment downloads or mailbox changes.</p>
      </>}
    </aside>
  </div>;
}
