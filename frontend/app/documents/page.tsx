"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePage } from "@/components/paged-list";
import { DocumentSearch } from "./document-search";
import { Download, FileText, RefreshCw, Search, Trash2, Upload } from "lucide-react";
import { useToast } from "@/context/toast-context";
import { documentsApi } from "@/lib/api/documents";
import type { DocumentResponse } from "@/lib/api/types";
import { parseUTCDate } from "@/lib/utils/date";

function size(bytes: number | null) {
  if (bytes === null) return "Size unknown";
  if (bytes < 1024) return bytes + " B";
  return bytes < 1048576 ? (bytes / 1024).toFixed(1) + " KB" : (bytes / 1048576).toFixed(1) + " MB";
}

export default function DocumentsPage() {
  const { toast, confirm } = useToast();
  type AgentLink = { id: string; name: string };
  type Item = DocumentResponse & { attached: AgentLink[]; grants: AgentLink[] };
  const [searching, setSearching] = useState(false);
  const [search, setSearch] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const { data, pending: loading, failed: error, pager, retry } = usePage<{ total: number; items: Item[] }>(
    searching ? null : "/documents/page", { search },
  );
  const visible = data?.items ?? [];
  const [progress, setProgress] = useState<number | null>(null);
  const [dragging, setDragging] = useState(false);

  useEffect(() => {
    if (window.location.hash === "#search") {
      window.history.replaceState(null, "", window.location.pathname);
      queueMicrotask(() => setSearching(true));
    }
  }, []);

  async function upload() {
    if (!file || progress !== null) return;
    setProgress(0);
    try {
      await documentsApi.uploadDocument(file, event => {
        if (event.total) setProgress(Math.round(100 * event.loaded / event.total));
      });
      retry();
      setFile(null);
      setSearch("");
      toast.success("Document uploaded");
    } catch {
      toast.error("Upload failed. Check the connection and try again.");
    } finally {
      setProgress(null);
    }
  }

  async function remove(doc: DocumentResponse) {
    if (!await confirm({ title: "Delete document?", message: `Remove “${doc.name}” from your workspace? Agents will lose access to this file.`, danger: true, confirmText: "Delete" })) return;
    try {
      await documentsApi.deleteDocument(doc.id);
      retry();
      toast.success("Document deleted");
    } catch {
      toast.error("Could not delete this document.");
    }
  }

  if (searching) return <DocumentSearch close={() => { setSearching(false); retry(); }}/>;
  return <div className="space-y-6 text-sm">
    <div className="flex flex-wrap gap-3 justify-between items-center">
      <div><h1 className="wb-title">Documents</h1>
        <p className="wb-muted mt-1">Search selected DOCX, PDF and text files and choose which local agents can use them.</p>
      </div>
      <button className="wb-button" disabled={loading || error || progress !== null} onClick={() => setSearching(true)}>
        <Search size={16}/>Search contents
      </button>
    </div>
    <section className="wb-panel p-4 flex flex-wrap gap-3 items-center">
      <label className={`relative flex flex-1 basis-64 min-w-0 cursor-pointer gap-4 items-center justify-center rounded-xl border border-dashed py-7 px-4 focus-within:ring-2 focus-within:ring-teal-600 ${dragging ? "bg-[var(--tint)] border-teal-600" : "border-zinc-400"}`}
        onDragOver={e => { e.preventDefault(); setDragging(true); }} onDragLeave={() => setDragging(false)}
        onDrop={e => { e.preventDefault(); setDragging(false); if (progress === null) setFile(e.dataTransfer.files[0] ?? null); }}>
        <Upload size={22} className="shrink-0 text-[var(--accent)]"/>
        <span className="min-w-0 wrap-anywhere"><strong>{file ? file.name : "Choose a file or drop it here"}</strong>
          <span className="block wb-muted text-xs mt-1">{file ? size(file.size) : "One document per upload"}</span></span>
        <input className="sr-only" type="file" disabled={progress !== null} onChange={e => { setFile(e.target.files?.[0] ?? null); e.target.value = ""; }}/>
      </label>
      {file && <div className="flex gap-2"><button className="wb-button" disabled={progress !== null} onClick={() => setFile(null)}>Cancel</button>
        <button className="wb-button wb-primary" disabled={loading || progress !== null} onClick={upload}>
          {progress === null ? "Upload" : progress === 100 ? "Saving…" : "Uploading " + progress + "%"}
        </button></div>}
    </section>
    <section className="wb-panel">
      <div className="flex flex-wrap items-center justify-between gap-3 p-4">
        <h2 className="font-semibold">Your files {!loading && !error && `(${data?.total})`}</h2>
        <div className="flex w-full sm:w-auto gap-2">
          <label className="relative flex-1"><Search size={16} className="absolute left-3 top-3 wb-muted"/>
            <input className="wb-input pl-9!" aria-label="Search files" placeholder="Filter filenames" type="search" maxLength={200} value={search} onChange={e => setSearch(e.target.value)}/></label>
          <button className="wb-icon" aria-label="Refresh documents" disabled={loading || progress !== null} onClick={() => { retry(); }}><RefreshCw size={16}/></button>
        </div>
      </div>
      {loading || error || !visible.length ? <p className="p-9 text-center wb-muted" role="status">
        {loading ? "Loading files…" : error ? "Could not load documents. Try refreshing." : search ? "No matching files." : "No documents uploaded yet."}
      </p> : visible.map(doc => <div key={doc.id} className="flex flex-wrap items-center gap-3 p-4 border-t border-[var(--line)]">
        <FileText className="text-[var(--accent)]" size={20}/>
        <div className="flex-1 min-w-36"><h3 className="font-medium wrap-anywhere">{doc.name}</h3>
          <p className="text-xs wb-muted mt-1">{size(doc.size_bytes)} · {parseUTCDate(doc.created_at).toLocaleString()}</p>
          {doc.attached.map(a => <Link key={a.id} className="block text-xs wb-link mt-1 wrap-anywhere"
            href={`/agents/${a.id}?tab=knowledge`}>Attached to {a.name}</Link>)}
          {doc.grants.map(a => <Link key={a.id} className="block text-xs wb-link mt-1 wrap-anywhere"
            href={`/agents/${a.id}`}>Saved search grant · {a.name}</Link>)}
        </div>
        <span className="wb-muted text-xs">{doc.status === "stored" ? "Stored" : "Unavailable"}</span>
        <button className="wb-icon" aria-label={`Download ${doc.name}`} disabled={doc.status !== "stored"}
          onClick={() => documentsApi.downloadDocument(doc.id, doc.name).catch(() => toast.error("Download failed."))}><Download size={16}/></button>
        <button className="wb-icon" aria-label={`Delete ${doc.name}`} onClick={() => remove(doc)}><Trash2 size={16}/></button>
      </div>)}
      {pager}
    </section>
  </div>;
}
