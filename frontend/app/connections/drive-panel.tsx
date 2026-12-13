import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowUpRight, Check, HardDrive, ShieldCheck, Unplug } from "lucide-react";
import { useToast } from "@/context/toast-context";
import type { Catalog, Grant } from "@/lib/api/connections";
import { drive, type Selected } from "@/lib/api/drive";
import { googleError, type GoogleStatus } from "@/lib/api/google";
import { formatDateTime } from "@/lib/utils/date";
import { DrivePicker } from "./drive-picker";

type Props = { data: Catalog; reload: () => void };
type Agent = Catalog["agents"][number];
const schedule = (a: Agent) => a.next_run_at ? "Next run " + formatDateTime(a.next_run_at) : "No upcoming run";

export function DrivePanel({ data, reload }: Props) {
  const { toast, confirm } = useToast();
  const [status, setStatus] = useState<GoogleStatus | null>();
  const [busy, setBusy] = useState(false);
  const [selected, setSelected] = useState("");
  const id = status?.id;
  const grants = data.grants.filter(g => g.connection_id === id);
  const assigned = data.agents.filter(a => grants.some(g => g.agent_id === a.id));
  const agent = data.agents.find(a => a.id === selected);

  useEffect(() => {
    const request = new AbortController();
    drive.status(request.signal)
      .then(value => { if (!request.signal.aborted) setStatus(value); })
      .catch(() => { if (!request.signal.aborted) setStatus(null); });
    return () => request.abort();
  }, []);

  async function connect() {
    if (window.location.origin !== "http://127.0.0.1:3000") {
      toast.error("Open http://127.0.0.1:3000 to return to this session after Google consent.");
      return;
    }
    setBusy(true);
    try {
      window.location.assign(await drive.start());
    } catch (error) {
      toast.error(googleError(error));
      setBusy(false);
    }
  }

  async function remove(target?: Agent) {
    if (!id) return;
    const affected = (target ? [target] : assigned).map(a => `${a.name} · ${schedule(a)}.`).join(" ");
    if (!await confirm({
      title: target ? `Revoke Drive access for ${target.name}?` : "Disconnect Drive?",
      message: `${affected} Schedules and saved results remain. ${target ? "Further reads will be blocked." : "All Drive grants will be removed and Google revocation requested."}`,
      confirmText: target ? "Revoke access" : "Disconnect", danger: true,
    })) return;
    setBusy(true);
    try {
      if (target) {
        await drive.revoke(id, target.id);
        toast.success("Drive access revoked");
      } else {
        const result = await drive.disconnect(id);
        if (result.revoked) toast.success("Drive disconnected");
        else toast.warning("Disconnected locally. Remove Workbench access in your Google Account.");
      }
      reload();
    } catch (error) {
      toast.error(googleError(error));
      setBusy(false);
    }
  }

  return <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_17rem]">
    <section className="wb-panel min-w-0">
      <div className="flex flex-wrap items-center gap-3 p-5 sm:p-6">
        <span className="rounded-xl bg-[var(--tint)] text-[var(--accent)] p-3"><HardDrive size={22}/></span>
        <div className="min-w-0 flex-1">
          <h2 className="font-semibold text-lg">Google Drive &amp; Docs</h2>
          <p className="wb-muted">{status?.email ?? (id ? "Account unavailable" : "Read-only access")}</p>
        </div>
        {id && <button className="wb-button" disabled={busy} onClick={() => remove()}><Unplug size={15}/>Disconnect</button>}
      </div>
      {!status ? <p className="px-6 pb-5" role="status">{status === null ? "Drive unavailable. Try refreshing." : "Checking configuration…"}</p>
        : !status.configured ? <div className="p-6 space-y-2 border-t border-[var(--line)]">
          <h3 className="font-semibold">Host setup required</h3>
          <p className="wb-muted leading-6">{id ? "Restore the original credentials or disconnect this account." :
            "Enable the Drive and Docs APIs in a dedicated Google project. Configure a web client and a private token key on the backend host."}</p>
          <p className="wb-muted">See <code>.documents/drive.md</code> for setup.</p>
        </div> : !id && <div className="p-6 space-y-4 border-t border-[var(--line)]">
          <h3 className="font-semibold text-base">Connect a Google account</h3>
          <p className="wb-muted leading-6">Google grants Workbench read access to all your Drive files. You choose which files each agent can use after connecting.</p>
          <button className="wb-button wb-primary" disabled={busy || data.testing} onClick={connect}>Continue to Google <ArrowUpRight size={16}/></button>
        </div>}
      {!!assigned.length && <div className="border-t border-[var(--line)] p-5 sm:px-6 space-y-4">
        <h3 className="wb-kicker">Agent access</h3>
        {assigned.map(a => {
          const grant = grants.find(g => g.agent_id === a.id)!;
          return <div key={a.id} className="flex flex-wrap gap-3 items-center">
            <div className="flex-1 min-w-36">
              <Link href={`/agents/${a.id}`} className="wb-link">{a.name}</Link>
              <p className="wb-muted text-xs leading-5">{a.has_tools || data.testing ? "Paused · " : ""}
                {grant.resources.length} selected · {grant.actions.includes("drive_read") ? "Search and read" : "Titles only"}</p>
              <p className="wb-muted text-xs">{schedule(a)}</p>
            </div>
            <button className="wb-button" disabled={busy || !status?.configured || data.testing} onClick={() => setSelected(a.id)}>Edit</button>
            <button className="wb-icon" disabled={busy} onClick={() => remove(a)}>Revoke</button>
          </div>;
        })}
      </div>}
      {id && status?.configured && !data.testing && <div className="border-t border-[var(--line)] p-5 sm:p-6 space-y-4">
        <label className="block font-medium">Agent
          <select className="wb-input mt-2 font-normal" value={selected} onChange={e => setSelected(e.target.value)}>
            <option value="">Choose an agent</option>
            {data.agents.map(a => {
              const taken = data.grants.some(g => g.agent_id === a.id && g.connection_id !== id);
              return <option key={a.id} value={a.id} disabled={taken}>{a.name}{taken ? " · Uses another connection" : a.has_tools ? " · Tools enabled" : ""}</option>;
            })}
          </select>
        </label>
        {!agent || agent.has_tools ? <p className="wb-muted">Use an agent with all ordinary tools disabled. <Link className="wb-link" href={agent ? `/agents/${agent.id}?tab=tools` : "/agents/new"}>{agent ? "Edit tools" : "Create agent"}</Link></p> :
          <Permissions key={agent.id} id={id} agent={agent} grant={grants.find(g => g.agent_id === agent.id)} reload={reload}/>}
      </div>}
    </section>
    <aside className="wb-panel p-5 space-y-4 leading-6">
      <h3 className="font-semibold flex gap-2 items-center"><ShieldCheck size={18} className="text-[var(--accent)]"/>Read-only access</h3>
      <p className="wb-muted">Choose up to six Google Docs, Markdown or plain text files. Adding a folder selects its current direct files only.</p>
      <p className="wb-muted">Edits are included. New files and subfolders need a new selection. Files selected through a folder lose access if moved out.</p>
      <p className="wb-muted">Your local model processes the text. Saved answers can include document content.</p>
    </aside>
  </div>;
}

function Permissions({ id, agent, grant, reload }: { id: string; agent: Agent; grant?: Grant; reload: () => void }) {
  const { toast } = useToast();
  const [read, setRead] = useState(grant?.actions.includes("drive_read") ?? false);
  const [items, setItems] = useState<Selected[] | null>(grant ? null : []);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!grant) return;
    const request = new AbortController();
    drive.selected(id, agent.id, request.signal)
      .then(value => { if (!request.signal.aborted) setItems(value); })
      .catch(err => { if (!request.signal.aborted) setError(googleError(err)); });
    return () => request.abort();
  }, [id, agent.id, grant]);

  async function save() {
    if (!items?.length) return;
    setSaving(true);
    try {
      await drive.save(id, agent.id, items.map(i => i.ref), read);
      toast.success(`Drive access saved for ${agent.name}`);
      reload();
    } catch (err) {
      toast.error(googleError(err));
      setSaving(false);
    }
  }
  if (!items) return <p role="status">{error || "Checking saved files…"}</p>;
  const missing = items.some(i => i.name === null);

  return <>
    <p className="wb-muted text-xs">{schedule(agent)} · Applies to manual and scheduled runs.</p>
    <DrivePicker id={id} selected={items} change={setItems}/>
    {missing && <p role="alert">Remove unavailable files before saving, or revoke access above.</p>}
    <div className="flex flex-wrap items-center justify-between gap-4">
      <fieldset className="flex gap-4 flex-wrap">
        <legend className="font-medium mb-2">Permission</legend>
        {[false, true].map(mode => <label key={String(mode)} className="flex items-center gap-2">
          <input type="radio" name="permission" className="accent-teal-700" checked={read === mode} onChange={() => setRead(mode)}/>
          {mode ? "Search and read text" : "Search titles only"}
        </label>)}
      </fieldset>
      <button className="wb-button wb-primary" disabled={saving || missing || !items.length} onClick={save}>
        <Check size={16}/>{saving ? "Saving…" : "Save access"}
      </button>
    </div>
  </>;
}
