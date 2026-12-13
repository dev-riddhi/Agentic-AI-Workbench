"use client";

import { useState } from "react";
import Link from "next/link";
import { CircleAlert, CircleCheck } from "lucide-react";
import { useToast } from "@/context/toast-context";
import { reviewRun, type RunDetail } from "@/lib/api/dashboard";

export function InterruptedRun({ run, saved }: { run: RunDetail; saved: (next: RunDetail) => void }) {
  const { confirm, toast } = useToast();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function review() {
    if (!await confirm({
      title: "Mark this interruption reviewed?",
      message: "Confirm you checked for files and other effects. After the last review, manual runs are enabled and later scheduled work may start on the next check. This run will stay interrupted.",
      confirmText: "Confirm review",
    })) return;
    setBusy(true);
    setError("");
    try {
      saved(await reviewRun(run));
      toast.success("Review recorded");
    } catch {
      setError("Could not confirm this review. Refresh the page to check its status.");
    } finally {
      setBusy(false);
    }
  }

  if (run.reviewed_at) return <section className="rounded-xl bg-[var(--tint)] p-4 space-y-2" role="status">
    <h2 className="flex items-center gap-2 font-semibold"><CircleCheck size={17}/>Review recorded · {new Date(run.reviewed_at).toLocaleString()}</h2>
    <p>This run was not repeated. Check <Link className="wb-link" href="/agents">Agents</Link> for other holds before starting a new run.</p>
  </section>;

  return <section aria-label="Review interruption" className="space-y-3 rounded-xl border border-amber-300 bg-amber-50 p-5 text-amber-950 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-100">
    <h2 className="flex gap-2 items-center font-semibold"><CircleAlert size={18}/>Agent on hold</h2>
    <p className="leading-6">Check the <Link href="/outputs" className="underline">Outputs</Link> list, the output folder and any affected services.
      A file or external change may exist even when this run has no saved result.</p>
    <p className="leading-6">{run.next_run_at
      ? `Next scheduled time · ${new Date(run.next_run_at).toLocaleString()}. Work already due can start after the last review.`
      : "No upcoming run is scheduled."} Reviewing this record never repeats the interrupted run.</p>
    {error && <p role="alert">{error}</p>}
    <button type="button" className="wb-button wb-primary" disabled={busy} onClick={review}>{busy ? "Saving…" : "Mark reviewed"}</button>
  </section>;
}
