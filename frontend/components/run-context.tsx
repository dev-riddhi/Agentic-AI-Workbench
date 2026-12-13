import { Activity } from "lucide-react";
import type { RunContext } from "@/lib/api/types";

const providers = { "llama.cpp": "llama.cpp", gemini: "Google Gemini", custom: "Custom caller" };
const triggers = { manual: "Manual", schedule: "Recurring schedule", onetime: "One-time schedule" };

function modelLabel(context: RunContext) {
  return context.models.join(" → ") || "No model confirmed";
}

export function RunSummary({ context }: { context?: RunContext | null }) {
  return <p className="wb-muted text-xs wrap-anywhere">
    {context ? [triggers[context.trigger], providers[context.provider], modelLabel(context)].join(" · ")
      : "Unknown execution details for this earlier run."}
  </p>;
}

export function RunFacts({ context }: { context: RunContext | null }) {
  return <section className="wb-panel p-5 space-y-4" aria-label="Execution details">
    <h2 className="font-semibold flex items-center gap-2"><Activity size={16}/>Execution details</h2>
    {!context ? <RunSummary/> : <>
      <dl className="space-y-3">
        <div><dt className="wb-muted text-xs">Provider</dt><dd>{providers[context.provider]}</dd></div>
        <div><dt className="wb-muted text-xs">{context.models.length > 1 ? "Models in response order" : "Responding model"}</dt>
          <dd className="font-medium">{modelLabel(context)}</dd>
          {context.requested_model && (context.models.length !== 1 || context.models[0] !== context.requested_model) &&
            <dd className="wb-muted text-xs mt-1">Requested · {context.requested_model}</dd>}
        </div>
        <div><dt className="wb-muted text-xs">Trigger</dt><dd>{triggers[context.trigger]}</dd>
          {context.scheduled_for && <dd className="wb-muted text-xs mt-1">Due {new Date(context.scheduled_for).toLocaleString(undefined, { timeZoneName: "short" })}</dd>}
        </div>
      </dl>
      <details className="border-t border-[var(--line)] pt-3 text-xs">
        <summary className="cursor-pointer wb-link">Instruction revision · {context.instruction_revision.slice(0, 12)}</summary>
        <p className="wb-muted mt-2">Compare this SHA-256 fingerprint across runs to check whether the agent instructions changed.</p>
        <code className="mt-2 block break-all">{context.instruction_revision}</code>
      </details>
    </>}
  </section>;
}
