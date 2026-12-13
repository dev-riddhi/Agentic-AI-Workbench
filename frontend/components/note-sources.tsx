"use client";

import { useEffect, useState } from "react";
import { ChevronDown, FileText } from "lucide-react";
import { connections, type Source } from "@/lib/api/connections";

function Excerpt({ source }: { source: Source }) {
  const [note, setNote] = useState<{ text: string; truncated: boolean } | null>();
  useEffect(() => {
    const controller = new AbortController();
    connections.preview(source, controller.signal)
      .then(data => { if (!controller.signal.aborted) setNote(data); })
      .catch(() => { if (!controller.signal.aborted) setNote(null); });
    return () => controller.abort();
  }, [source]);

  if (!note) return <p role="status" className="wb-muted p-3">{note === null
    ? "This version is unavailable. Check the connection or run again with the latest note."
    : "Checking source…"}</p>;
  return <div className="p-3 text-xs bg-[var(--canvas)] font-mono">
    {note.text ? note.text.split("\n").map((line, index) => <div key={index} className="flex leading-6">
      <span className="wb-muted mr-3 select-none">{source.line_start + index}</span>
      <span className="whitespace-pre-wrap">{line}</span>
    </div>) : "Empty note"}
    {note.truncated && <p className="wb-muted">Excerpt ends here.</p>}
  </div>;
}

export function NoteSources({ sources }: { sources: Source[] }) {
  const [active, setActive] = useState<number>();
  return <section>
    <h2 className="font-semibold mb-2">Notes read during this run</h2>
    {sources.map((source, index) => <div className="border-t border-[var(--line)]" key={index}>
      <button className="wb-link flex w-full items-center gap-2 py-3 text-left" aria-expanded={active === index}
        onClick={() => setActive(active === index ? undefined : index)}>
        <FileText size={16} className="shrink-0"/>
        {source.title} · Lines {source.line_start}–{source.line_end}
        <ChevronDown size={16} className="ml-auto shrink-0"/>
      </button>
      {active === index && <Excerpt source={source}/>}
    </div>)}
  </section>;
}
