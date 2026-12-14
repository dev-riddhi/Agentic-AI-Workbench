"use client";

import { useEffect, useState } from "react";
import { ChevronDown, FileText } from "lucide-react";
import { excerpt, renderExcerpt, type DocumentSource } from "@/lib/api/document-search";

function Line({ source }: { source: DocumentSource }) {
  const [text, setText] = useState<string | null>();
  useEffect(() => {
    const request = new AbortController();
    excerpt(source, request.signal)
      .then(hit => { if (!request.signal.aborted) setText(renderExcerpt(hit)); })
      .catch(() => { if (!request.signal.aborted) setText(null); });
    return () => request.abort();
  }, [source]);
  return <p role="status" className="rounded-lg bg-[var(--canvas)] p-3 leading-6 whitespace-pre-wrap">
    {text === undefined ? "Checking source…" : text ?? "This version is unavailable. Check Documents and run again."}
  </p>;
}

export function DocumentSources({ sources }: { sources: DocumentSource[] }) {
  const [active, setActive] = useState<number>();
  return <section>
    <h2 className="font-semibold mb-2">Document search results</h2>
    <p className="wb-muted text-xs mb-3">Open a returned line to check it against the saved file version.</p>
    {sources.map((source, index) => <div key={index} className="border-t border-[var(--line)]">
      <button className="wb-link flex w-full items-center gap-2 py-3 text-left" aria-expanded={active === index}
        onClick={() => setActive(active === index ? undefined : index)}>
        <FileText size={16} className="shrink-0"/>
        [D{source.slot}{source.page && `:P${source.page}`}:L{source.line}] {source.title}{source.page && ` · Page ${source.page}`}
        {source.recognized && <span className="wb-muted text-xs">OCR · Verify against original</span>}
        <ChevronDown size={16} className="ml-auto shrink-0"/>
      </button>
      {active === index && <Line source={source}/>}
    </div>)}
  </section>;
}
