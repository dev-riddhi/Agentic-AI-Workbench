"use client";

import Link from "next/link";
import { useEffect, useState, type Dispatch, type SetStateAction } from "react";
import { agentsApi } from "@/lib/api/agents";
import { RunStatus } from "@/components/run-status";

type Check = {
  id: string;
  status: string;
  actionId?: string;
};

export function pendingExecution(agentId: string, executionId?: string | null) {
  // Per tab, store only the server-issued ID. Storage may be disabled.
  const key = `workbench:execution:${agentId}`;
  try {
    if (executionId === undefined) return sessionStorage.getItem(key);
    if (executionId === null) sessionStorage.removeItem(key);
    else sessionStorage.setItem(key, executionId);
  } catch { /* In-memory tracking still works. */ }
  return null;
}

export function useExecutionCheck(agentId: string, reload: Dispatch<SetStateAction<number>>) {
  const [check, setCheck] = useState<Check | null>(null);
  const watching = check && !check.actionId && check.status !== "unknown" ? check.id : null;

  useEffect(() => {
    if (!watching) return;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    let failures = 0;
    async function poll(id: string) {
      try {
        const result = await agentsApi.getExecution(agentId, id, controller.signal);
        if (controller.signal.aborted) return;
        if (result.execution_id !== id) throw new Error("Unexpected run ID");
        if (result.action_id) {
          pendingExecution(agentId, null);
          setCheck({ id, status: result.status, actionId: result.action_id });
          reload(n => n + 1);
          return;
        }
        failures = 0;
        setCheck({ id, status: result.status });
      } catch {
        if (controller.signal.aborted) return;
        if (++failures >= 3) {
          setCheck({ id, status: "unknown" });
          return;
        }
      }
      timer = setTimeout(() => poll(id), 2000);
    }
    void poll(watching);
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [agentId, watching, reload]);

  return { check, setCheck, watching };
}

export function ExecutionCheck({ agentId, check, retry }: {
  agentId: string;
  check: Check;
  retry: () => void;
}) {
  return <section aria-label="Run status" role="status" className="wb-panel flex flex-wrap items-center gap-3 p-4 text-sm">
    {check.actionId ? <>
      <strong>Saved outcome</strong>
      <RunStatus status={check.status}/>
      <Link className="wb-link ml-auto" href={`/agents/${agentId}/runs/${check.actionId}`}>View saved run →</Link>
    </> : check.status === "unknown" ? <>
      <span>Outcome unconfirmed. Check history and Outputs before running again.</span>
      <button type="button" className="wb-button" onClick={retry}>Check again</button>
    </> : <span>{check.status === "cancelling" ? "Stopping. Waiting for the worker to finish."
      : check.status === "running" ? "Run still active. Waiting for the saved outcome."
      : "Checking the run on the server…"}</span>}
    <span className="w-full font-mono text-xs wb-muted wrap-anywhere">Execution ID · {check.id}</span>
  </section>;
}
