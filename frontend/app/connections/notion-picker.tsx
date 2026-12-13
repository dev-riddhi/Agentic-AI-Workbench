import { useEffect, useState } from "react";
import { ArrowLeft, ChevronRight, Database, FileText, Search, X } from "lucide-react";
import { accountError, type Selected } from "@/lib/api/account";
import { notion, type NotionPage } from "@/lib/api/notion";

const limit = 6;

export function NotionPicker({ id, selected, change }: {
  id: string; selected: Selected[]; change: (entries: Selected[]) => void;
}) {
  const [input, setInput] = useState("");
  const [query, setQuery] = useState("");
  const [source, setSource] = useState<{ id: string; name: string }>();
  const [cursors, setCursors] = useState<string[]>([]);
  const [page, setPage] = useState<NotionPage>();
  const [error, setError] = useState("");

  useEffect(() => {
    const request = new AbortController();
    notion.browse(id, source ? "" : query, source?.id, cursors.at(-1), request.signal)
      .then(data => { if (!request.signal.aborted) setPage(data); })
      .catch(err => { if (!request.signal.aborted) setError(accountError(err)); });
    return () => request.abort();
  }, [id, source, query, cursors]);

  function navigate(next: string[] = []) {
    setError("");
    setPage(undefined);
    setCursors(next);
  }

  return <div className="space-y-3">
    <div className="flex gap-2 items-center justify-between">
      <h3 className="font-medium">Pages and databases</h3>
      <span className="text-xs wb-muted">{selected.length} of {limit} selected</span>
    </div>
    <div className="border border-[var(--line)] rounded-xl overflow-hidden">
      {source ? <div className="flex gap-2 items-center bg-[var(--canvas)] px-3 py-2">
        <button className="wb-icon shrink-0" aria-label="Back to workspace" onClick={() => { setSource(undefined); navigate(); }}>
          <ArrowLeft size={16}/>
        </button>
        <Database size={16} className="text-[var(--accent)] shrink-0"/>
        <span className="font-medium">{source.name}</span>
      </div> : <form className="flex gap-2 items-center px-3 py-2 bg-[var(--canvas)]" onSubmit={event => {
        event.preventDefault(); setQuery(input.trim()); navigate();
      }}>
        <Search size={16} className="wb-muted shrink-0"/>
        <input type="search" className="flex-1 min-w-0 py-2" value={input} maxLength={120}
          aria-label="Search Notion titles" placeholder="Search Notion titles" onChange={event => setInput(event.target.value)}/>
        <button className="wb-button" type="submit">Search</button>
      </form>}
      {!page ? <p role="status" className="p-4 wb-muted">{error || "Loading shared pages…"}</p> : <>
        <div className="max-h-64 overflow-auto">
          {!page.entries.length && <p className="wb-muted p-4">{source ? "No available rows on this page." :
            "No matching pages. Check the title or share more content in Notion."}</p>}
          {page.entries.map(entry => {
            const row = "flex items-center text-left w-full gap-3 px-4 py-3 border-t border-[var(--line)]";
            if (entry.kind === "database") return <button className={row + " hover:bg-[var(--canvas)]"}
              key={entry.id} onClick={() => { setSource(entry); navigate(); }}>
              <Database size={16} className="text-[var(--accent)] shrink-0"/>
              <span className="font-medium">{entry.name}</span>
              <span className="ml-auto wb-muted text-xs">Database</span><ChevronRight size={15} className="shrink-0"/>
            </button>;
            const checked = selected.some(item => item.ref === entry.ref);
            return <label className={row + " cursor-pointer has-checked:bg-[var(--tint)]"} key={entry.id}>
              <input type="checkbox" checked={checked} className="size-4 accent-teal-700 shrink-0"
                disabled={!checked && selected.length >= limit}
                onChange={() => change(checked ? selected.filter(item => item.ref !== entry.ref) :
                  [...selected, { ref: entry.ref, name: entry.name }])}/>
              <FileText className="wb-muted shrink-0" size={16}/>{entry.name}
              <span className="ml-auto wb-muted text-xs">{entry.kind === "row" ? "Row" : "Page"}</span>
            </label>;
          })}
        </div>
        {(!!cursors.length || page.next_cursor) && <div className="flex justify-between gap-3 p-3 border-t border-[var(--line)]">
          <button className="wb-button" disabled={!cursors.length} onClick={() => navigate(cursors.slice(0, -1))}>Previous</button>
          <button className="wb-button" disabled={!page.next_cursor} onClick={() => navigate([...cursors, page.next_cursor!])}>Next</button>
        </div>}
      </>}
    </div>
    {!!selected.length && <div className="flex flex-wrap gap-2">
      {selected.map(item => <button className="wb-button max-w-full" key={item.ref}
        aria-label={`Remove ${item.name ?? "unavailable page"}`} onClick={() => change(selected.filter(other => other !== item))}>
        {item.ref.includes("/") && <Database size={14} className="shrink-0"/>}
        <span className="truncate">{item.name ?? "Unavailable page"}</span><X size={14} className="shrink-0"/>
      </button>)}
    </div>}
  </div>;
}
