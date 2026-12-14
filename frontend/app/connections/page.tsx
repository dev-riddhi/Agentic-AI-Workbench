"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Cloud, Hash, ListChecks, MessagesSquare, Notebook, Sunrise, BookOpen, CalendarDays, GitPullRequest, HardDrive, Mail, Folder, FolderPlus, NotebookText, RefreshCw, ShieldCheck } from "lucide-react";
import { connections, type Catalog } from "@/lib/api/connections";
import { useRuntime } from "@/context/runtime-context";
import { useToast } from "@/context/toast-context";
import { gmail } from "@/lib/api/gmail";
import { drive } from "@/lib/api/drive";
import { accountError } from "@/lib/api/account";
import { notion } from "@/lib/api/notion";
import { DocumentPanel } from "./document-panel";
import { AccountPanel } from "./account-panel";
import { github } from "@/lib/api/github";
import { calendar } from "@/lib/api/calendar";
import { FolderAccess } from "./folder-access";

import { WorkPanel } from "./work-panel";
import { isWorkProvider, workAccounts } from "@/lib/api/work-sources";

const providers = { ...workAccounts, drive, gmail, notion, calendar, github };

const tabs = [
  { id: "notes", label: "Local notes", icon: NotebookText },
  { id: "gmail", label: "Gmail", icon: Mail },
  { id: "drive", label: "Drive & Docs", icon: HardDrive },
  { id: "notion", label: "Notion", icon: BookOpen },
  { id: "calendar", label: "Calendar", icon: CalendarDays },
  { id: "github", label: "GitHub", icon: GitPullRequest },
  { id: "slack", label: "Slack", icon: Hash },
  { id: "jira", label: "Jira", icon: ListChecks },
  { id: "onedrive", label: "OneDrive", icon: Cloud },
  { id: "onenote", label: "OneNote", icon: Notebook },
  { id: "teams", label: "Teams", icon: MessagesSquare },
] as const;

export default function ConnectionsPage() {
  const { status } = useRuntime();
  const [tab, setTab] = useState<typeof tabs[number]["id"]>("notes");
  const [version, setVersion] = useState(0);
  const [selected, setSelected] = useState("");
  const [data, setData] = useState<Catalog | null>();
  const [busy, setBusy] = useState(false);
  const { toast } = useToast();

  useEffect(() => {
    const request = new AbortController();
    connections.list(request.signal)
      .then(async result => {
        if (request.signal.aborted) return;
        const fragment = new URLSearchParams(window.location.hash.slice(1));
        const provider = (Object.keys(providers) as (keyof typeof providers)[]).find(key => fragment.has(key));
        const ticket = provider && fragment.get(provider);
        if (provider && ticket) {
          history.replaceState(null, "", location.pathname);
          setTab(provider);
          if (ticket === "denied") toast.warning("Consent cancelled or expired.");
          else {
            try {
              await providers[provider].finish(ticket);
              toast.success("Account connected. No agents have access yet.");
            } catch (error) {
              toast.error(accountError(error));
            }
          }
        }
        if (!request.signal.aborted) setData(result);
      })
      .catch(() => { if (!request.signal.aborted) setData(null); });
    return () => request.abort();
  }, [version, toast]);

  function reload() {
    setData(undefined);
    setVersion(v => v + 1);
  }
  async function connect(alias: string) {
    setBusy(true);
    try {
      const result = await connections.connect(alias);
      setSelected(result.id);
      toast.success("Folder connected. Choose which notes to share.");
      reload();
    } catch {
      toast.error("Could not connect. Refresh and check folder approval on the host.");
    } finally {
      setBusy(false);
    }
  }
  const provider = data?.providers.find(p => p.id === "local_notes");
  const active = data?.connections.find(item => item.id === selected) ?? data?.connections[0];
  const paused = !!data?.testing || status?.network_mode === "local-only";
  const available = provider?.aliases.filter(name => !data?.connections.some(c => c.alias === name));

  return <div className="mx-auto max-w-6xl space-y-6 text-sm wrap-anywhere">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 className="wb-title">Connections</h1>
        <p className="wb-muted mt-2">Choose what each agent can search and read.</p>
      </div>
      <div className="flex flex-wrap gap-2">
        <Link href="/documents#search" className="wb-button"><BookOpen size={16}/>Document search</Link>
        <Link href="/connections/preview" className="wb-button"><Sunrise size={16}/>Preview briefing</Link>
        <button className="wb-button" onClick={reload} disabled={data === undefined || busy}>
          <RefreshCw size={15}/> Refresh
        </button>
      </div>
    </div>
    {!data || !provider ? <p role="status">{data === undefined ? "Checking connections…" : "Connections unavailable. Try refreshing."}</p> : <>
      <div className="inline-flex flex-wrap gap-1 rounded-xl p-1 border border-[var(--line)] bg-[var(--surface)]" role="group" aria-label="Provider">
        {tabs.map(({ id, label, icon: Icon }) => <button key={id} aria-pressed={tab === id} onClick={() => setTab(id)}
          className="flex items-center gap-2 px-2 sm:px-4 text-xs sm:text-sm py-2 rounded-lg font-medium wb-muted aria-pressed:bg-[var(--tint)] aria-pressed:text-[var(--accent)]">
          <Icon className="hidden sm:block" size={16}/>{label}
        </button>)}
      </div>
      {status?.network_mode === "local-only" && <p role="status" className="wb-panel p-4">Local only. Hosted access is paused. You can still revoke grants or use local notes.</p>}
      {data.testing && <p role="status" className="wb-panel p-4">Connection access is paused in Gemini testing mode. Ask an administrator to switch to local inference.</p>}
      {isWorkProvider(tab) ? <WorkPanel key={tab + paused} provider={tab} data={data} paused={paused} reload={reload}/> :
        tab === "drive" || tab === "notion" ?
        <DocumentPanel key={tab + paused} paused={paused} provider={tab} data={data} reload={reload}/> :
        tab !== "notes" ? <AccountPanel key={tab + paused} paused={paused} provider={tab} data={data} reload={reload}/> : <div className="grid gap-5 md:grid-cols-[15rem_minmax(0,1fr)] xl:grid-cols-[18rem_minmax(0,1fr)] items-start">
        <aside className="wb-panel min-w-0 p-4 space-y-4">
          <div className="flex items-center gap-3">
            <span className="rounded-xl bg-[var(--tint)] text-[var(--accent)] p-2.5"><NotebookText size={21}/></span>
            <div><h2 className="font-semibold text-base">Local notes</h2>
              <p className="wb-muted text-xs mt-0.5">Markdown &amp; plain text</p></div>
          </div>
          {!!data.connections.length && <div className="space-y-1">
            <p className="wb-kicker py-1">Connected folders</p>
            {data.connections.map(item => <button key={item.id} aria-pressed={active?.id === item.id}
              className="flex w-full items-center text-left gap-2 p-3 rounded-lg aria-pressed:bg-[var(--tint)] aria-pressed:text-[var(--accent)] hover:underline"
              onClick={() => setSelected(item.id)}>
              <Folder size={16} className="shrink-0"/><span className="font-medium">{item.alias}</span>
              <span className={`ml-auto size-2 shrink-0 rounded-full ${item.available ? "bg-teal-600" : "bg-amber-500"}`}
                aria-label={item.available ? "Available" : "Unavailable"}/>
            </button>)}
          </div>}
          {!!available?.length && <div className="space-y-2">
            <p className="wb-kicker">Approved on this host</p>
            {available.map(name => <button key={name} className="wb-button w-full justify-start" onClick={() => connect(name)} disabled={busy}>
              <FolderPlus size={16} className="shrink-0"/>Connect {name}
            </button>)}
          </div>}
          <p className="wb-muted flex items-center gap-2 text-xs pt-4 border-t border-[var(--line)]"><ShieldCheck size={16}/>Read only · Checked on demand</p>
        </aside>
        <div className="min-w-0 space-y-5">
          {active ? <FolderAccess key={active.id} item={active} data={data} limit={provider.max_grant} reload={reload}/>
            : !!available?.length && <section className="wb-panel p-7">
              <h2 className="text-lg font-semibold">Connect your first folder</h2>
              <p className="wb-muted mt-2 leading-6">Select an approved folder under Local notes. Agents only get access after you choose files and save permissions.</p>
            </section>}
          <details className="wb-panel p-5" open={!active && !available?.length}>
            <summary className="cursor-pointer font-semibold">Set up a local folder</summary>
            <div className="mt-4 space-y-3 leading-6">
              <p>On the backend host, add this account to <code>backend/database/notes-folders.json</code>. Replace the example path with a dedicated local folder or Obsidian vault.</p>
              <pre className="rounded-lg bg-[var(--canvas)] p-4 whitespace-pre-wrap text-xs">{JSON.stringify({ [data.owner]: { "Team notes": "D:/Notes" } }, null, 2)}</pre>
              <p className="wb-muted">Keep the file private. Only approve trusted folders outside uploads and outputs. Save the file and click Refresh.</p>
            </div>
          </details>
        </div>
      </div>}
    </>}
  </div>;
}
