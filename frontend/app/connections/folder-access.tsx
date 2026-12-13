import { useEffect, useState } from "react";
import Link from "next/link";
import { Bot, Check, FileText, Search, Unplug } from "lucide-react";
import { formatDateTime } from "@/lib/utils/date";
import { useToast } from "@/context/toast-context";
import { connections, type Catalog, type Connection, type Grant, type Inventory } from "@/lib/api/connections";

type Props = { item: Connection; data: Catalog; limit: number; reload: () => void };
type Agent = Catalog["agents"][number];

function schedule(agent: Agent) {
  return agent.next_run_at ? "Next run " + formatDateTime(agent.next_run_at) : "No upcoming run";
}

export function FolderAccess({ item, data, limit, reload }: Props) {
  const { toast, confirm } = useToast();
  const [inventory, setInventory] = useState<Inventory | null>();
  const [busy, setBusy] = useState(false);
  const [agentId, setAgentId] = useState("");
  const grants = data.grants.filter(g => g.connection_id === item.id);
  const assigned = data.agents.filter(a => grants.some(g => g.agent_id === a.id));
  const agent = data.agents.find(a => a.id === agentId);
  const grant = grants.find(g => g.agent_id === agentId);

  useEffect(() => {
    const request = new AbortController();
    connections.notes(item.id, request.signal)
      .then(result => { if (!request.signal.aborted) setInventory(result); })
      .catch(() => { if (!request.signal.aborted) setInventory(null); });
    return () => request.abort();
  }, [item.id]);

  async function remove(target?: Agent) {
    const affected = target ? [target] : assigned;
    const title = target ? `Revoke access for ${target.name}?` : `Disconnect ${item.alias}?`;
    const details = affected.map(a => `${a.name} · ${schedule(a)}`).join(". ");
    if (!await confirm({ title, danger: true, confirmText: target ? "Revoke access" : "Disconnect",
      message: `${details} Access stops on the next tool call. Schedules and saved results remain. Reconnecting requires new permissions.` })) return;
    setBusy(true);
    try {
      if (target) await connections.revoke(item.id, target.id);
      else await connections.disconnect(item.id);
      toast.success(target ? "Access revoked" : "Folder disconnected");
      reload();
    } catch {
      toast.error("Could not remove access. Refresh to check permissions.");
      setBusy(false);
    }
  }

  return <section className="wb-panel">
    <div className="flex flex-wrap gap-3 items-center justify-between p-5 sm:px-6">
      <div><h2 className="text-xl font-semibold tracking-tight">{item.alias}</h2>
        <p role="status" className="wb-muted mt-1 text-xs">{inventory
          ? `${inventory.notes.length} notes · ${assigned.length} ${assigned.length === 1 ? "agent" : "agents"} with access`
          : inventory === null ? "Folder unavailable. Check host approval or reconnect." : "Testing connection…"}</p>
      </div>
      <button className="wb-button" disabled={busy} onClick={() => remove()}><Unplug size={15}/>Disconnect</button>
    </div>
    {!!assigned.length && <div className="border-t border-[var(--line)] p-5 sm:px-6 space-y-3">
      <h3 className="wb-kicker">Agent access</h3>
      {assigned.map(a => {
        const permission = grants.find(g => g.agent_id === a.id)!;
        return <div key={a.id} className="flex flex-wrap items-center gap-3">
          <span className="rounded-lg p-2 bg-[var(--canvas)]"><Bot size={18}/></span>
          <div className="flex-1 min-w-32"><Link className="wb-link" href={`/agents/${a.id}`}>{a.name}</Link>
            <p className="wb-muted text-xs leading-5">{a.has_tools || data.testing || !inventory ? "Paused · " : ""}
              {permission.actions.includes("notes_read") ? "Search & read" : "Titles only"} · {permission.resources.length} selected</p>
            <p className="wb-muted text-xs">{schedule(a)}</p>
          </div>
          <button className="wb-button" disabled={!inventory || busy} onClick={() => setAgentId(a.id)}>Edit</button>
          <button className="wb-icon text-xs" disabled={busy} onClick={() => remove(a)}>Revoke</button>
        </div>;
      })}
    </div>}
    {inventory && <div className="space-y-4 p-5 sm:p-6 border-t border-[var(--line)]">
      <h3 className="font-semibold text-base">{grant ? "Edit access" : "Share selected notes"}</h3>
      <label className="block font-medium">Agent
        <select className="wb-input mt-2 font-normal" value={agentId} onChange={e => setAgentId(e.target.value)}>
          <option value="">Choose an agent</option>
          {data.agents.map(a => {
            const elsewhere = data.grants.some(g => g.agent_id === a.id && g.connection_id !== item.id);
            return <option key={a.id} value={a.id} disabled={elsewhere}>{a.name}{elsewhere ? " · Uses another connection" : a.has_tools ? " · Tools enabled" : ""}</option>;
          })}
        </select>
      </label>
      {agent?.has_tools ? <p className="wb-muted">Turn off other tools in <Link className="wb-link" href={`/agents/${agent.id}?tab=tools`}>{agent.name}</Link> before sharing notes.</p>
        : !agent ? <p className="wb-muted text-xs">Use an agent with no other tools enabled. <Link className="wb-link" href="/agents/new">Create agent</Link></p>
        : <p className="wb-muted text-xs">{schedule(agent)} · Changes apply to manual and scheduled runs.</p>}
      <Permissions key={agentId} item={item} grant={grant} agent={agent} inventory={inventory}
        limit={limit} reload={reload} disabled={busy || data.testing || !!agent?.has_tools}/>
    </div>}
  </section>;
}

function Permissions({ item, inventory, grant, agent, limit, reload, disabled }: Omit<Props, "data"> & {
  inventory: Inventory; grant?: Grant; agent?: Agent; disabled: boolean;
}) {
  const { toast } = useToast();
  const [selected, setSelected] = useState(grant?.resources ?? []);
  const [read, setRead] = useState(grant?.actions.includes("notes_read") ?? false);
  const [query, setQuery] = useState("");
  const [saving, setSaving] = useState(false);
  const visible = inventory.notes.filter(n => n.title.toLowerCase().includes(query.trim().toLowerCase()));
  const valid = selected.filter(key => inventory.notes.some(n => n.id === key));

  async function save() {
    if (!agent || !valid.length) return;
    setSaving(true);
    try {
      await connections.save(item.id, agent.id, valid, read);
      toast.success(`Access saved for ${agent.name}`);
      reload();
    } catch {
      toast.error("Could not save. Check UTF-8 files, agent tools and local mode, then refresh.");
      setSaving(false);
    }
  }

  return <>
    <div className="flex gap-2 justify-between items-center">
      <h4 className="font-medium">Notes</h4>
      <span className="wb-muted text-xs">{valid.length} of {limit} selected</span>
    </div>
    <div className="border border-[var(--line)] rounded-xl overflow-hidden">
      <label className="flex items-center gap-2 px-3 wb-muted bg-[var(--canvas)]">
        <Search size={16}/><input type="search" className="min-w-0 flex-1 py-3" placeholder="Filter by file name"
          aria-label="Filter by file name" value={query} onChange={e => setQuery(e.target.value)}/>
      </label>
      <div className="max-h-56 overflow-auto">
        {!visible.length && <p className="wb-muted p-4">{query ? "No matching notes." : "Add a UTF-8 .md or .txt file to the folder and refresh."}</p>}
        {visible.map(note => {
          const checked = selected.includes(note.id);
          return <label key={note.id} className="flex cursor-pointer gap-3 p-3 items-center border-t border-[var(--line)] has-checked:bg-[var(--tint)]">
            <input type="checkbox" className="size-4 shrink-0 accent-teal-700" checked={checked}
              disabled={!agent || (!checked && valid.length >= limit)}
              onChange={() => setSelected(checked ? selected.filter(key => key !== note.id) : [...selected, note.id])}/>
            <FileText size={15} className="wb-muted shrink-0"/>{note.title}
          </label>;
        })}
      </div>
    </div>
    {inventory.limited && <p className="wb-muted">Some files were skipped. Try a smaller folder with notes up to 128 KiB each.</p>}
    {valid.length !== selected.length && <p role="alert">Some saved notes are missing. Saving will remove them.</p>}
    <fieldset className="flex flex-wrap gap-x-6 gap-y-2">
      <legend className="mb-2 font-medium">Permission</legend>
      {[false, true].map(mode => <label key={String(mode)} className="flex gap-2 items-center">
        <input className="accent-teal-700" name="permission" type="radio" checked={read === mode} onChange={() => setRead(mode)}/>
        {mode ? "Search and read text" : "Search titles only"}
      </label>)}
    </fieldset>
    <div className="flex flex-wrap gap-4 items-center justify-between pt-2">
      <p className="wb-muted text-xs leading-5 max-w-sm">Access follows each file path, including future edits. Saved answers may contain note text.</p>
      <button className="wb-button wb-primary" onClick={save} disabled={saving || disabled || !agent || !valid.length}>
        <Check size={16}/>{saving ? "Saving…" : "Save access"}
      </button>
    </div>
  </>;
}
