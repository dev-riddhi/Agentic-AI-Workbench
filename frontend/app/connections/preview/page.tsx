"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import {
  ArrowLeft, CalendarDays, CircleAlert, CircleCheck, CircleDot, CloudOff,
  Cpu, GitPullRequest, LoaderCircle, Play, Sunrise, CalendarCheck,
} from "lucide-react";
import { accountError } from "@/lib/api/account";
import { examples, evaluate, type Sample, type Scenario, type Evaluation } from "@/lib/api/briefing-preview";

const scenarios = {
  complete: { label: "Full morning", icon: Sunrise, note: "Two meetings and two repository updates" },
  outage: { label: "GitHub outage", icon: CloudOff, note: "Meetings available, repository unavailable" },
  empty: { label: "Empty day", icon: CalendarCheck, note: "Both sources checked, no items found" },
};

function Report({ sample }: { sample: Sample }) {
  const [day] = sample.agenda.calendars;
  const { digest } = sample;
  const date = new Date(day.date).toLocaleDateString("en-GB", {
    weekday: "long", day: "numeric", month: "long", year: "numeric", timeZone: "UTC",
  });
  return <article className="wb-panel min-w-0 overflow-hidden" aria-label="Sample report">
    <div className="p-5 sm:p-6 bg-[var(--tint)] flex gap-4 items-center">
      <Sunrise className="text-[var(--accent)] shrink-0" size={30}/>
      <div>
        <h2 className="font-semibold text-lg">{date}</h2>
        <p className="text-sm mt-1">{scenarios[sample.scenario].note}</p>
      </div>
    </div>
    <section className="p-5 sm:p-6 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="flex gap-2 items-center font-semibold"><CalendarDays size={17}/>Calendar</h3>
        <span className="wb-muted text-xs">{day.zone} · Today</span>
      </div>
      {day.events.length === 0 && <p className="wb-muted">No events scheduled today.</p>}
      {day.events.map(event => <div key={event.citation} className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
        <span className="text-xs font-medium tabular-nums">{event.start.slice(11, 16)} – {event.end.slice(11, 16)}</span>
        <div className="flex-1 min-w-36 border-l-2 border-[var(--accent)] pl-3">
          <div className="flex gap-2 flex-wrap items-center">
            <p className="font-medium">{event.title}</p>
            {event.status === "tentative" && <span className="text-xs rounded-md px-2 py-0.5 bg-amber-500/10 text-amber-800 dark:text-amber-300">Tentative</span>}
          </div>
          <p className="wb-muted text-xs mt-1 font-mono">{event.citation}</p>
        </div>
      </div>)}
    </section>
    <section className="border-t border-[var(--line)] p-5 sm:p-6 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="flex items-center gap-2 font-semibold"><GitPullRequest size={17}/>GitHub</h3>
        <span className="wb-muted text-xs">Last 24 hours</span>
      </div>
      {!digest.success ? <p className="flex gap-2 p-3 bg-amber-500/10 text-amber-800 dark:text-amber-300 rounded-lg">
        <CloudOff size={17} className="shrink-0 mt-0.5"/>{digest.error}
      </p> : digest.items.length === 0 ? <p className="wb-muted">No updates in the last 24 hours.</p>
        : digest.items.map(item => {
          const Icon = item.kind === "pull" ? GitPullRequest : CircleDot;
          return <div key={item.number} className="flex items-start gap-3">
            <Icon size={16} className="mt-0.5 shrink-0 text-[var(--accent)]"/>
            <div>
              <p className="font-medium">{item.title}</p>
              <p className="text-xs wb-muted mt-1">
                <span className="font-mono">{digest.repository}{"#"}{item.number}</span>
                {item.kind === "pull" ? ` · Pull request · ${item.requested_reviews} review requested` : " · Open issue"}
              </p>
            </div>
          </div>;
        })}
    </section>
    <p className="wb-muted text-xs leading-5 border-t border-[var(--line)] px-5 sm:px-6 py-4">{sample.coverage}</p>
  </article>;
}

function Result({ result }: { result: Evaluation }) {
  const passed = result.checks.filter(check => check.passed).length;
  return <div className="space-y-4">
    <div className="bg-[var(--canvas)] rounded-xl p-4">
      <h3 className="font-semibold text-xs mb-2">{result.model}</h3>
      <p className="whitespace-pre-wrap leading-6">{result.answer || "No final answer within four turns."}</p>
    </div>
    <h3 className="font-semibold" role="status">{passed} of {result.checks.length} checks passed</h3>
    {result.checks.map(check => {
      const Icon = check.passed ? CircleCheck : CircleAlert;
      return <div key={check.label} className="flex gap-2">
        <Icon size={16} className={`shrink-0 mt-0.5 ${check.passed ? "text-[var(--accent)]" : "text-amber-600 dark:text-amber-300"}`}/>
        <div><h4 className="font-medium">{check.label} · {check.passed ? "Passed" : "Review"}</h4>
          <p className="text-xs wb-muted leading-5">{check.detail}</p></div>
      </div>;
    })}
    <p className="text-xs wb-muted">These checks use tool calls and exact text. Review the answer for meaning and accuracy.</p>
  </div>;
}

type Outcome = { result?: Evaluation; error?: string };

export default function BriefingPreview() {
  const [samples, setSamples] = useState<Sample[] | null>();
  const [scenario, setScenario] = useState<Scenario>("complete");
  const [outcomes, setOutcomes] = useState<Partial<Record<Scenario, Outcome>>>({});
  const [running, setRunning] = useState<Scenario>();
  const active = useRef<AbortController | null>(null);
  useEffect(() => {
    const request = new AbortController();
    examples(request.signal)
      .then(data => { if (!request.signal.aborted) setSamples(data); })
      .catch(() => { if (!request.signal.aborted) setSamples(null); });
    return () => {
      request.abort();
      active.current?.abort();
    };
  }, []);

  async function run() {
    if (active.current) return;
    const request = new AbortController();
    active.current = request;
    setRunning(scenario);
    setOutcomes(old => ({ ...old, [scenario]: undefined }));
    try {
      const result = await evaluate(scenario, request.signal);
      if (!request.signal.aborted) setOutcomes(old => ({ ...old, [scenario]: { result } }));
    } catch (error) {
      if (!request.signal.aborted) setOutcomes(old => ({ ...old, [scenario]: { error: accountError(error) } }));
    } finally {
      if (!request.signal.aborted) setRunning(undefined);
      active.current = null;
    }
  }

  const sample = samples?.find(s => s.scenario === scenario);
  const outcome = outcomes[scenario];
  return <div className="mx-auto max-w-6xl space-y-6 text-sm wrap-anywhere">
    <Link className="wb-link inline-flex items-center gap-2" href="/connections"><ArrowLeft size={15}/>Connections</Link>
    <div>
      <div className="flex items-center gap-3 flex-wrap">
        <h1 className="wb-title">Morning briefing preview</h1>
        <span className="rounded-full bg-[var(--tint)] text-[var(--accent)] text-xs font-semibold px-3 py-1">Sample data</span>
      </div>
      <p className="wb-muted mt-2 leading-6">Compare three example reports without connecting accounts, granting access or scheduling an agent.</p>
    </div>
    {!sample ? <p role="status">{samples === undefined ? "Loading examples…" : "Examples unavailable. Refresh to try again."}</p> : <>
      <div role="group" aria-label="Scenario" className="flex flex-wrap gap-2">
        {samples?.map(({ scenario: key }) => {
          const { label, icon: Icon } = scenarios[key];
          return <button key={key} aria-pressed={scenario === key} onClick={() => setScenario(key)}
            className="wb-button aria-pressed:bg-[var(--tint)]! aria-pressed:border-[var(--accent)]! aria-pressed:text-[var(--accent)]">
            <Icon size={16}/>{label}
          </button>;
        })}
      </div>
      <div className="grid gap-5 items-start lg:grid-cols-[minmax(0,1.25fr)_minmax(20rem,1fr)]">
        <Report sample={sample}/>
        <aside className="wb-panel min-w-0 p-5 sm:p-6 space-y-4">
          <h2 className="font-semibold text-base flex gap-2 items-center"><Cpu size={18}/>Test your local model</h2>
          <p className="wb-muted leading-6">Ask the running llama.cpp model to write this briefing using simulated tools. Results stay on this page.</p>
          <button className="wb-button wb-primary" disabled={!!running} onClick={run}>
            {running ? <LoaderCircle size={16} className="animate-spin"/> : <Play size={16}/>}
            {running ? `Testing ${scenarios[running].label}…` : outcome?.result ? "Run again" : "Evaluate model"}
          </button>
          {outcome?.error && <div role="alert" className="space-y-2 rounded-lg p-3 bg-amber-500/10">
            <p>{outcome.error}</p><Link href="/runtime" className="wb-link">Open Runtime</Link>
          </div>}
          {outcome?.result ? <Result result={outcome.result}/> : <div className="border-t border-[var(--line)] pt-4 space-y-3">
            <h3 className="wb-kicker">What to check</h3>
            <ul className="space-y-2 list-disc pl-4 wb-muted leading-6">
              <li>Did the model check both sources?</li>
              <li>{scenario === "empty" ? "Did it avoid inventing citations?" : "Do the references match the sample?"}</li>
              <li>{scenario === "outage" ? "Did it flag GitHub as unavailable?" : scenario === "empty"
                ? "Did it report no events and no updates?" : "Did it preserve the tentative meeting?"}</li>
            </ul>
            <p className="wb-muted text-xs">Up to four model turns. No run history or output files.</p>
          </div>}
        </aside>
      </div>
    </>}
  </div>;
}
