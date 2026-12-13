import { useEffect, useState } from "react";
import { Check } from "lucide-react";
import { useToast } from "@/context/toast-context";
import type { Catalog, Grant } from "@/lib/api/connections";
import { gmail, type Label, type ThreadPage } from "@/lib/api/gmail";
import { accountError } from "@/lib/api/account";
import { schedule } from "./agent-access";

type Agent = Catalog["agents"][number];

export function GmailPermissions({ agent, id, labels, grant, reload }: {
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
