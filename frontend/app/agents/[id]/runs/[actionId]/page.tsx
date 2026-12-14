"use client";

import { use, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft, Download, FileText, Wrench } from "lucide-react";
import { workNames } from "@/lib/api/work-sources";
import { getRun, type RunDetail } from "@/lib/api/dashboard";
import { InterruptedRun } from "@/components/interrupted-run";
import { DocumentSources } from "@/components/document-sources";
import { NoteSources } from "@/components/note-sources";
import { RunFacts } from "@/components/run-context";
import { RunStatus } from "@/components/run-status";
import { agentsApi } from "@/lib/api/agents";
import type { AgentActionRecord } from "@/lib/api/types";
import { outputsApi } from "@/lib/api/outputs";
import { useToast } from "@/context/toast-context";

function Traces({ run }: { run: RunDetail }) {
  const [calls, setCalls] = useState<AgentActionRecord["tool_calls"]>();
  const [pending, setPending] = useState(false);
  const [open, setOpen] = useState(false);
  async function toggle() {
    if (open || calls) {
      setOpen(!open);
      return;
    }
    setPending(true);
    try {
      const [action] = await agentsApi.getAgentActions(run.agent_id, 1, run.id);
      const trace = action?.id === run.id ? action.tool_calls : null;
      setCalls(trace ?? null);
      setOpen(!!trace);
    } catch {
      setCalls(null);
    } finally {
      setPending(false);
    }
  }
  return <div>
    <button type="button" className="wb-link" aria-expanded={open} onClick={toggle} disabled={pending}>
      {pending ? "Loading traces…" : open ? "Hide tool traces" : "View tool traces"}
    </button>
    {calls === null && <p role="status">Unable to load traces. Try again.</p>}
    {open && calls?.map((call, index) => <div key={index} className="mt-3">
      <strong>{call.name || "Tool"}</strong>
      <pre tabIndex={0} className="text-xs max-h-60 overflow-auto whitespace-pre-wrap bg-[var(--canvas)] p-3">
        {JSON.stringify(call.result ?? call.arguments, null, 2)}
      </pre>
    </div>)}
  </div>;
}

export default function RunPage({ params }: { params: Promise<{ id: string; actionId: string }> }) {
  const { id, actionId } = use(params);
  const [run, setRun] = useState<RunDetail | null>();
  const { toast } = useToast();
  useEffect(() => {
    const request = new AbortController();
    getRun(id, actionId, request.signal)
      .then(data => { if (!request.signal.aborted) setRun(data); })
      .catch(() => { if (!request.signal.aborted) setRun(null); });
    return () => request.abort();
  }, [id, actionId]);

  return <div className="space-y-6 text-sm wrap-anywhere">
    <Link href="/agents" className="wb-link inline-flex items-center gap-2"><ArrowLeft size={16}/>All agents</Link>
    <Link href="/runs" className="wb-link ml-4">All runs</Link>
    {!run ? <p role="status">{run === null ? "Run unavailable. Check your connection or account access." : "Loading run…"}</p> : <>
      <div className="flex flex-wrap gap-4 items-center justify-between">
        <div><h1 className="wb-title">{run.name}</h1><p className="wb-muted mt-2">Saved run · {new Date(run.created_at).toLocaleString()}</p></div>
        <Link className="wb-button" href={`/agents/${id}`}>Open agent</Link>
      </div>
      <div className="grid gap-5 lg:grid-cols-[minmax(0,2fr)_minmax(17rem,1fr)]">
        <article className="wb-panel p-5 sm:p-7 space-y-6">
          <div className="flex gap-3 items-center"><RunStatus status={run.status}/>
            {run.execution_time_seconds != null && <span className="wb-muted">{run.execution_time_seconds.toFixed(1)} seconds</span>}</div>
          {run.status === "interrupted" && <InterruptedRun run={run} saved={setRun}/>}
          {run.status === "output_failed" && <p role="alert" className="rounded-lg p-3 bg-amber-50 text-amber-900 dark:bg-amber-950 dark:text-amber-200">
            Run history saved. At least one output could not be saved or linked. Check files before retrying.
          </p>}
          {run.prompt && <div><h2 className="font-semibold mb-2">Request</h2><p className="whitespace-pre-wrap leading-6">{run.prompt}</p></div>}
          <div><h2 className="font-semibold mb-2">{run.status === "completed" ? "Result" : "Outcome"}</h2>
            <p className="whitespace-pre-wrap leading-6">{run.final_output || "No response recorded."}</p></div>
          {run.final_output && <button type="button" className="wb-link" onClick={async () => {
            try {
              await navigator.clipboard.writeText(run.final_output);
              toast.success("Result copied");
            } catch {
              toast.error("Could not copy the result.");
            }
          }}>Copy result</button>}
          {!!run.steps?.length && <Traces key={run.id} run={run}/>}
          {!!run.work_sources?.length && <section>
            <h2 className="font-semibold mb-2">Connected sources</h2>
            {run.work_sources.map(({ provider, citation, url }) =>
              <a key={citation} className="wb-link block py-1" href={url} target="_blank" rel="noopener noreferrer">
                {citation} · Open in {workNames[provider]} ↗
              </a>)}
            <p className="wb-muted text-xs mt-2">Items may have changed since this run. Provider access is required.</p>
          </section>}
          {!!run.github_sources?.length && <section>
            <h2 className="font-semibold mb-2">GitHub issues and pull requests</h2>
            {run.github_sources.map(({ repository, number, kind, updated }) =>
              <a key={`${repository}/${number}/${updated}`} target="_blank" rel="noopener noreferrer"
                className="wb-link block py-1" href={`https://github.com/${repository}/${kind === "pull" ? "pull" : "issues"}/${number}`}>
                {repository}#{number} · {kind === "pull" ? "Pull request" : "Issue"} ↗
                <span className="wb-muted text-xs block">Updated {new Date(updated).toLocaleString()}</span>
              </a>)}
            <p className="wb-muted text-xs mt-2">Links open current items. The digest includes metadata even when descriptions are disabled.</p>
          </section>}
          {!!run.calendar_sources?.length && <section>
            <h2 className="font-semibold mb-2">Google Calendar events</h2>
            {run.calendar_sources.map(({ citation, eid }) => <a key={citation + eid} target="_blank" rel="noopener noreferrer"
              className="wb-link block py-1" href={`https://calendar.google.com/calendar/event?eid=${encodeURIComponent(eid)}`}>
              {citation} · Open event ↗
            </a>)}
            <p className="wb-muted text-xs">Links open current events using your signed-in Google account.</p>
          </section>}
          {!!run.notion_sources?.length && <section>
            <h2 className="font-semibold mb-2">Notion pages read during this run</h2>
            {run.notion_sources.map((source, index) => <a key={index} target="_blank" rel="noopener noreferrer"
              className="wb-link block py-1" href={`https://www.notion.so/${source.page_id}#${source.block_id}`}>
              {source.title} · Lines {source.line_start}–{source.line_end} ↗
              <span className="block wb-muted text-xs">Last edited {new Date(source.edited).toLocaleString()}</span>
            </a>)}
            <p className="wb-muted text-xs">Lines refer to extracted text. Links open the current page at the first block read.</p>
          </section>}
          {!!run.drive_sources?.length && <section>
            <h2 className="font-semibold mb-2">Drive sources read during this run</h2>
            {run.drive_sources.map((source, index) => <a key={index} target="_blank" rel="noopener noreferrer"
              className="wb-link block py-1" href={`https://drive.google.com/open?id=${encodeURIComponent(source.file_id)}`}>
              {source.title} · Version {source.version} · Lines {source.line_start}–{source.line_end} ↗
            </a>)}
            <p className="wb-muted text-xs">Lines refer to extracted text. Drive opens the current version, which may have changed.</p>
          </section>}
          {!!run.gmail_threads?.length && <section>
            <h2 className="font-semibold mb-2">Gmail threads read during this run</h2>
            {run.gmail_threads.map(thread => <a key={thread} target="_blank" rel="noopener noreferrer"
              className="wb-link block py-1" href={`https://mail.google.com/mail/u/0/#all/${thread}`}>
              Open thread {thread} in Gmail ↗
            </a>)}
            <p className="wb-muted text-xs">Use the connected Google account. Gmail shows the full conversation.</p>
          </section>}
          {!!run.document_sources?.length && <DocumentSources sources={run.document_sources}/>}
          {!!run.sources?.length && <NoteSources sources={run.sources}/>}
          {!["completed", "output_failed", "interrupted"].includes(run.status) && <p className="wb-muted">Check the provider, model and tool settings before retrying. Review any files already created.</p>}
        </article>
        <aside className="space-y-4">
          <RunFacts context={run.run_context}/>
          <section className="wb-panel p-5 space-y-3"><h2 className="font-semibold flex items-center gap-2"><FileText size={16}/>Outputs ({run.outputs.length})</h2>
            {!run.outputs.length && <p className="wb-muted">No linked files.</p>}
            {run.outputs.map(file => <button className="wb-link flex gap-2 items-center text-left" key={file.id}
              onClick={() => outputsApi.downloadOutput(file.id, file.title, file.output_type).catch(() => toast.error("Unable to download file."))}>
              <Download className="shrink-0" size={15}/>{file.title}</button>)}
          </section>
          <section className="wb-panel p-5 space-y-3 wrap-anywhere" aria-label="Run timeline">
            <h2 className="font-semibold flex items-center gap-2"><Wrench size={16}/>Run timeline</h2>
            <ol className="border-l border-[var(--line)] ml-1 space-y-4 pl-4 text-xs">
              {run.run_context?.scheduled_for && <li>Scheduled for {new Date(run.run_context.scheduled_for).toLocaleString()}</li>}
              {run.status === "interrupted" ? <li className="wb-muted">Tool history unavailable</li> :
                <li className="wb-muted">Tool calls ({run.tool_calls_count})</li>}
              {run.steps?.map((step, index) => <li key={index} className="relative">
                <span aria-hidden className="absolute -left-[1.3rem] top-1 size-2 rounded-full bg-[var(--accent)]"/>
                <code>{index + 1}. {step.name}</code>
                <p className="wb-muted mt-1">{step.status === "success" ? "Succeeded" : step.status === "failed" ? "Failed" : "Outcome unavailable"}
                  {step.duration_ms != null && ` · ${step.duration_ms} ms`}</p>
              </li>)}
              <li><RunStatus status={run.status}/><p className="mt-1 wb-muted">Saved {new Date(run.created_at).toLocaleString()}</p></li>
              {run.reviewed_at && <li>Reviewed {new Date(run.reviewed_at).toLocaleString()}</li>}
            </ol>
            <p className="wb-muted text-xs">Execution ID</p><code className="text-xs">{run.execution_id || "Unavailable"}</code>
          </section>
        </aside>
      </div>
    </>}
  </div>;
}
