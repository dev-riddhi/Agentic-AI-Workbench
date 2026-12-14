"use client";

import Link from "next/link";
import { useState } from "react";
import { ChevronRight, Clock3, RefreshCw, Wrench } from "lucide-react";
import { RunStatus } from "@/components/run-status";
import { usePage } from "@/components/paged-list";
import type { Run } from "@/lib/api/dashboard";

interface HistoryPage {
  total: number;
  completed: number;
  average_seconds: number | null;
  items: (Run & { tool_calls_count: number })[];
}

export function RunHistory({ agentId, initialOutcome = "all" }: { agentId?: string; initialOutcome?: string }) {
  const [search, setSearch] = useState("");
  const [outcome, setOutcome] = useState(initialOutcome);
  const [days, setDays] = useState("0");
  const filter: Record<string, string> = agentId ? { agent_id: agentId, outcome, days } : { search, outcome, days };
  const { data, pending, pager, retry } = usePage<HistoryPage>("/agents/history", filter);
  return <section aria-label="Run history" className="wb-panel text-sm">
    <div className="p-4 sm:p-5 space-y-4">
      <div className="flex flex-wrap justify-between items-center gap-2">
        <h2 className="text-base font-semibold">Run history</h2>
        <button type="button" className="wb-button" onClick={retry}><RefreshCw size={15}/>Refresh history</button>
      </div>
      <div className="flex flex-wrap gap-2">
        {!agentId && <input type="search" aria-label="Filter by agent name" placeholder="Search by agent name"
          maxLength={100} className="wb-input min-w-0 flex-[2_1_14rem]" value={search} onChange={e => setSearch(e.target.value)}/>}
        <select className="wb-input min-w-0 flex-[1_1_11rem]" aria-label="Run outcome" value={outcome} onChange={e => setOutcome(e.target.value)}>
          <option value="all">All outcomes</option><option value="issues">All issues</option>
          <option value="review">Awaiting review</option><option value="completed">Completed</option>
          <option value="failed">Failed</option><option value="interrupted">Interrupted</option>
          <option value="timed_out">Timed out</option><option value="cancelled">Cancelled</option>
          <option value="tool_limit">Tool limit</option><option value="output_failed">Output save failed</option>
        </select>
        <select className="wb-input min-w-0 flex-[1_1_9rem]" aria-label="Run period" value={days} onChange={e => setDays(e.target.value)}>
          <option value="0">All time</option><option value="1">Last 24 hours</option>
          <option value="7">Last 7 days</option><option value="30">Last 30 days</option>
        </select>
      </div>
      {data && <p className="wb-muted text-xs">{data.total} runs · {data.completed} completed
        {data.average_seconds != null && ` · ${data.average_seconds.toFixed(1)}s average duration`}</p>}
    </div>
    <ol aria-busy={pending}>
      {data?.items.map(run => <li key={run.id} className="border-t border-[var(--line)]">
        <Link className="group flex flex-wrap items-center gap-3 p-4 sm:px-5 hover:bg-[var(--tint)] focus-visible:outline-offset-[-3px]"
          href={`/agents/${run.agent_id}/runs/${run.id}`}>
          <div className="flex-[1_1_13rem] min-w-0">
            <div className="font-semibold truncate group-hover:underline">{run.name}</div>
            <time className="wb-muted text-xs" dateTime={run.created_at}>{new Date(run.created_at).toLocaleString()}</time>
          </div>
          <div className="flex gap-3 wb-muted text-xs items-center tabular-nums">
            {run.execution_time_seconds != null && <span className="flex items-center gap-1"><Clock3 size={13}/>{run.execution_time_seconds.toFixed(1)}s</span>}
            {run.status !== "interrupted" && <span className="flex items-center gap-1"><Wrench size={13}/>{run.tool_calls_count} {run.tool_calls_count === 1 ? "call" : "calls"}</span>}
          </div>
          <div className="flex items-center gap-1 justify-end sm:min-w-40"><RunStatus status={run.status}/><ChevronRight size={15}/></div>
        </Link>
      </li>)}
    </ol>
    {data?.total === 0 && <p className="text-center p-6">No saved runs match these filters.</p>}
    {pager}
  </section>;
}
