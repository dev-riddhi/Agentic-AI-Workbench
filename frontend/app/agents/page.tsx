"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Activity, ArrowRight, Bot, CalendarClock, ChevronLeft, ChevronRight, CircleAlert, Clock3, Ellipsis, Plus, RefreshCw, Search, Trash2 } from "lucide-react";
import { agentsApi } from "@/lib/api/agents";
import { getDashboard, pageSize, type Dashboard, type Run } from "@/lib/api/dashboard";
import { useToast } from "@/context/toast-context";
import { useAuth } from "@/context/auth-context";
import { useRuntime } from "@/context/runtime-context";
import { RunStatus } from "@/components/run-status";

function shortTime(value: string) {
  return new Date(value).toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

function runPath(run: Run) {
  return `/agents/${run.agent_id}/runs/${run.id}`;
}

function Summary({ data }: { data: Dashboard }) {
  const peak = Math.max(1, ...data.days.map(d => d.runs));
  const count = data.days.reduce((total, d) => total + d.runs, 0);
  const completed = data.days.reduce((total, d) => total + d.completed, 0);
  const metrics = [
    { label: "Total agents", value: data.total, icon: Bot, color: "bg-teal-50 text-teal-700 dark:bg-teal-400/10 dark:text-teal-300" },
    { label: "Running", value: data.running, icon: Activity, color: "bg-blue-50 text-blue-700 dark:bg-blue-400/10 dark:text-blue-300" },
    { label: "Scheduled", value: data.scheduled, icon: CalendarClock, color: "bg-violet-50 text-violet-700 dark:bg-violet-400/10 dark:text-violet-300" },
  ];
  return <section aria-label="Activity summary" className="wb-panel grid grid-cols-3 xl:grid-cols-[1fr_1fr_1fr_2fr]">
    {metrics.map(({ label, value, icon: Icon, color }, index) => <div key={label}
      className={`p-3 sm:p-5 flex flex-col justify-center gap-2 ${index ? "border-l border-[var(--line)]" : ""}`}>
      <div className="flex flex-wrap items-center gap-2 text-xs sm:text-sm wb-muted font-medium">
        <span className={`grid place-items-center size-8 rounded-lg ${color}`}><Icon size={17}/></span>{label}
      </div>
      <strong className="text-3xl font-semibold tracking-tight tabular-nums">{value}</strong>
    </div>)}
    <div className="col-span-3 xl:col-span-1 border-t xl:border-t-0 xl:border-l border-[var(--line)] flex items-center gap-4 p-4 sm:p-5">
      <div className="min-w-fit">
        <p className="wb-muted text-xs font-medium">Runs · 7 days</p>
        <p className="text-3xl font-semibold tracking-tight">{count}</p>
        <p className="text-xs wb-muted">{completed} completed</p>
      </div>
      <div aria-label="Daily runs in UTC" className="flex flex-1 items-end gap-1.5 h-20">
        {data.days.map(item => <div key={item.day} title={`${item.day} UTC · ${item.runs} runs · ${item.completed} completed`}
          className="flex flex-col justify-end items-center flex-1 h-full gap-1">
          <span className="sr-only">{item.day}, {item.runs} runs</span>
          <div className="rounded-t w-full max-w-7 bg-teal-600 dark:bg-teal-400" style={{ height: item.runs ? `${Math.max(5, 72 * item.runs / peak)}%` : 2, opacity: item.runs ? 1 : .18 }}/>
          <span className="wb-muted text-[11px]">{new Date(item.day).toLocaleDateString("en", { weekday: "narrow", timeZone: "UTC" })}</span>
        </div>)}
      </div>
    </div>
  </section>;
}

function AgentMenu({ remove, disabled }: { remove: () => void; disabled: boolean }) {
  const node = useRef<HTMLDetailsElement>(null);
  return <details ref={node} className="relative" onKeyDown={event => {
    if (event.key === "Escape" && node.current) {
      node.current.open = false;
      node.current.querySelector("summary")?.focus();
    }
  }} onBlur={event => { if (!event.currentTarget.contains(event.relatedTarget)) event.currentTarget.open = false; }}>
    <summary className="wb-icon list-none" aria-label="Agent options"><Ellipsis size={17}/></summary>
    <div className="wb-panel absolute right-0 z-10 p-1 shadow-lg!">
      <button className="wb-icon whitespace-nowrap text-rose-600! dark:text-rose-300!" disabled={disabled}
        onClick={() => { if (node.current) node.current.open = false; remove(); }}>
        <Trash2 size={15}/>Delete agent
      </button>
    </div>
  </details>;
}

export default function AgentListPage() {
  const { user } = useAuth();
  const { status, failed, refresh } = useRuntime();
  const { toast, confirm } = useToast();
  const [search, setSearch] = useState("");
  const [group, setGroup] = useState("all");
  const [page, setPage] = useState(0);
  const [version, setVersion] = useState(0);
  const key = JSON.stringify([search, group, page, version]);
  const [result, setResult] = useState<{ key: string; data?: Dashboard; error?: boolean }>();
  const data = result?.data;
  const pending = result?.key !== key;
  const error = !pending && result?.error;

  useEffect(() => {
    const request = new AbortController();
    let next: ReturnType<typeof setTimeout>;
    async function load() {
      try {
        const data = await getDashboard(search, group, page, request.signal);
        if (request.signal.aborted) return;
        if (page && page * pageSize >= data.matched) setPage(Math.max(0, Math.ceil(data.matched / pageSize) - 1));
        else setResult({ key, data });
      } catch {
        if (!request.signal.aborted) setResult({ key, error: true });
      } finally {
        if (!request.signal.aborted) next = setTimeout(load, 20000);
      }
    }
    next = setTimeout(load, search ? 250 : 0);
    return () => { request.abort(); clearTimeout(next); };
  }, [key, search, group, page]);

  function reload() {
    refresh();
    setVersion(v => v + 1);
  }

  async function remove(agent: Dashboard["agents"][number]) {
    if (!await confirm({
      title: "Delete agent?",
      message: `Deleting “${agent.name}” also removes its schedule, saved runs and output records. This cannot be undone.`,
      danger: true, confirmText: "Delete agent",
    })) return;
    try {
      await agentsApi.deleteAgent(agent.id);
      toast.success("Agent deleted");
      reload();
    } catch {
      toast.error("Could not delete this agent. Check for a running task and try again.");
    }
  }

  return <div className="space-y-6 text-sm">
    <div className="flex flex-wrap gap-3 items-center justify-between">
      <div><h1 className="wb-title">Agents</h1><p className="wb-muted mt-1">Manage your agents and review recent runs.{status?.agent_runtime.capacity && ` Shared limit · ${status.agent_runtime.capacity} concurrent runs.`}</p></div>
      <div className="flex gap-2">
        <button className="wb-button px-3!" aria-label="Refresh agents" onClick={reload} disabled={pending}><RefreshCw size={16}/></button>
        <Link href="/agents/new" className="wb-button wb-primary"><Plus size={17}/>New agent</Link>
      </div>
    </div>
    {(failed || error || status?.provider === "gemini" || (status && !status.agent_runtime.running)) &&
      <div role="status" className="flex gap-2 items-center rounded-xl bg-amber-50 text-amber-900 dark:bg-amber-400/10 dark:text-amber-200 p-4">
        <CircleAlert className="shrink-0" size={17}/>
        <div>{error && <p>Could not load your agents. Check the API connection and refresh.</p>}
          {failed && <p>Runtime status is unavailable. Check the API connection.</p>}
          {status?.provider === "gemini" && <p>Testing mode is on. Inference requests go to Google Gemini.</p>}
          {status && !status.agent_runtime.running && <p>The scheduler is paused. Scheduled runs will wait until it resumes.</p>}</div>
      </div>}
    {data && <Summary data={data}/>}
    {data && data.review_count > 0 && <section aria-label="Interrupted runs" className="wb-panel p-5 space-y-2">
      <h2 className="font-semibold flex gap-2 items-center"><CircleAlert size={18} className="text-amber-600"/>
        Interrupted runs · {data.review_count} awaiting review
      </h2>
      <p className="wb-muted">Manual and scheduled runs are on hold for each affected agent until all its interruptions are reviewed.
        {data.review_count > data.review.length && <> Showing the five oldest first. <Link className="wb-link" href="/runs?review=1">View all pending runs</Link></>}</p>
      {data.review.map(run => <Link key={run.id} href={runPath(run)}
        className="flex flex-wrap items-center gap-3 pt-3 border-t border-[var(--line)] hover:underline">
        <strong className="wrap-anywhere">{run.name}</strong>
        <span className="wb-muted text-xs">{shortTime(run.created_at)}</span>
        <span className="wb-link flex items-center gap-2 ml-auto">Review run <ArrowRight size={15}/></span>
      </Link>)}
    </section>}
    <section aria-label="Your agents" className="wb-panel" aria-busy={pending}>
      <div className="flex flex-wrap items-center justify-between gap-3 p-4">
        <div className="flex flex-wrap gap-1">
          {["all", "running", "scheduled", "manual"].map(value => <button key={value} aria-pressed={group === value}
            className="px-1.5 sm:px-3 h-9 rounded-lg text-xs sm:text-sm font-medium capitalize wb-muted aria-pressed:bg-[var(--tint)] aria-pressed:text-[var(--accent)]! hover:underline"
            onClick={() => { setGroup(value); setPage(0); }}>{value === "all" ? <>All<span className="hidden sm:inline"> agents</span></> : value}</button>)}
        </div>
        <label className="relative w-full md:w-64"><Search size={16} className="absolute left-3 top-3 wb-muted"/>
          <input type="search" aria-label="Search agents and models" className="wb-input pl-9!" placeholder="Search agents or models" maxLength={100}
            value={search} onChange={event => { setSearch(event.target.value); setPage(0); }}/>
        </label>
      </div>
      {pending ? <p role="status" className="p-8 text-center wb-muted">Loading agents…</p>
      : !data ? <div className="text-center p-8"><button className="wb-button" onClick={reload}>Try again</button></div>
      : !data.agents.length ? <div className="py-12 px-5 text-center border-t border-[var(--line)]">
        <Bot className="mx-auto mb-4 text-[var(--accent)]" size={38}/>
        <h2 className="font-semibold text-lg">{data.total ? "No matching agents" : "Create your first agent"}</h2>
        <p className="mx-auto mt-1 mb-5 max-w-md wb-muted">{data.total ? "Try a different name or filter." : "Choose a model, add instructions and run a task. Your results will appear here."}</p>
        {data.total ? <button className="wb-button" onClick={() => { setSearch(""); setGroup("all"); setPage(0); }}>Clear filters</button>
          : <div className="flex flex-wrap justify-center gap-3">{user?.is_admin && <Link className="wb-button" href="/models">Set up a model</Link>}
            <Link href="/agents/new" className="wb-button wb-primary">Create agent <ArrowRight size={16}/></Link></div>}
      </div> : <>
        <div className="hidden md:grid grid-cols-[minmax(0,1.6fr)_1fr_1fr_6.5rem] bg-[var(--canvas)] border-t border-[var(--line)] px-5 py-3 wb-kicker">
          <span>Agent / model</span><span>Last run</span><span>Next run · local time</span><span/>
        </div>
        {data.agents.map(agent => <div key={agent.id} className="grid grid-cols-2 md:grid-cols-[minmax(0,1.6fr)_1fr_1fr_6.5rem] gap-y-3 items-center px-4 md:px-5 py-4 border-t border-[var(--line)]">
          <Link className="flex min-w-0 items-center gap-3 pr-3 col-span-2 md:col-span-1 group" href={`/agents/${agent.id}`}>
            <span className="grid shrink-0 place-items-center size-10 rounded-xl bg-[var(--tint)] text-[var(--accent)]"><Bot size={21}/></span>
            <span className="min-w-0"><strong className="block truncate font-semibold group-hover:underline" title={agent.name}>{agent.name}</strong>
              <span className="block truncate text-xs wb-muted mt-1">{agent.model || "Model unavailable"}</span></span>
          </Link>
          <div>{agent.running ? <RunStatus status="running"/> : agent.last_run ?
            <Link className="inline-block hover:underline" href={runPath(agent.last_run)}><RunStatus status={agent.last_run.status}/>
              <span className="block text-xs wb-muted mt-1">{shortTime(agent.last_run.created_at)}</span></Link> : <RunStatus/>}</div>
          <div className="text-xs wb-muted"><span className="md:hidden block font-medium mb-1">Next run</span>
            {agent.next_run_at ? <time title={agent.next_run_at}>{shortTime(agent.next_run_at)}</time> : agent.trigger === "manual" ? "Manual" : "No upcoming run"}</div>
          <div className="flex items-center justify-end gap-1 col-span-2 md:col-span-1">
            <Link href={`/agents/${agent.id}`} className="wb-button min-h-8! py-1! text-xs!">Open</Link>
            <AgentMenu disabled={agent.running} remove={() => remove(agent)}/>
          </div>
        </div>)}
        {data.matched > pageSize && <div className="flex items-center justify-end gap-3 p-3 border-t border-[var(--line)]">
          <span>Page {page + 1} of {Math.ceil(data.matched / pageSize)}</span>
          <button className="wb-icon" aria-label="Previous page" disabled={!page} onClick={() => setPage(page - 1)}><ChevronLeft size={18}/></button>
          <button className="wb-icon" aria-label="Next page" disabled={(page + 1) * pageSize >= data.matched} onClick={() => setPage(page + 1)}><ChevronRight size={18}/></button>
        </div>}
      </>}
    </section>
    {data && data.recent.length > 0 && <section className="wb-panel">
      <h2 className="flex items-center gap-2 text-base font-semibold p-5"><Clock3 size={17} className="wb-muted"/>Recent runs<Link href="/runs" className="ml-auto text-sm wb-link">View all runs</Link></h2>
      {data.recent.map(run => <Link key={run.id} href={runPath(run)} className="flex items-center gap-3 border-t border-[var(--line)] py-3 px-4 md:px-5 hover:bg-[var(--canvas)]">
        <span className="flex-1 min-w-0 font-medium truncate">{run.name}<span className="block sm:inline sm:ml-4 text-xs wb-muted font-normal">{shortTime(run.created_at)}</span></span>
        <span className="wb-muted hidden sm:block">{run.execution_time_seconds?.toFixed(1)}{run.execution_time_seconds !== null && "s"}</span>
        <RunStatus status={run.status}/><ChevronRight className="wb-muted" size={16}/>
      </Link>)}
    </section>}
  </div>;
}
