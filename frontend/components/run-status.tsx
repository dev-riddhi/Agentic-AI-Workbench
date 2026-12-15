import { CircleCheck, CircleDashed, CircleX, Clock3 } from "lucide-react";

import { Weave } from "./layout/brand";

function Running({ size }: { size: number }) {
  return <svg className="loom-working" width={size} height={size} viewBox="0 0 64 64" aria-hidden="true">
    <Weave ink="currentColor" thread="currentColor"/>
  </svg>;
}

export function RunStatus({ status }: { status?: string }) {
  const state = status?.toLowerCase();
  const [Icon, title, color] = state === "completed"
    ? [CircleCheck, "Completed", "text-emerald-800 bg-emerald-50 dark:bg-emerald-400/10 dark:text-emerald-300"] as const
    : state === "running"
      ? [Running, "Running", "text-blue-700 bg-blue-50 dark:bg-blue-400/10 dark:text-blue-300"] as const
      : !state || state === "cancelled"
        ? [CircleDashed, state ? "Cancelled" : "No runs", "wb-muted bg-zinc-100 dark:bg-zinc-800"] as const
        : state === "interrupted" || state === "timed_out" || state === "tool_limit"
          ? [Clock3, state === "interrupted" ? "Interrupted" : state === "timed_out" ? "Timed out" : "Tool limit", "text-amber-800 bg-amber-50 dark:bg-amber-400/10 dark:text-amber-300"] as const
          : [CircleX, state === "output_failed" ? "Output save failed" : state === "failed" ? "Failed" : status, "text-rose-700 bg-rose-50 dark:bg-rose-400/10 dark:text-rose-300"] as const;
  return <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ${color}`}><Icon size={13}/>{title}</span>;
}
