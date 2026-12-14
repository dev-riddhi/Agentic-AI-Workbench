import Link from "next/link";
import { isAxiosError } from "axios";
import { useEffect, useState } from "react";
import { CalendarDays, Check, Download, Inbox as Tray, Mail, X } from "lucide-react";
import { useToast } from "@/context/toast-context";
import { automation, type Review, type Queue } from "@/lib/api/automation";
import { accountError } from "@/lib/api/account";
import { formatDateTime as date } from "@/lib/utils/date";

const labels = {
  approved: "Draft approved", applied: "Title updated", observed: "Title matches on recheck",
  uncertain: "Outcome unknown", sending: "Update in progress", rejected: "Rejected",
  pending: "Needs approval", expired: "Expired", superseded: "Workflow revised", stale: "Event changed",
};

function RequestCard({ item }: { item: Review }) {
  const { toast, confirm } = useToast();
  const [row, setRow] = useState(item);
  const [busy, setBusy] = useState(false);
  const mail = row.kind === "draft";
  const pending = row.status === "pending";
  const Icon = mail ? Mail : CalendarDays;

  async function act(action: "approve" | "reject" | "check" | "download") {
    if (action === "approve" && row.kind === "calendar" && !await confirm({
      title: "Update this Google Calendar event?",
      message: `${row.payload.account} · ${date(row.payload.start)}. Change “${row.payload.before}” to “${row.payload.title}”. This changes the live event.`,
      confirmText: "Update event",
    })) return;
    setBusy(true);
    try {
      if (action === "download") return await automation.download(row);
      const result = action === "check" ? await automation.check(row) : await automation.decide(row, action);
      setRow(result);
    } catch (err) {
      if (action === "approve" && row.kind === "calendar" &&
          !(isAxiosError(err) && [403, 404, 409].includes(err.response?.status ?? 0))) {
        toast.warning("Update unconfirmed. Check History and the calendar before taking further action.");
      } else toast.error(accountError(err));
    } finally {
      setBusy(false);
    }
  }

  return <article className="wb-panel divide-y divide-[var(--line)] min-w-0">
    <div className="p-5 sm:p-6 space-y-4">
      <div className="flex flex-wrap gap-3 items-center">
        <span className="rounded-xl p-3 text-[var(--accent)] bg-[var(--tint)]"><Icon size={21}/></span>
        <div className="flex-1 min-w-36">
          <h2 className="font-semibold text-base">{mail ? "Local email draft" : "Google Calendar title"}</h2>
          <p className="wb-muted text-xs mt-1">{pending ? "Expires " + date(row.expires_at) : "Created " + date(row.created_at)}</p>
        </div>
        <span role="status" className="bg-[var(--tint)] text-[var(--accent)] text-xs rounded-full px-3 py-1.5 font-medium">{labels[row.status]}</span>
      </div>
      {row.kind === "draft" ? <>
        <Link className="wb-link block" href={`/agents/${row.agent_id}/runs/${row.payload.run}`}>
          {row.payload.agent} · Workflow v{row.payload.version} · View run
        </Link>
        <div className="border border-[var(--line)] rounded-xl divide-y divide-[var(--line)]">
          <p className="px-4 py-3"><span className="inline-block wb-muted w-16">To</span>{row.payload.recipient}</p>
          <p className="px-4 py-3 whitespace-pre-wrap"><span className="inline-block wb-muted w-16">Subject</span>{row.payload.subject}</p>
          <div className="p-4 whitespace-pre-wrap leading-6" dir="auto">{row.payload.body}</div>
        </div>
        <p className="wb-muted text-xs">Approval unlocks a local .eml file. Workbench never sends email.</p>
      </> : <>
        <p>{row.payload.account} · Primary calendar</p>
        <p className="wb-muted">{date(row.payload.start)} – {date(row.payload.end)} · No guests</p>
        <div className="grid sm:grid-cols-2 gap-3">
          <div className="rounded-xl border border-[var(--line)] p-4"><p className="wb-kicker mb-2">Previous title</p>
            <p className="whitespace-pre-wrap">{row.payload.before}</p></div>
          <div className="rounded-xl bg-[var(--tint)] p-4"><p className="wb-kicker mb-2">New title</p>
            <p className="whitespace-pre-wrap font-medium">{row.payload.title}</p></div>
        </div>
        <p className="wb-muted text-xs">Event {row.payload.event} · Revision {row.payload.etag}</p>
        {row.status === "uncertain" && <p role="alert">Check the calendar before making another change. A recheck only reads the current title.</p>}
        {row.status === "observed" && <p>The current title matches. The original response was lost.</p>}
        {row.status === "stale" && <p>Google rejected the change. Review the latest event before trying again.</p>}
      </>}
      {!pending && <p className="wb-muted text-xs">Request {row.id}{row.decided_at && " · Decision " + date(row.decided_at)}
        {row.receipt && " · Provider revision " + row.receipt}</p>}
    </div>
    {(pending || row.status === "approved" || row.status === "uncertain") &&
      <div className="flex flex-wrap gap-2 p-4 sm:px-6">
        {pending && <>
          <button className="wb-button wb-primary" disabled={busy} onClick={() => act("approve")}><Check size={15}/>
            {mail ? "Approve draft" : "Review live update"}</button>
          <button className="wb-button" disabled={busy} onClick={() => act("reject")}><X size={15}/>Reject</button>
        </>}
        {row.status === "approved" && <button className="wb-button" disabled={busy} onClick={() => act("download")}>
          <Download size={15}/>Download draft</button>}
        {row.status === "uncertain" && <button className="wb-button" disabled={busy} onClick={() => act("check")}>Check current title</button>}
      </div>}
  </article>;
}

function Results({ history, skip, move, draft }: {
  history: boolean; skip: number; move: (value: number) => void; draft: () => void;
}) {
  const [data, setData] = useState<Queue | null>();
  useEffect(() => {
    const request = new AbortController();
    automation.queue(history, skip, request.signal)
      .then(result => { if (!request.signal.aborted) setData(result); })
      .catch(() => { if (!request.signal.aborted) setData(null); });
    return () => request.abort();
  }, [history, skip]);

  if (!data) return <p role="status">{data === null ? "Could not load requests. Refresh to try again." : "Loading requests…"}</p>;
  return <div className="space-y-4">
    {data.items.map(item => <RequestCard key={item.id} item={item}/>)}
    {!data.items.length && <div className="wb-panel text-center py-12 px-4 space-y-3">
      <Tray className="mx-auto text-[var(--accent)]" size={30}/>
      <h2 className="font-semibold text-base">{history ? "No decisions yet" : "No requests waiting"}</h2>
      {!history && <button className="wb-button" onClick={draft}>Prepare an email draft</button>}
    </div>}
    {(skip > 0 || data.more) && <div className="flex gap-3">
      <button className="wb-button" disabled={!skip} onClick={() => move(skip - 10)}>Previous</button>
      <button className="wb-button" disabled={!data.more} onClick={() => move(skip + 10)}>Next</button>
    </div>}
  </div>;
}

export function Inbox({ history, draft }: { history: boolean; draft: () => void }) {
  const [skip, setSkip] = useState(0);
  return <Results key={skip} history={history} skip={skip} move={setSkip} draft={draft}/>;
}
