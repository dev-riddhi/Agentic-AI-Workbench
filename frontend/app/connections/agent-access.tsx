import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { isAxiosError } from "axios";
import { CircleCheck, CircleAlert, Activity } from "lucide-react";
import { connections, type AccessCheck, type Catalog, type Grant } from "@/lib/api/connections";
import { formatDateTime } from "@/lib/utils/date";

type Agent = Catalog["agents"][number];

export function schedule(agent: Pick<Agent, "next_run_at">) {
  return agent.next_run_at ? "Next run " + formatDateTime(agent.next_run_at) : "No upcoming run";
}

const guidance = {
  ok: "Selection available. Checked metadata only.",
  limited: "Scan incomplete. Try a smaller notes folder.",
  folder: "Folder unavailable. Check host approval and the folder location.",
  setup: "Check the host configuration and credential key before reconnecting.",
  reauthorize: "Authorization failed. Check consent and reconnect the account.",
  retry: "Couldn’t verify access. Wait a moment and check again.",
  denied: "Provider denied the request. Review permissions or try again later.",
  offline: "Access paused. This host is in local-only mode.",
  testing: "Access paused. Switch off Gemini testing to check this selection.",
  tools: "Access paused. Disable ordinary tools on this agent first.",
  changed: "Access changed. Refresh Connections to review the current selection.",
};

type Props = {
  agent: Agent;
  grant: Grant;
  summary: string;
  paused: boolean;
  busy: boolean;
  canEdit: boolean;
  edit: () => void;
  revoke: () => void;
};

export function AgentAccess({ agent, grant, summary, paused, busy, canEdit, edit, revoke }: Props) {
  const [result, setResult] = useState<AccessCheck | "changed" | "retry">();
  const [checking, setChecking] = useState(false);
  const pending = useRef<AbortController | null>(null);
  useEffect(() => () => pending.current?.abort(), []);

  async function check() {
    const request = new AbortController();
    pending.current = request;
    setChecking(true);
    setResult(undefined);
    try {
      const response = await connections.check(grant, request.signal);
      if (!request.signal.aborted) setResult(response);
    } catch (error) {
      if (request.signal.aborted) return;
      const status = isAxiosError(error) && error.response?.status;
      setResult(status === 404 || status === 409 ? "changed" : "retry");
    } finally {
      if (!request.signal.aborted) setChecking(false);
    }
  }

  const report = typeof result === "object" ? result : undefined;
  const state = typeof result === "string" ? result : report?.status;
  const ok = state === "ok";
  const Icon = ok ? CircleCheck : CircleAlert;
  return <div className="space-y-2" role="group" aria-label={`Access for ${agent.name}`}>
    <div className="flex flex-wrap gap-3 items-center">
      <div className="flex-1 min-w-40">
        <Link href={`/agents/${agent.id}`} className="wb-link">{agent.name}</Link>
        <p className="wb-muted text-xs leading-5">{paused ? "Paused · " : ""}{summary}</p>
        <p className="wb-muted text-xs">{schedule(report ?? agent)}</p>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <button className="wb-button" disabled={busy || checking} onClick={check}>
          <Activity size={15}/>{checking ? "Checking…" : "Check access"}
        </button>
        <button className="wb-button" disabled={busy || !canEdit} onClick={edit}>Edit</button>
        <button className="wb-icon" disabled={busy} onClick={revoke}>Revoke</button>
      </div>
    </div>
    <div role="status" aria-live="polite">
      {state && <div className={`flex gap-2 items-start rounded-lg p-3 text-sm ${ok ? "bg-[var(--tint)]" : "bg-amber-500/10"}`}>
        <Icon size={16} className="shrink-0 mt-0.5"/>
        <div>
          <p>{grant.provider === "uploads" && ok ? "Selection available. Verified the saved file versions."
            : state === "missing" ? `${report?.missing} of ${grant.resources.length} unavailable. Review the selection and sharing permissions.` : guidance[state]}</p>
          {report && <p className="text-xs wb-muted mt-1">Checked {formatDateTime(report.checked_at)}</p>}
        </div>
      </div>}
    </div>
  </div>;
}
