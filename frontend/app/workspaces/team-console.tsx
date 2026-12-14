"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft, Bot, History, RefreshCw, Users } from "lucide-react";
import { teams, problem, type EventPage, type Team, type TeamRef } from "@/lib/api/teams";
import { formatDateTime } from "@/lib/utils/date";
import { People } from "./people";
import { Agents } from "./shared-agents";

const tabs = [
  { name: "Shared agents", icon: Bot },
  { name: "People", icon: Users },
  { name: "Activity", icon: History },
];

function HistoryPanel({ team }: { team: Team }) {
  const [rows, setRows] = useState<EventPage>();
  const [cursor, setCursor] = useState<number>();
  const [error, setError] = useState("");
  useEffect(() => {
    const request = new AbortController();
    teams.activity(team.id, request.signal, cursor).then(data => {
      if (!request.signal.aborted) setRows(previous => ({
        items: [...(previous?.items ?? []), ...data.items], next: data.next,
      }));
    }).catch(err => { if (!request.signal.aborted) setError(problem(err)); });
    return () => request.abort();
  }, [team.id, cursor]);
  return <section className="wb-panel p-5">
    <h2 className="font-semibold text-lg">Team activity</h2>
    <p className="wb-muted mt-1 mb-4">Membership changes, agent permissions and runs. Prompts and responses stay out of this log.</p>
    {error && <p role="alert">{error}</p>}
    {!rows && !error && <p role="status">Loading history…</p>}
    {rows?.items.map(row => <article key={row.id} className="border-t border-[var(--line)] py-3 flex flex-wrap gap-2 justify-between">
      <div className="space-y-1"><h3 className="font-semibold">{row.action}</h3>
        <p>{row.target}{row.revision && ` · v${row.revision}`}
          {row.member_id && ` · ${team.members.find(m => m.user_id === row.member_id)?.name ?? row.member_id}`}</p>
        <p className="wb-muted text-xs">By {row.actor} · {row.actor_id.slice(0,8)} · Record {row.target_id.slice(0,8)}</p>
      </div>
      <time className="wb-muted text-xs">{formatDateTime(row.created_at)}</time>
    </article>)}
    {rows?.next && <button className="wb-button" disabled={cursor === rows.next} onClick={() => setCursor(rows.next!)}>Older activity</button>}
  </section>;
}

export function TeamConsole({ id }: { id: string }) {
  const router = useRouter();
  const [tab, setTab] = useState("Shared agents");
  const [view, setView] = useState<{ team: Team; list: TeamRef[] }>();
  const [error, setError] = useState("");
  const [version, setVersion] = useState(0);
  const refresh = () => setVersion(value => value + 1);

  useEffect(() => {
    const request = new AbortController();
    Promise.all([teams.get(id, request.signal), teams.list(request.signal)]).then(([team, list]) => {
      if (request.signal.aborted) return;
      setView({ team, list });
      setError("");
    }).catch(err => {
      if (request.signal.aborted) return;
      setView(undefined);
      setError(problem(err));
    });
    return () => request.abort();
  }, [id, version]);

  useEffect(() => {
    const reload = () => { if (!document.hidden) refresh(); };
    document.addEventListener("visibilitychange", reload);
    return () => document.removeEventListener("visibilitychange", reload);
  }, []);

  const team = view?.team;
  const manager = team?.role === "owner" || team?.role === "admin";
  const current = !manager && tab === "Activity" ? "Shared agents" : tab;
  return <div className="text-sm space-y-5 max-w-5xl mx-auto wrap-anywhere">
    <div className="flex justify-between gap-3 flex-wrap items-center">
      <Link href="/workspaces" className="wb-link inline-flex items-center gap-2"><ArrowLeft size={16}/>All workspaces</Link>
      <div className="flex gap-2 min-w-0 items-center">
        {view && <select aria-label="Switch workspace" value={id} className="wb-input max-w-64" onChange={e =>
          router.push(e.target.value ? `/workspaces/${e.target.value}` : "/agents")}>
          <option value="">Personal workspace</option>
          {view.list.filter(row => row.role !== "pending").map(row =>
            <option key={row.id} value={row.id}>{row.name} · {row.id.slice(0,8)}</option>)}
        </select>}
        <button onClick={refresh} className="wb-icon" aria-label="Refresh team"><RefreshCw size={16}/></button>
      </div>
    </div>
    {error && <p role="alert" className="wb-panel p-5">{error}</p>}
    {!view && !error && <p role="status">Loading team…</p>}
    {team && <>
      <div className="space-y-2">
        <p className="wb-kicker">Team workspace · {team.role}</p>
        <h1 className="wb-title">{team.name}</h1>
        <p className="wb-muted">Only shared agents appear here. Your files, connections and personal runs stay private.</p>
      </div>
      <div className="flex flex-wrap gap-2 border-b border-[var(--line)] pb-3">
        {tabs.map(({ name, icon: Icon }) => (manager || name !== "Activity") &&
          <button className={`wb-button ${current === name ? "wb-primary" : ""}`} key={name}
            onClick={() => setTab(name)} aria-pressed={current === name}><Icon size={16}/>{name}</button>)}
      </div>
      {current === "People" ? <People key={team.role} team={team} refresh={refresh}/> :
        current === "Activity" ? <HistoryPanel team={team} key={version}/> : <Agents key={team.role} team={team} refresh={refresh}/>}
    </>}
  </div>;
}
