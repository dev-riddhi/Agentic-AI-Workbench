"use client";

import Link from "next/link";
import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { Activity, RefreshCw } from "lucide-react";
import { RunHistory } from "@/components/run-history";
import { useRuntime } from "@/context/runtime-context";
import { parseUTCDate } from "@/lib/utils/date";

function History() {
  const params = useSearchParams();
  const outcome = params.get("review") === "1" ? "review" : "all";
  return <RunHistory key={outcome} initialOutcome={outcome}/>;
}

export default function RunsPage() {
  const { status, failed, checked, refresh } = useRuntime();
  const runtime = status?.agent_runtime;
  return <div className="space-y-6 text-sm">
    <div><h1 className="wb-title">Runs</h1>
      <p className="wb-muted mt-1">Monitor active agents and inspect saved results, sources and files.</p></div>
    <section className="wb-panel p-5 space-y-3" aria-label="Live activity">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <h2 className="flex items-center gap-2 font-semibold text-base"><Activity className="text-[var(--accent)]" size={18}/>Live activity</h2>
        <button type="button" className="wb-icon" aria-label="Refresh live activity" onClick={refresh}><RefreshCw size={16}/></button>
      </div>
      <p role="status">{failed ? "Live activity unavailable." : !runtime ? "Checking runtime…" :
        `${runtime.active_agents_count} active · Shared limit ${runtime.capacity} · Scheduler ${!runtime.running ? "paused" : runtime.scheduler_alive ? "online" : "unavailable"}`}</p>
      {runtime?.active_agents.map(agent => <Link key={agent.id} className="block wb-link break-words"
        href={`/agents/${agent.agent_id}`}>{agent.agent_name} · Last heartbeat {parseUTCDate(agent.last_heartbeat).toLocaleString()}</Link>)}
      <p className="wb-muted text-xs">Updates every 15 seconds while visible.{checked && ` Last successful check at ${checked.toLocaleTimeString()}.`}</p>
    </section>
    <Suspense fallback={<p role="status">Loading history…</p>}><History/></Suspense>
  </div>;
}
