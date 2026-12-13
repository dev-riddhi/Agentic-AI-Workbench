"use client";

import { useEffect, useState } from "react";
import { Mail, Folder, FolderPlus, NotebookText, RefreshCw, ShieldCheck } from "lucide-react";
import { connections, type Catalog } from "@/lib/api/connections";
import { useToast } from "@/context/toast-context";
import { gmail, mailError } from "@/lib/api/gmail";
import { GmailPanel } from "./gmail-panel";
import { FolderAccess } from "./folder-access";

export default function ConnectionsPage() {
  const [mail, setMail] = useState(false);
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
        const ticket = new URLSearchParams(window.location.hash.slice(1)).get("gmail");
        if (ticket) {
          history.replaceState(null, "", location.pathname);
          setMail(true);
          if (ticket === "denied") toast.warning("Google consent cancelled or expired.");
          else {
            try {
              await gmail.finish(ticket);
              toast.success("Gmail connected. No agents have access yet.");
            } catch (error) {
              toast.error(mailError(error));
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
  const available = provider?.aliases.filter(name => !data?.connections.some(c => c.alias === name));

  return <div className="mx-auto max-w-6xl space-y-6 text-sm wrap-anywhere">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 className="wb-title">Connections</h1>
        <p className="wb-muted mt-2">Choose what each agent can search and read.</p>
      </div>
      <button className="wb-button" onClick={reload} disabled={data === undefined || busy}>
        <RefreshCw size={15}/> Refresh
      </button>
    </div>
    {!data || !provider ? <p role="status">{data === undefined ? "Checking connections…" : "Connections unavailable. Try refreshing."}</p> : <>
      <div className="inline-flex gap-1 rounded-xl p-1 border border-[var(--line)] bg-[var(--surface)]" role="group" aria-label="Provider">
        {[false, true].map(value => <button key={String(value)} aria-pressed={mail === value} onClick={() => setMail(value)}
          className="flex items-center gap-2 px-4 py-2 rounded-lg font-medium wb-muted aria-pressed:bg-[var(--tint)] aria-pressed:text-[var(--accent)]">
          {value ? <><Mail size={16}/> Gmail</> : <><NotebookText size={16}/> Local notes</>}
        </button>)}
      </div>
      {data.testing && <p role="status" className="wb-panel p-4">Connection access is paused in Gemini testing mode. Ask an administrator to switch to local inference.</p>}
      {mail ? <GmailPanel data={data} reload={reload}/> : <div className="grid gap-5 md:grid-cols-[15rem_minmax(0,1fr)] xl:grid-cols-[18rem_minmax(0,1fr)] items-start">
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
