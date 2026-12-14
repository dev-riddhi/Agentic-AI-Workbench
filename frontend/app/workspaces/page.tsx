"use client";

import Link from "next/link";
import { ArrowRight, Building2, Plus, UserRound } from "lucide-react";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { type TeamRef, problem, teams } from "@/lib/api/teams";
import { formatDateTime } from "@/lib/utils/date";
import { useAuth } from "@/context/auth-context";

export default function Workspaces() {
  const router = useRouter();
  const { user } = useAuth();
  const [rows, setRows] = useState<TeamRef[]>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    teams.list(controller.signal).then(data => {
      if (!controller.signal.aborted) setRows(data);
    }).catch(err => { if (!controller.signal.aborted) setError(problem(err)); });
    return () => controller.abort();
  }, []);

  async function perform(operation: () => Promise<void>) {
    setBusy(true);
    setError("");
    try { await operation(); }
    catch (err) { setError(problem(err)); }
    finally { setBusy(false); }
  }

  const pending = rows?.filter(row => row.role === "pending");
  return <div className="mx-auto max-w-4xl space-y-6 text-sm wrap-anywhere">
    <div>
      <h1 className="wb-title">Workspaces</h1>
      <p className="wb-muted mt-2">Keep your own work private or collaborate on a team’s shared agents.</p>
    </div>
    {error && <p role="alert" className="wb-panel p-4">{error} <button className="wb-link" onClick={() => location.reload()}>Refresh</button></p>}
    {!!pending?.length && <section className="space-y-3">
      <h2 className="wb-kicker">Team invitations</h2>
      {pending.map(row => <div key={row.id} className="wb-panel p-5 flex flex-wrap items-center gap-3">
        <div className="flex-1 min-w-40"><h3 className="text-base font-semibold">{row.name}</h3>
          <p className="wb-muted">Invited by {row.invited_by} · Expires {formatDateTime(row.expires_at)}</p>
          <p className="wb-muted text-xs mt-1">Members see your name. Managers can also see your email.</p></div>
        <button className="wb-button" disabled={busy} onClick={() => perform(async () => {
          await teams.reply(row, false);
          setRows(old => old?.filter(r => r.id !== row.id));
        })}>Decline</button>
        <button className="wb-button wb-primary" disabled={busy} onClick={() => perform(async () => {
          await teams.reply(row, true);
          router.push(`/workspaces/${row.id}`);
        })}>Join team</button>
      </div>)}
    </section>}
    <section className="grid sm:grid-cols-2 gap-4" aria-label="Available workspaces">
      <Link className="wb-panel p-5 space-y-3 hover:border-[var(--accent)]" href="/agents">
        <UserRound className="text-[var(--accent)]"/><h2 className="font-semibold text-lg">Personal workspace</h2>
        <p className="wb-muted">{user?.email}</p><span className="wb-link inline-flex gap-2 items-center">My agents <ArrowRight size={16}/></span>
      </Link>
      {rows?.filter(r => r.role !== "pending").map(row => <Link key={row.id}
        href={`/workspaces/${row.id}`} className="wb-panel min-w-0 p-5 space-y-3 hover:border-[var(--accent)]">
        <Building2 className="text-[var(--accent)]"/><h2 className="font-semibold text-lg">{row.name}</h2>
        <p className="wb-muted capitalize">{row.role} · <span className="font-mono text-xs">{row.id.slice(0,8)}</span></p>
        <span className="wb-link inline-flex gap-2 items-center">Open team <ArrowRight size={16}/></span>
      </Link>)}
    </section>
    {!rows && !error && <p role="status">Loading teams…</p>}
    <form className="wb-panel space-y-4 p-5" onSubmit={e => {
      e.preventDefault();
      const name = String(new FormData(e.currentTarget).get("name")).trim();
      if (name) perform(async () => router.push(`/workspaces/${(await teams.create(name)).id}`));
    }}>
      <h2 className="font-semibold text-lg">Create a team</h2>
      <p className="wb-muted">You’ll be the owner. Invite existing Workbench accounts and choose what each person can do.</p>
      <div className="flex flex-wrap gap-3 items-end">
        <label className="flex-1 min-w-44 font-medium">Team name
          <input name="name" required pattern=".*\S.*" maxLength={100} className="wb-input mt-2" placeholder="Design studio"/>
        </label>
        <button className="wb-button wb-primary" disabled={busy || !rows}><Plus size={16}/>Create team</button>
      </div>
    </form>
  </div>;
}
