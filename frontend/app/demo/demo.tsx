"use client";

import { useRef, useState } from "react";
import {
  ArrowLeft, ArrowRight, CalendarDays, Check, ChevronDown, CircleCheck, CircleX,
  CloudOff, FileText, GitPullRequest, Mail, Play, X,
} from "lucide-react";
import { Builder, RunLog, type DemoAgent, type DemoRun } from "./sandbox";
import { collect, sources, type Source, type SourceId } from "./sample";

const titles = {
  setup: "Source preview", report: "Your briefing", draft: "Review draft",
  approved: "Draft approved", rejected: "Draft rejected",
};
const icons = { calendar: CalendarDays, github: GitPullRequest, notes: FileText };
const colors = {
  calendar: "bg-blue-100 text-blue-800",
  github: "bg-violet-100 text-violet-800",
  notes: "bg-amber-100 text-amber-900",
};
type Stage = "setup" | "report" | "draft" | "approved" | "rejected";

function SourceIcon({ source }: { source: Source }) {
  const Icon = icons[source.id];
  return <span className={`grid place-items-center rounded-xl size-10 shrink-0 ${colors[source.id]}`}><Icon size={20}/></span>;
}

function Evidence({ item }: { item: Source }) {
  return <div className="space-y-2">
    <p className="font-medium leading-relaxed">{item.finding}</p>
    <details className="group">
      <summary className="wb-link flex w-fit cursor-pointer items-center gap-2 text-xs py-1">
        {item.provider} · {item.title}<ChevronDown size={15} className="shrink-0 group-open:rotate-180"/>
      </summary>
      <blockquote className="wb-muted border-l-2 border-[var(--accent)] mt-2 pl-3 leading-relaxed">{item.excerpt}</blockquote>
    </details>
  </div>;
}

export function Demo() {
  const [agent, setAgent] = useState<Pick<DemoAgent, "name" | "format">>({ name: "Morning briefing", format: "brief" });
  const [runs, setRuns] = useState<DemoRun[]>([]);
  const [done, setDone] = useState<SourceId[]>([]);
  const [selected, setSelected] = useState<SourceId[]>(() => sources.map(s => s.id));
  const [outage, setOutage] = useState(false);
  const [stage, setStage] = useState<Stage>("setup");
  const heading = useRef<HTMLHeadingElement>(null);
  const inputHeading = useRef<HTMLHeadingElement>(null);
  const { records, missing } = collect(selected, outage);
  const setup = stage === "setup";
  const report = stage === "report";
  const decided = stage === "approved" || stage === "rejected";
  const approved = stage === "approved";
  const step = setup ? 0 : report ? 1 : 2;

  function go(next: Stage) {
    if (setup && next === "report") {
      setDone([]);
      setRuns(previous => [{
        ...agent, selected, outage, number: (previous[0]?.number ?? 0) + 1,
        status: records.length ? "Ready" as const : "No results" as const,
      }, ...previous.slice(0, 9)]);
    }
    if (next === "approved" || next === "rejected") {
      setRuns(previous => previous.map((run, i) => i ? run : {
        ...run, status: next === "approved" ? "Approved" : "Rejected",
      }));
    }
    setStage(next);
    // Focus the new content even when the two columns stack on a phone.
    requestAnimationFrame(() => {
      const target = next === "setup" ? inputHeading.current : heading.current;
      target?.focus({ preventScroll: true });
      target?.scrollIntoView({ block: window.matchMedia("(min-width: 48rem)").matches ? "nearest" : "start" });
    });
  }

  function toggle(id: SourceId) {
    if (id === "github") setOutage(false);
    setSelected(previous => previous.includes(id) ? previous.filter(key => key !== id) : [...previous, id]);
  }

  return <>
    <section aria-label="Active sample agent" className="wb-panel p-4 flex flex-wrap justify-between items-center gap-3">
      <div className="min-w-0 wrap-anywhere">
        <span className="wb-muted text-xs">Active sample agent · {agent.format === "brief" ? "Briefing" : "Action checklist"}</span>
        <p className="font-semibold text-base">{agent.name}</p>
      </div>
      {setup && <Builder onCreate={({ name, format, selected }) => {
        setAgent({ name, format });
        setSelected(selected);
        setOutage(false);
        go("setup");
      }}/>}
    </section>
    <ol aria-label="Demo progress" className="flex items-center px-1 gap-2 sm:gap-5 text-xs sm:text-sm font-medium">
      {["Sources", "Briefing", "Draft"].map((label, index) => (
        <li key={label} aria-current={index === step ? "step" : undefined}
          className={`flex items-center gap-1.5 sm:gap-3 ${index < 2 ? "flex-1" : ""} ${index <= step ? "text-[var(--accent)]" : "wb-muted"}`}>
          <span className={`grid place-items-center size-6 rounded-full text-xs ${index <= step ? "bg-[#00746e] text-white" : "border border-[var(--line)] bg-[var(--surface)]"}`}>
            {index < step || decided ? <Check size={14}/> : index + 1}
          </span>
          {label}
          {index < 2 && <span className="h-px flex-1 bg-[var(--line)]"/>}
        </li>
      ))}
    </ol>
    <div className="grid gap-5 md:grid-cols-[minmax(17rem,0.85fr)_minmax(0,1.45fr)] items-start">
      <section className="wb-panel p-5 sm:p-6 space-y-4" aria-labelledby="sources">
        <h2 tabIndex={-1} ref={inputHeading} id="sources" className="font-semibold text-lg tracking-tight scroll-mt-6">
          {setup ? "Choose sources" : "Run details"}
        </h2>
        {setup ? <>
          <p className="wb-muted">Grant read access for this sample run.</p>
          <div className="space-y-2">
            {sources.map(item => <label key={item.id} className="flex items-center gap-3 p-3 rounded-xl cursor-pointer border border-[var(--line)] has-checked:border-[var(--accent)] has-checked:bg-[color-mix(in_srgb,var(--tint)_45%,transparent)]">
              <SourceIcon source={item}/>
              <span className="grow"><span className="font-semibold block">{item.provider}</span>
                <span className="wb-muted text-xs">{item.scope}</span></span>
              <input type="checkbox" aria-label={item.provider} className="size-4 shrink-0 accent-[#00746e]"
                checked={selected.includes(item.id)} onChange={() => toggle(item.id)}/>
            </label>)}
          </div>
          {selected.includes("github") && <label className="flex items-center gap-2 cursor-pointer">
            <input type="checkbox" checked={outage} onChange={e => setOutage(e.target.checked)} className="size-4 accent-[#00746e]"/>
            Simulate a GitHub outage
          </label>}
          <button className="wb-button wb-primary w-full min-h-11" disabled={!selected.length} onClick={() => go("report")}>
            <Play size={16}/>Run demo agent
          </button>
        </> : <>
          <p className="wb-muted">Read {records.length} of {selected.length} selected sources.</p>
          {sources.filter(item => selected.includes(item.id)).map(item => {
            const failed = missing && item.id === "github";
            return <div className="flex items-center gap-3" key={item.id}>
              <SourceIcon source={item}/>
              <span className="font-medium grow">{item.provider}</span>
              <span className="wb-muted text-xs">{failed ? "Unavailable" : "Read"}</span>
            </div>;
          })}
          <button className="wb-button w-full min-h-11" onClick={() => go("setup")}>
            <ArrowLeft size={16}/>{decided ? "Try another run" : "Change sources"}
          </button>
        </>}
      </section>
      <section className="wb-panel p-5 sm:p-6 space-y-5" aria-labelledby="result">
        <div className="flex justify-between items-center flex-wrap gap-2">
          <h2 tabIndex={-1} id="result" ref={heading} className="font-semibold text-lg tracking-tight scroll-mt-6">
            {titles[stage]}
          </h2>
          <span className="wb-kicker">{setup ? "Sample data" : report ? "Sample output" : "Simulated email"}</span>
        </div>
        {missing && <p className="flex items-start gap-2 rounded-xl bg-amber-100 text-amber-950 p-3">
          <CloudOff className="shrink-0" size={18}/>GitHub is unavailable. Its records are excluded from this run.
        </p>}
        {setup || report ? <>
          {setup && <p className="wb-muted" role="status">{!selected.length ? "Choose at least one source to run the agent." :
            `${records.length} sample ${records.length === 1 ? "record" : "records"} available to the agent.`}</p>}
          {report && !records.length && <p role="status">No sources responded. Change sources or turn off the outage to try again.</p>}
          {records.map(item => <div className="flex items-start gap-4 border-t pt-4 border-[var(--line)]" key={item.id}>
            {report && agent.format === "checklist" ?
              <input type="checkbox" className="mt-1 size-5 shrink-0 accent-[#00746e]"
                aria-label={`Complete ${item.provider} task`} checked={done.includes(item.id)}
                onChange={event => setDone(event.target.checked ? [...done, item.id] : done.filter(key => key !== item.id))}/> :
              <SourceIcon source={item}/>}
            {setup ? <div><h3 className="font-semibold">{item.title}</h3>
              <p className="wb-muted leading-relaxed mt-1">{item.excerpt}</p></div> : <Evidence item={item}/>}
          </div>)}
          {report && records.length > 0 && <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-[var(--line)]">
            <p className="wb-muted text-xs">Expand a citation to check the original.</p>
            <button className="wb-button wb-primary min-h-11" onClick={() => go("draft")}>Review draft<ArrowRight size={16}/></button>
          </div>}
        </> : <>
          {decided && <p role="status" className="flex gap-2 items-center font-medium p-3 bg-[var(--tint)] text-[var(--accent)] rounded-xl">
            {approved ? <CircleCheck size={20}/> : <CircleX size={20}/>}Demo complete. Nothing was sent or saved.
          </p>}
          <article className="rounded-xl border border-[var(--line)] leading-relaxed">
            <h3 className="flex gap-2 items-center font-semibold border-b border-[var(--line)] p-4"><Mail size={16}/>Orbit launch update</h3>
            <div className="space-y-3 p-4">
              <p>Hi team,</p>
              {records.map(item => <p key={item.id}>{item.draft}</p>)}
            </div>
          </article>
          {!decided && <>
            <p className="wb-muted">Practice making a decision. Both choices stay in this tab and send nothing.</p>
            <div className="flex flex-wrap items-center gap-2">
              <button className="wb-link inline-flex items-center gap-2 mr-auto py-2" onClick={() => go("report")}><ArrowLeft size={15}/>Briefing</button>
              <button className="wb-button min-h-11" onClick={() => go("rejected")}><X size={16}/>Reject draft</button>
              <button className="wb-button wb-primary min-h-11" onClick={() => go("approved")}><Check size={16}/>Approve draft</button>
            </div>
          </>}
        </>}
      </section>
    </div>
    <RunLog runs={runs}/>
  </>;
}
