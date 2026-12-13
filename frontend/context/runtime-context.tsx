"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import type { RuntimeStatusResponse } from "@/lib/api/types";
import { apiClient } from "@/lib/api/client";

interface Snapshot {
  status?: RuntimeStatusResponse;
  checked?: Date;
  failed?: boolean;
}

const RuntimeContext = createContext<Snapshot & { refresh: () => void }>({ refresh: () => {} });
export const useRuntime = () => useContext(RuntimeContext);

export function RuntimeProvider({ children }: { children: React.ReactNode }) {
  const [snapshot, setSnapshot] = useState<Snapshot>({});
  const current = useRef<AbortController | null>(null);
  const refresh = useCallback(() => {
    if (document.hidden || current.current) return;
    const request = new AbortController();
    current.current = request;
    apiClient.get<RuntimeStatusResponse>("/runtime/status", { signal: request.signal, timeout: 8000 })
      .then(({ data }) => {
        if (!request.signal.aborted) setSnapshot({ status: data, checked: new Date() });
      })
      .catch(() => {
        if (!request.signal.aborted) setSnapshot(previous => ({ failed: true, checked: previous.checked }));
      })
      .finally(() => { if (current.current === request) current.current = null; });
  }, []);

  useEffect(() => {
    void refresh();
    const interval = window.setInterval(refresh, 15000);
    document.addEventListener("visibilitychange", refresh);
    window.addEventListener("workbench:refresh", refresh);
    return () => {
      current.current?.abort();
      current.current = null;
      clearInterval(interval);
      document.removeEventListener("visibilitychange", refresh);
      window.removeEventListener("workbench:refresh", refresh);
    };
  }, [refresh]);
  return <RuntimeContext.Provider value={{ ...snapshot, refresh }}>{children}</RuntimeContext.Provider>;
}
