import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowUpRight, Check, Mail, ShieldCheck, Unplug } from "lucide-react";
import { useToast } from "@/context/toast-context";
import type { Catalog, Grant } from "@/lib/api/connections";
import { gmail, type Label, type ThreadPage } from "@/lib/api/gmail";
import { accountError, type AccountStatus } from "@/lib/api/account";
import { formatDateTime } from "@/lib/utils/date";

type Props = { data: Catalog; reload: () => void };
type Agent = Catalog["agents"][number];
const schedule = (a: Agent) => a.next_run_at ? "Next run " + formatDateTime(a.next_run_at) : "No upcoming run";

export function GmailPanel({ data, reload }: Props) {
  const [account, setAccount] = useState<AccountStatus>();
  const [labels, setLabels] = useState<Label[]>();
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
    gmail.status(signal).then(async result => {
      if (signal.aborted) return;
      setAccount(result);
      if (result.id && result.configured && !data.testing) {
        const choices = await gmail.labels(result.id, signal);
        if (!signal.aborted) setLabels(choices);
      }
    }).catch(err => { if (!signal.aborted) setError(accountError(err)); });
    return () => request.abort();
  }, [data.testing]);

  async function connect() {
    if (window.location.origin !== "http://127.0.0.1:3000") {
      toast.error("Open the console on http://127.0.0.1:3000 to return to this session after Google consent.");
      return;
    }
    setBusy(true);
    try {
      window.location.assign(await gmail.start());
    } catch (err) {
      toast.error(accountError(err));
      setBusy(false);
    }
  }

  async function remove(target?: Agent) {
    if (!id) return;
    const affected = (target ? [target] : agents).map(a => `${a.name} · ${schedule(a)}.`).join(" ");
    if (!await confirm({
      title: target ? `Revoke Gmail access for ${target.name}?` : "Disconnect Gmail?",
      message: `${affected} Schedules and saved summaries remain. ${target ? "Future requests will be blocked." : "All Gmail grants will be removed and Google revocation requested."}`,
      confirmText: target ? "Revoke access" : "Disconnect", danger: true,
    })) return;
    setBusy(true);
    try {
      if (target) {
        await gmail.revoke(id, target.id);
        toast.success("Gmail access revoked");
      } else {
        const result = await gmail.disconnect(id);
        if (result.revoked) toast.success("Gmail disconnected");
        else toast.warning("Disconnected locally. Remove Workbench access in your Google Account.");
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
        <span className="p-3 rounded-xl bg-[var(--tint)] text-[var(--accent)]"><Mail size={22}/></span>
        <div className="min-w-0 flex-1"><h2 className="font-semibold text-lg">Gmail</h2>
          <p className="wb-muted">{account?.email ?? (id ? "Account unavailable" : "Read-only access")}</p>
        </div>
        {id && <button className="wb-button" disabled={busy} onClick={() => remove()}><Unplug size={15}/>Disconnect</button>}
      </div>
      {error && <p className="px-6 pb-5 text-amber-800 dark:text-amber-300" role="alert">{error}</p>}
      {!account && !error && <p role="status" className="px-6 pb-5">Checking configuration…</p>}
      {account && !account.configured && <div className="space-y-3 p-6 border-t border-[var(--line)]">
        <h3 className="font-semibold">Host setup required</h3>
        <p className="wb-muted leading-6">{id ? "Restore the original encryption key and OAuth client or disconnect the account."
          : "Set up a Google OAuth web client and a private token encryption key on the backend host."}</p>
        <p className="wb-muted">See <code>.documents/gmail.md</code> for the callback address and setup steps.</p>
      </div>}
      {account?.configured && !id && <div className="space-y-4 p-6 border-t border-[var(--line)]">
        <h3 className="font-semibold text-base">Connect a Google account</h3>
        <p className="wb-muted leading-6">Google grants Workbench read access to your entire mailbox. Workbench applies label and thread limits to each agent. No agent gets access until you save a permission.</p>
        <button className="wb-button wb-primary" disabled={busy || data.testing} onClick={connect}>Continue to Google <ArrowUpRight size={16}/></button>
      </div>}
      {!!agents.length && <div className="p-5 sm:px-6 space-y-4 border-t border-[var(--line)]">
        <h3 className="wb-kicker">Agent access</h3>
        {agents.map(a => {
          const [label, thread] = grants.find(g => g.agent_id === a.id)!.resources;
          return <div key={a.id} className="flex flex-wrap gap-3 items-center">
            <div className="flex-1 min-w-40">
              <Link className="wb-link" href={`/agents/${a.id}`}>{a.name}</Link>
              <p className="wb-muted text-xs leading-5">{a.has_tools || data.testing ? "Paused · " : ""}
                {labels?.find(l => l.id === label)?.name ?? label} · {thread ? "Read thread " + thread : "Search headers only"}</p>
              <p className="wb-muted text-xs">{schedule(a)}</p>
            </div>
            <button className="wb-button" disabled={busy || !labels} onClick={() => setSelected(a.id)}>Edit</button>
            <button className="wb-icon" disabled={busy} onClick={() => remove(a)}>Revoke</button>
          </div>;
        })}
      </div>}
      {id && !data.testing && account?.configured && !error && !labels && <p role="status" className="px-6 pb-5">Checking labels with Google…</p>}
      {id && labels && <div className="p-5 sm:p-6 space-y-4 border-t border-[var(--line)]">
        <h3 className="font-semibold text-base">Agent permissions</h3>
        <label className="block font-medium">Agent
          <select className="wb-input mt-2 font-normal" value={selected} onChange={e => setSelected(e.target.value)}>
            <option value="">Choose an agent</option>
            {data.agents.map(a => {
              const taken = data.grants.some(g => g.agent_id === a.id && g.connection_id !== id);
              return <option key={a.id} value={a.id} disabled={taken}>{a.name}{taken ? " · Uses another connection" : a.has_tools ? " · Tools enabled" : ""}</option>;
            })}
          </select>
        </label>
        {!agent || agent.has_tools ? <p className="wb-muted">Use an agent with all ordinary tools off. <Link className="wb-link" href={agent ? `/agents/${agent.id}?tab=tools` : "/agents/new"}>{agent ? "Edit tools" : "Create agent"}</Link></p>
          : <PermissionForm key={agent.id} agent={agent} id={id} labels={labels} reload={reload}
              grant={grants.find(g => g.agent_id === agent.id)}/>}
      </div>}
    </section>
    <aside className="wb-panel space-y-4 p-5 text-sm leading-6">
      <h3 className="font-semibold flex items-center gap-2"><ShieldCheck size={18} className="text-[var(--accent)]"/>Read-only pilot</h3>
      <p className="wb-muted">Agents search recent subjects and senders in one label. You can also let them read one conversation.</p>
      <p className="wb-muted">Google receives mailbox requests. Your local model processes the returned text. Saved results may include email content.</p>
      <p className="wb-muted">No sending, drafts, attachment downloads or mailbox changes.</p>
    </aside>
  </div>;
}

function PermissionForm({ agent, id, labels, grant, reload }: {
  agent: Agent; id: string; labels: Label[]; grant?: Grant; reload: () => void;
}) {
  const { toast } = useToast();
  const [label, setLabel] = useState(grant?.resources[0] ?? "INBOX");
  const [thread, setThread] = useState<string | null>(grant?.resources[1] ?? null);
  const [browse, setBrowse] = useState(!!thread);
  const [saving, setSaving] = useState(false);
  const valid = labels.some(l => l.id === label);

  async function save() {
    setSaving(true);
    try {
      await gmail.save(id, agent.id, label, thread);
      toast.success(`Gmail access saved for ${agent.name}`);
      reload();
    } catch (err) {
      toast.error(accountError(err));
      setSaving(false);
    }
  }

  return <>
    <p className="wb-muted text-xs">{schedule(agent)} · Applies to manual and scheduled runs.</p>
    <label className="block font-medium">Search label
      <select className="wb-input mt-2 font-normal" value={label} onChange={e => {
        setLabel(e.target.value); setThread(null); setBrowse(false);
      }}>
        {!valid && <option disabled value={label}>Label unavailable</option>}
        {labels.map(row => <option key={row.id} value={row.id}>{row.name}</option>)}
      </select>
    </label>
    <label className="flex items-center gap-2 font-medium">
      <input type="checkbox" className="size-4 accent-teal-700" checked={browse} disabled={!valid}
        onChange={e => { setBrowse(e.target.checked); setThread(null); }}/>
      Also read one thread
    </label>
    {browse && valid && <ThreadPicker id={id} label={label} selected={thread} choose={setThread}/>}
    <div className="flex flex-wrap gap-3 items-center justify-between">
      <p className="wb-muted max-w-sm text-xs leading-5">{browse
        ? "Includes future replies in this label. Plain text only, up to five messages per read."
        : "Search covers recent subjects, senders and dates. Message bodies stay private."}</p>
      <button className="wb-button wb-primary" onClick={save} disabled={saving || !valid || (browse && !thread)}>
        <Check size={16}/>{saving ? "Saving…" : "Save access"}
      </button>
    </div>
  </>;
}

function ThreadPicker({ id, label, selected, choose }: {
  id: string; label: string; selected: string | null; choose: (id: string) => void;
}) {
  const [page, setPage] = useState(1);
  const [result, setResult] = useState<ThreadPage>();
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    gmail.threads(id, label, page, controller.signal)
      .then(value => { if (!controller.signal.aborted) setResult(value); })
      .catch(err => { if (!controller.signal.aborted) setError(accountError(err)); });
    return () => controller.abort();
  }, [id, label, page]);

  function change(next: number) {
    setResult(undefined);
    setError("");
    setPage(next);
  }

  return <fieldset className="rounded-xl border border-[var(--line)] overflow-hidden">
    <legend className="sr-only">Recent threads</legend>
    {!result ? <p role="status" className="p-4">{error || "Loading recent threads…"}</p> : <>
      {!result.matches.length && <p className="wb-muted p-4">No eligible messages on this page.</p>}
      {result.matches.map(row => <label key={row.thread_id} className="flex items-center gap-3 p-3 border-b border-[var(--line)] cursor-pointer has-checked:bg-[var(--tint)]">
        <input type="radio" name="thread" className="accent-teal-700 shrink-0" checked={selected === row.thread_id}
          onChange={() => choose(row.thread_id)}/>
        <span className="min-w-0"><span className="block truncate font-medium">{row.subject}</span>
          <span className="block truncate wb-muted text-xs mt-1">{row.sender} · {row.date}</span>
        </span>
      </label>)}
      <div className="flex flex-wrap items-center gap-2 p-3">
        <span className="wb-muted mr-auto text-xs">{selected ? "Selected " + selected : "Page " + page}</span>
        <button className="wb-button" disabled={page === 1} onClick={() => change(page - 1)}>Previous</button>
        <button className="wb-button" disabled={!result.next_page} onClick={() => change(page + 1)}>Next</button>
      </div>
    </>}
  </fieldset>;
}
