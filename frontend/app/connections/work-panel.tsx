import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowUpRight, CheckCircle2, ShieldCheck, Unplug } from "lucide-react";
import { useToast } from "@/context/toast-context";
import { accountError, type AccountStatus } from "@/lib/api/account";
import type { Catalog } from "@/lib/api/connections";
import { listPages, workAccounts, workNames, type Pages, type Selection, type WorkProvider } from "@/lib/api/work-sources";
import { AgentAccess, schedule } from "./agent-access";

const activity = "Up to 10 items from the past seven days, with 600 characters per item.";
const passage = "Up to 2,400 characters at a time. The agent can request more passages.";
const details = {
  slack: {
    field: "Channel ID", hint: "C01234567", account: "Public channel details and message history in this Slack workspace.",
    selection: "Messages from one public channel you’ve joined. Shared and archived channels are excluded.", limit: activity,
  },
  jira: {
    field: "Project key", hint: "REL", account: "Jira work data you can read on the authorized sites. This host uses one configured site.",
    selection: "Issue keys, summaries, statuses and update times from one Jira Cloud project.", limit: activity,
  },
  teams: {
    field: "Teams channel link", hint: "Paste the channel link with groupId", account: "Your Microsoft work profile, channel details and channel messages. Your organization may require admin consent.",
    selection: "Top-level messages from one standard Teams channel. Replies and attachments are excluded.", limit: activity,
  },
  onedrive: {
    field: "Path in My files", hint: "Plans/Launch.md", account: "Your Microsoft work profile and files in your OneDrive.",
    selection: "One UTF-8 .txt or .md file up to 128 KiB. Use the path from My files.", limit: passage,
  },
  onenote: {
    field: "Page ID", hint: "Enter an ID or choose a page below", account: "Your Microsoft work profile and OneNote notebooks.",
    selection: "Text from one page up to 131,072 characters. Images and attachments are excluded.", limit: passage,
  },
};

type Props = { provider: WorkProvider; data: Catalog; paused: boolean; reload: () => void };
type Agent = Catalog["agents"][number];

export function WorkPanel({ provider, data, paused, reload }: Props) {
  const api = workAccounts[provider];
  const title = workNames[provider];
  const info = details[provider];
  const [status, setStatus] = useState<AccountStatus>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [selected, setSelected] = useState("");
  const [value, setValue] = useState("");
  const [pages, setPages] = useState<Pages>();
  const [review, setReview] = useState<Selection>();
  const { toast, confirm } = useToast();
  const id = status?.id;
  const grants = data.grants.filter(g => g.connection_id === id);
  const agents = data.agents.filter(a => grants.some(g => g.agent_id === a.id));
  const agent = data.agents.find(a => a.id === selected);
  const previous = grants.find(g => g.agent_id === selected);

  useEffect(() => {
    const request = new AbortController();
    api.status(request.signal).then(result => {
      if (!request.signal.aborted) setStatus(result);
    }).catch(err => { if (!request.signal.aborted) setError(accountError(err)); });
    return () => request.abort();
  }, [api]);

  function input(text: string) {
    setValue(text);
    setReview(undefined);
  }

  function choose(key: string) {
    setSelected(key);
    input("");
  }

  async function perform(action: () => Promise<void>) {
    setBusy(true);
    try {
      await action();
    } catch (err) {
      toast.error(accountError(err));
    } finally {
      setBusy(false);
    }
  }

  async function connect() {
    if (window.location.origin !== "http://127.0.0.1:3000") {
      toast.error("Open http://127.0.0.1:3000 to return to this session after consent.");
      return;
    }
    window.location.assign(await api.start());
  }

  async function remove(target?: Agent) {
    if (!id) return;
    const affected = (target ? [target] : agents).map(a => `${a.name} · ${schedule(a)}.`).join(" ");
    if (!await confirm({
      title: target ? `Revoke ${title} access for ${target.name}?` : `Disconnect ${title}?`,
      message: `${affected} Schedules and saved summaries remain. ${target ? "Future reads will be blocked." :
        "This removes all local grants. Review app access in your provider account too."}`,
      confirmText: target ? "Revoke access" : "Disconnect", danger: true,
    })) return;
    await perform(async () => {
      if (target) {
        await api.revoke(id, target.id);
        toast.success(title + " access revoked");
      } else {
        const result = await api.disconnect(id);
        if (result.revoked) toast.success(title + " disconnected");
        else toast.warning(`Disconnected locally. Remove the app in your ${title} account too.`);
      }
      reload();
    });
  }

  async function save() {
    if (!id || !review || !agent || paused) return;
    await api.save(id, agent.id, review.ref, previous?.version);
    toast.success(`${title} access saved for ${agent.name}`);
    reload();
  }

  return <div className="grid gap-5 items-start lg:grid-cols-[minmax(0,1fr)_19rem]">
    <section className="wb-panel min-w-0 divide-y divide-[var(--line)]">
      <div className="flex flex-wrap items-center justify-between gap-3 p-5 sm:p-6">
        <div className="min-w-0">
          <h2 className="font-semibold text-lg">{title}</h2>
          <p className="wb-muted">{status?.login ?? (id ? "Account unavailable" : "Read-only access")}</p>
        </div>
        {id && <button className="wb-button" disabled={busy} onClick={() => remove()}><Unplug size={15}/>Disconnect</button>}
      </div>
      {error && <p role="alert" className="p-5">{error}</p>}
      {!status && !error && <p role="status" className="p-5">Checking configuration…</p>}
      {status && !status.configured && <div className="space-y-2 p-5 sm:p-6">
        <h3 className="font-semibold">Host setup required</h3>
        <p className="wb-muted">{id ? "Restore the original client and key or disconnect this account." :
          `Configure the ${title} OAuth client, callback and private token key on the backend.`}</p>
        <p>See <code>.documents/work-connectors.md</code> for setup steps.</p>
      </div>}
      {status?.configured && !id && <div className="p-5 sm:p-6 space-y-4">
        <p>{info.account} No agent receives access until you save a selection.</p>
        <button className="wb-button wb-primary" disabled={busy || paused} onClick={() => perform(connect)}>
          Continue to {title}<ArrowUpRight size={16}/>
        </button>
      </div>}
      {!!agents.length && <div className="p-5 sm:p-6 space-y-4">
        <h3 className="wb-kicker">Agent access</h3>
        {agents.map(a => {
          const grant = grants.find(g => g.agent_id === a.id)!;
          return <AgentAccess key={grant.version} agent={a} grant={grant} busy={busy}
            summary={`${title} · ${grant.resources[0]}`} paused={paused || a.has_tools}
            canEdit={!!status?.configured && !paused && !a.has_tools} edit={() => choose(a.id)} revoke={() => remove(a)}/>;
        })}
      </div>}
      {id && status?.configured && !paused && <div className="space-y-4 p-5 sm:p-6">
        <h3 className="font-semibold text-base">Agent permissions</h3>
        <label className="block font-medium">Agent
          <select className="wb-input mt-2 font-normal" value={selected} disabled={busy} onChange={e => choose(e.target.value)}>
            <option value="">Choose an agent</option>
            {data.agents.map(a => {
              const taken = data.grants.some(g => g.agent_id === a.id && g.connection_id !== id);
              return <option key={a.id} value={a.id} disabled={taken}>{a.name}{taken ? " · Uses another connection" : ""}</option>;
            })}
          </select>
        </label>
        {!agent || agent.has_tools ? <p className="wb-muted">Choose an agent with ordinary tools off.{" "}
          <Link className="wb-link" href={agent ? `/agents/${agent.id}?tab=tools` : "/agents/new"}>{agent ? "Edit tools" : "Create agent"}</Link>
        </p> : <>
          <label className="block font-medium">{info.field}
            <input className="wb-input mt-2 font-normal" autoComplete="off" maxLength={1500}
              value={value} placeholder={info.hint} disabled={busy} onChange={e => input(e.target.value)}/>
          </label>
          {provider === "onenote" && (pages ? <>
            <select aria-label="Recent pages" className="wb-input" disabled={busy} value={value}
              onChange={e => input(e.target.value)}>
              <option value="">Choose a page</option>
              {pages.entries.map(page => <option value={page.ref} key={page.ref}>{page.title}</option>)}
            </select>
            {pages.limited && <p className="wb-muted">Showing 30 pages. Enter another page ID above.</p>}
          </> : <button className="wb-button" disabled={busy} onClick={() => perform(async () => setPages(await listPages(id)))}>
            List recent pages
          </button>)}
          {review ? <div className="p-4 rounded-xl bg-[var(--tint)] space-y-3">
            <div role="status">
              <h4 className="flex items-center gap-2 font-semibold"><CheckCircle2 className="shrink-0" size={17}/>{review.title}</h4>
              <p className="wb-muted text-xs mt-1">{review.ref}</p>
            </div>
            <p>{agent.name} can read this source on manual and scheduled runs, including future updates. {schedule(agent)}.</p>
            {previous && <p>This replaces the current selection.</p>}
            <button className="wb-button wb-primary" disabled={busy} onClick={() => perform(save)}>Save access</button>
          </div> : <button className="wb-button" disabled={busy || !value.trim()}
            onClick={() => perform(async () => setReview(await api.lookup(id, value.trim())))}>
            {busy ? "Checking…" : "Review source"}
          </button>}
        </>}
      </div>}
    </section>
    <aside className="wb-panel p-5 space-y-4 leading-6">
      <h3 className="font-semibold flex items-center gap-2"><ShieldCheck size={18}/>Read-only permissions</h3>
      {id && <div><p className="wb-kicker mb-1">Account access</p><p>{info.account}</p></div>}
      <div><p className="wb-kicker mb-1">One source per agent</p><p>{info.selection}</p></div>
      <div><p className="wb-kicker mb-1">Per read</p><p>{info.limit}</p></div>
      <p className="wb-muted text-xs leading-5">Saved answers may include source text. Links open the current item in {title}.</p>
    </aside>
  </div>;
}
