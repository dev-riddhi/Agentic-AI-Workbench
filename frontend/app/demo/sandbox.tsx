import { useState } from "react";
import { Check, History, Plus, X } from "lucide-react";
import { collect, sources, type SourceId } from "./sample";

export type DemoAgent = { name: string; format: "brief" | "checklist"; selected: SourceId[] };
export type DemoRun = DemoAgent & {
  number: number;
  outage: boolean;
  status: "Ready" | "No results" | "Approved" | "Rejected";
};

export function Builder({ onCreate }: { onCreate: (agent: DemoAgent) => void }) {
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [selected, setSelected] = useState<SourceId[]>([]);
  const [format, setFormat] = useState<DemoAgent["format"]>("brief");
  function close() {
    setOpen(false);
    setName("");
    setSelected([]);
    setFormat("brief");
  }

  if (!open) return <button className="wb-button min-h-11" onClick={() => setOpen(true)}>
    <Plus size={16}/>New sample agent
  </button>;

  return <div role="group" aria-label="New sample agent" className="w-full space-y-4">
    <div className="flex justify-between items-center gap-4">
      <h2 className="font-semibold text-lg">Create a sample agent</h2>
      <button className="wb-button" onClick={close}><X size={16}/>Cancel</button>
    </div>
    <p className="wb-muted">Use a fictional name. This exercise uses fixed sample answers and runs in this tab only.</p>
    <div className="grid gap-4 sm:grid-cols-2">
      <label className="font-medium">Sample agent name
        <input className="wb-input block mt-2 min-h-11" autoComplete="off" maxLength={48}
          placeholder="Launch coordinator" value={name} onChange={event => setName(event.target.value)}/>
      </label>
      <label className="font-medium">Report format
        <select className="wb-input block mt-2 min-h-11" value={format}
          onChange={event => setFormat(event.target.value === "brief" ? "brief" : "checklist")}>
          <option value="brief">Briefing</option><option value="checklist">Action checklist</option>
        </select>
      </label>
    </div>
    <fieldset>
      <legend className="font-medium">Allow read access to sample sources</legend>
      <div className="flex gap-3 flex-wrap mt-2">
        {sources.map(source => <label key={source.id} className="flex items-center gap-2 min-h-11 cursor-pointer">
          <input className="size-4 accent-[#00746e]" type="checkbox" checked={selected.includes(source.id)}
            onChange={event => setSelected(event.target.checked ? [...selected, source.id] : selected.filter(id => id !== source.id))}/>
          {source.provider}
        </label>)}
      </div>
    </fieldset>
    <button className="wb-button wb-primary min-h-11" disabled={!name.trim() || !selected.length} onClick={() => {
      onCreate({ name: name.trim(), selected, format });
      close();
    }}><Check size={17}/>Create sample agent</button>
  </div>;
}

export function RunLog({ runs }: { runs: DemoRun[] }) {
  return <section aria-label="Sample run history" className="wb-panel p-5 sm:p-6 space-y-3">
    <h2 className="flex gap-2 items-center font-semibold text-lg"><History size={18}/>Sample run history</h2>
    <p className="wb-muted">The last ten runs stay in this tab until you reset or leave the demo.</p>
    {!runs.length && <p>No runs yet. Choose sources and run the demo agent above.</p>}
    {runs.map(run => {
      const { records, missing } = collect(run.selected, run.outage);
      return <details key={run.number} className="border-t border-[var(--line)] pt-3 wrap-anywhere">
        <summary className="cursor-pointer font-medium py-2">
          Run {run.number} · {run.name} · {run.status}
        </summary>
        <p className="wb-muted my-2">{run.format === "brief" ? "Briefing" : "Action checklist"} · {records.length} of {run.selected.length} sources read</p>
        {missing && <p>GitHub was unavailable.</p>}
        <ul className="space-y-2">{records.map(source =>
          <li key={source.id}><strong>{source.provider}</strong> · {source.finding}</li>)}</ul>
      </details>;
    })}
  </section>;
}
