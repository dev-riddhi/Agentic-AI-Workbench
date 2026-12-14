import { useEffect, useRef, useState } from "react";
import { ArrowLeft, Check, FileText, Search, ShieldCheck } from "lucide-react";
import { useToast } from "@/context/toast-context";
import { accountError } from "@/lib/api/account";
import { connections, type Catalog, type Grant } from "@/lib/api/connections";
import { searchDocuments, searchOptions, type SearchMode, saveAccess, revokeAccess, renderExcerpt, type SearchResults } from "@/lib/api/document-search";
import type { DocumentResponse } from "@/lib/api/types";
import { AgentAccess, schedule } from "../connections/agent-access";
import { usePage } from "@/components/paged-list";
import { documentsApi } from "@/lib/api/documents";

type Props = { close: () => void };

function eligible(doc: DocumentResponse) {
  if (doc.status !== "stored" || doc.size_bytes === null) return false;
  if (/\.(pdf|docx)$/i.test(doc.name)) return doc.size_bytes <= 4 * 1024 * 1024;
  return doc.size_bytes <= 128 * 1024 && /\.(md|txt)$/i.test(doc.name);
}

const modes = {
  literal: { label: "Literal", hint: "Find an exact phrase, ignoring capitalization." },
  ranked: { label: "Ranked", hint: "Find individual words in any order. More distinctive words carry more weight." },
  semantic: { label: "Semantic", hint: "Include related passages using the local English model. Verify each suggestion in context." },
};

function Highlight({ text, query, mode }: { text: string; query: string; mode: SearchMode }) {
  if (mode !== "literal") {
    const words = new Set(query.toLowerCase().match(/[\p{L}\p{N}]+/gu));
    return text.split(/([\p{L}\p{N}]+)/u).map((part, index) => words.has(part.toLowerCase())
      ? <mark key={index} className="rounded bg-amber-200/70 text-inherit dark:bg-amber-500/30">{part}</mark> : part);
  }
  const literal = query.trim().replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  return text.split(new RegExp(`(${literal})`, "iu")).map((part, index) =>
    index % 2 ? <mark key={index} className="rounded bg-amber-200/70 text-inherit dark:bg-amber-500/30">{part}</mark> : part
  );
}

export function DocumentSearch({ close }: Props) {
  const { toast, confirm } = useToast();
  const [catalog, setCatalog] = useState<Catalog | null>();
  const [revision, setRevision] = useState(0);
  const [files, setFiles] = useState<DocumentResponse[]>([]);
  const selected = files.map(doc => doc.id);
  const [mode, setMode] = useState<SearchMode>("literal");
  const [options, setOptions] = useState<{ semantic: boolean; ocr: boolean }>();
  const [ocr, setOcr] = useState(false);
  const hasPDF = files.some(doc => /\.pdf$/i.test(doc.name));
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("");
  const [agentId, setAgentId] = useState("");
  const [results, setResults] = useState<SearchResults>();
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const active = useRef<AbortController | null>(null);
  const { data, pager } = usePage<{ items: DocumentResponse[]; total: number }>("/documents/page", { search: filter });
  const visible = data?.items.filter(eligible) ?? [];
  const names = new Map([...(data?.items ?? []), ...files].map(doc => [doc.id, doc.name]));
  const grants = catalog?.grants.filter(g => g.provider === "uploads") ?? [];
  const agent = catalog?.agents.find(a => a.id === agentId);
  const grant = grants.find(g => g.agent_id === agentId);

  useEffect(() => {
    const request = new AbortController();
    connections.list(request.signal)
      .then(data => { if (!request.signal.aborted) setCatalog(data); })
      .catch(() => { if (!request.signal.aborted) setCatalog(null); });
    return () => request.abort();
  }, [revision]);

  useEffect(() => {
    const request = new AbortController();
    searchOptions(request.signal)
      .then(value => { if (!request.signal.aborted) setOptions(value); })
      .catch(() => { if (!request.signal.aborted) setOptions({ semantic: false, ocr: false }); });
    return () => { request.abort(); active.current?.abort(); };
  }, []);

  function clearResults() {
    setResults(undefined);
    setError("");
    setOffset(0);
  }

  async function edit(item: Grant) {
    const ids = item.resources.map(ref => ref.split("/")[0]);
    // Resolve the saved selection independently of the current page (at most eight files).
    setBusy(true);
    const rows = await Promise.allSettled(ids.map(id => documentsApi.getDocument(id)));
    setBusy(false);
    const available = rows.flatMap(row => row.status === "fulfilled" && eligible(row.value) ? [row.value] : []);
    setAgentId(item.agent_id);
    setFiles(available);
    setOcr(item.resources.some(ref => ref.includes("/ocr/")));
    setFilter("");
    clearResults();
    if (ids.length !== available.length) setError("Some files are unavailable. Review your selection before replacing access.");
  }

  async function search(page = 0) {
    const request = new AbortController();
    active.current = request;
    setBusy(true);
    setError("");
    try {
      const data = await searchDocuments(selected, query.trim(), request.signal, mode, hasPDF && ocr, page, results?.resources);
      if (request.signal.aborted) return;
      setResults(data);
      setOffset(page);
    } catch (err) {
      if (request.signal.aborted) return;
      clearResults();
      setError(accountError(err));
    } finally {
      active.current = null;
      setBusy(false);
    }
  }

  async function changeAccess(target: Catalog["agents"][number], revoke: boolean) {
    if (!revoke && !results) return;
    const files = selected.map(id => names.get(id) + " (" + id.slice(0, 8) + ")").join(", ");
    if (!await confirm({
      title: revoke ? `Revoke document search for ${target.name}?` : `Save document search for ${target.name}?`,
      message: schedule(target) + ". " + (revoke ? "Schedules and saved answers remain. Future searches will be blocked."
        : `Manual and scheduled runs can search all lines in these versions. Saved answers may contain excerpts. ${results?.resources.some(ref => ref.includes("/ocr/")) ? "Access includes text recognized by OCR. " : ""}${files}.${grant ? " This replaces the previous selection." : ""}`),
      danger: revoke, confirmText: revoke ? "Revoke access" : "Confirm access",
    })) return;
    setBusy(true);
    try {
      if (revoke) await revokeAccess(target.id);
      else if (results) await saveAccess(target.id, results.resources, grant?.version);
      toast.success(revoke ? "Document search revoked" : "Document search saved");
      setAgentId("");
      setCatalog(undefined);
      setRevision(n => n + 1);
    } catch (err) {
      toast.error(accountError(err));
    } finally {
      setBusy(false);
    }
  }

  return <div className="mx-auto max-w-6xl text-sm space-y-5 wrap-anywhere">
    <button className="wb-link flex items-center gap-2" onClick={close}><ArrowLeft size={16}/>Documents</button>
    <div><h1 className="wb-title">Search document contents</h1>
      <p className="wb-muted mt-2">Find matching lines in your uploads. Share the selected versions with a local agent only when you’re ready.</p>
    </div>
    <div className="grid gap-5 items-start lg:grid-cols-[minmax(17rem,0.8fr)_minmax(0,1.6fr)]">
      <section className="wb-panel p-5 space-y-4 min-w-0">
        <div className="flex items-center justify-between gap-2">
          <h2 className="font-semibold">Source files</h2>
          <span className="text-xs wb-muted">{selected.length} of 8 selected</span>
        </div>
        <p className="wb-muted text-xs leading-5">UTF-8 .md and .txt up to 128 KiB. DOCX and PDF up to 4 MiB each. Search covers Word paragraphs and table rows, and up to 50 PDF pages.</p>
        <input type="search" maxLength={200} className="wb-input" aria-label="Filter sources" placeholder="Filter sources" value={filter}
          onChange={e => setFilter(e.target.value)}/>
        <div className="max-h-80 overflow-auto rounded-xl border border-[var(--line)]">
          {data && !visible.length && <p className="wb-muted p-4">No eligible files on this page.</p>}
          {visible.map(doc => {
            const index = selected.indexOf(doc.id);
            return <label key={doc.id} className="flex items-center gap-3 cursor-pointer p-3 has-checked:bg-[var(--tint)] border-b last:border-0 border-[var(--line)]">
              <input className="accent-teal-700 size-4 shrink-0" type="checkbox" checked={index >= 0}
                disabled={busy || (index < 0 && selected.length >= 8)}
                onChange={() => { clearResults(); setOcr(false); setFiles(index < 0 ? [...files, doc] : files.filter(file => file.id !== doc.id)); }}/>
              <span className="flex-1 min-w-0">{doc.name}<span className="block text-xs font-mono wb-muted">{doc.id.slice(0, 8)}</span></span>
              {index >= 0 && <strong className="text-[var(--accent)] text-xs">D{index + 1}</strong>}
            </label>;
          })}
        </div>
        {pager}
        {files.map((file, index) => <button key={file.id} className="block text-left text-xs wb-link" disabled={busy}
          onClick={() => { clearResults(); setOcr(false); setFiles(files.filter(doc => doc.id !== file.id)); }}>
          Remove D{index + 1} · {file.name}
        </button>)}
        {!!selected.length && <button className="wb-link text-xs" disabled={busy}
          onClick={() => { setFiles([]); setOcr(false); clearResults(); }}>Clear selection</button>}
      </section>
      <div className="min-w-0 space-y-5">
        <section className="wb-panel p-5 space-y-4">
          <fieldset disabled={busy} className="space-y-3 min-w-0">
            <legend className="font-semibold mb-3">Search mode</legend>
            <div className="flex flex-wrap gap-1 p-1 rounded-xl bg-[var(--canvas)] border border-[var(--line)]">
              {(Object.keys(modes) as SearchMode[]).map(key => <label key={key}
                className="flex items-center justify-center cursor-pointer flex-1 gap-2 px-3 py-2 rounded-lg has-checked:bg-[var(--tint)] has-checked:text-[var(--accent)] has-checked:font-semibold has-disabled:opacity-60 has-disabled:cursor-default">
                <input type="radio" name="mode" value={key} checked={mode === key} className="accent-teal-700"
                  disabled={key === "semantic" && !options?.semantic} onChange={() => { setMode(key); clearResults(); }}/>
                {modes[key].label}
              </label>)}
            </div>
            <p className="wb-muted text-xs leading-5">{modes[mode].hint}
              {options && !options.semantic && " Semantic search requires the local embedding model."}</p>
            {hasPDF && <div className="rounded-xl border border-[var(--line)] p-3 space-y-1">
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={ocr} disabled={!options?.ocr && !ocr} className="size-4 accent-teal-700"
                  onChange={e => { setOcr(e.target.checked); clearResults(); }}/>
                Use local OCR on pages without text
              </label>
              <p className="text-xs wb-muted leading-5">{options?.ocr
                ? "Up to four image-only pages per PDF. Check recognized text against the original. Saving access includes these pages."
                : "This host needs Tesseract with English data to read scans."}</p>
            </div>}
          </fieldset>
          <form className="flex flex-wrap gap-2" onSubmit={e => { e.preventDefault(); if (!busy && selected.length && query.trim()) void search(); }}>
            <input className="wb-input flex-1 basis-44" type="search" aria-label="Find text" placeholder="Find a word or phrase"
              value={query} maxLength={120} disabled={busy} onChange={e => { setQuery(e.target.value); clearResults(); }}/>
            <button className="wb-button wb-primary" type="submit" disabled={busy || !selected.length || !query.trim() || (hasPDF && ocr && !options?.ocr)}><Search size={16}/>Search</button>
          </form>
          {error && <p role="alert" className="text-amber-800 dark:text-amber-300">{error}</p>}
          <p className="wb-muted text-xs" role="status">{busy ? "Working…" : results
            ? results.hits.length ? `Matching lines ${offset + 1}–${offset + results.hits.length}` : "Insufficient evidence. No matching lines in the searchable text."
            : "Choose up to eight files and enter a query."}</p>
          {results?.limited && <p className="wb-muted text-xs">Showing the top 80 lines. Narrow your search for more specific results.</p>}
          {results && Object.entries(results.skipped_pages ?? {}).map(([slot, pages]) =>
            <p key={slot} role="status" className="rounded-lg bg-amber-100/70 p-3 text-xs leading-5 text-amber-900 dark:bg-amber-950/50 dark:text-amber-200">
              <strong>{slot} · No searchable text on {pages.length === 1 ? "page" : "pages"} {pages.join(", ")}.</strong>{" "}
              {ocr ? "OCR could not recover text from these pages." : "Scanned pages may need OCR."}
            </p>
          )}
          {results?.hits.map(hit => <div key={hit.citation} className="border-t border-[var(--line)] pt-3">
            <div className="flex flex-wrap gap-2 items-center text-xs mb-2"><FileText size={15} className="shrink-0"/>
              <span className="font-semibold">{hit.title}</span><code className="text-[var(--accent)]">{hit.citation}</code>
              {hit.related && <span className="wb-muted">Related meaning</span>}
              {hit.recognized && <strong className="text-amber-800 dark:text-amber-300">OCR · Check original</strong>}
            </div>
            <p className="whitespace-pre-wrap leading-6"><Highlight text={renderExcerpt(hit)} query={query} mode={results.mode}/></p>
          </div>)}
          {results && (offset > 0 || results.next_offset !== null) && <div className="flex gap-2">
            <button className="wb-button" disabled={busy || !offset} onClick={() => search(Math.max(0, offset - 8))}>Previous</button>
            <button className="wb-button" disabled={busy || results.next_offset === null} onClick={() => search(results.next_offset ?? 0)}>Next</button>
          </div>}
        </section>
        <section className="wb-panel p-5 space-y-4">
          <h2 className="font-semibold flex items-center gap-2"><ShieldCheck size={18} className="text-[var(--accent)]"/>Agent access</h2>
          {catalog?.agents.filter(a => grants.some(g => g.agent_id === a.id)).map(a => {
            const item = grants.find(g => g.agent_id === a.id)!;
            return <AgentAccess key={item.version} agent={a} grant={item} paused={a.has_tools || catalog.testing}
              canEdit={!catalog.testing && !a.has_tools} busy={busy} edit={() => edit(item)} revoke={() => changeAccess(a, true)}
              summary={item.resources.map(ref => {
                const [id] = ref.split("/");
                const name = names.has(id) ? names.get(id) + " (" + id.slice(0, 8) + ")" : "File " + id.slice(0, 8);
                return ref.includes("/ocr/") ? name + " (OCR)" : name;
              }).join(" · ")}/>;
          })}
          {!catalog || catalog.testing ? <p role="status" className="wb-muted">{catalog === undefined ? "Checking permissions…" :
            catalog === null ? "Could not load permissions. Reopen Search contents." : "Switch off Gemini testing to grant document search."}</p> : <>
            <p className="wb-muted text-xs leading-5">Search once to verify file versions. The agent can search every line of the selected files. Use an agent with ordinary tools and other connections off.</p>
            <div className="flex items-center flex-wrap gap-2">
              <select aria-label="Agent" className="wb-input flex-1 basis-48" value={agentId} disabled={busy} onChange={e => setAgentId(e.target.value)}>
                <option value="">Choose an agent</option>
                {catalog.agents.map(a => {
                  const taken = catalog.grants.some(g => g.agent_id === a.id && g.provider !== "uploads");
                  return <option key={a.id} disabled={a.has_tools || taken} value={a.id}>{a.name}{a.has_tools ? " · Tools enabled" : taken ? " · Uses another connection" : ""}</option>;
                })}
              </select>
              <button className="wb-button wb-primary" disabled={busy || !agent || !results} onClick={() => agent && changeAccess(agent, false)}>
                <Check size={16}/>{grant ? "Replace access" : "Save access"}
              </button>
            </div>
            {agent && <p className="wb-muted text-xs">{schedule(agent)} · Applies to manual and scheduled runs.</p>}
          </>}
        </section>
      </div>
    </div>
  </div>;
}
