"use client";

import { useEffect, useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { apiClient } from "@/lib/api/client";

interface Page {
  total: number;
}

export function usePage<T extends Page>(path: string | null, filters: Record<string, string>, revision = 0) {
  const query = new URLSearchParams(filters).toString();
  const scope = path + "?" + query;
  const [position, setPosition] = useState({ scope, page: 0 });
  if (position.scope !== scope) setPosition({ scope, page: 0 });
  const page = position.page;
  const limit = 15;
  const [attempt, setAttempt] = useState(0);
  const key = JSON.stringify([scope, page, attempt, revision]);
  const [response, setResponse] = useState<{ key: string; data?: T }>();
  const data = response?.key === key ? response.data : undefined;
  const pending = !!path && response?.key !== key;
  const failed = !!path && !pending && !data;

  useEffect(() => {
    if (!path) return;
    const request = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const result = await apiClient.get<T>(scope, {
          params: { limit, skip: page * limit }, signal: request.signal, timeout: 15000,
        });
        if (request.signal.aborted) return;
        if (page && page * limit >= result.data.total) {
          setPosition({ scope, page: Math.max(0, Math.ceil(result.data.total / limit) - 1) });
          return;
        }
        setResponse({ key, data: result.data });
      } catch {
        if (!request.signal.aborted) setResponse({ key });
      }
    }, 180);
    return () => { clearTimeout(timer); request.abort(); };
  }, [key, scope, path, page]);

  const retry = () => setAttempt(n => n + 1);
  const pager = <div className="flex items-center flex-wrap justify-between gap-3 text-sm p-4">
    <span role="status" aria-atomic="true" className="wb-muted">
      {pending ? "Loading…" : failed ? "Could not load results." : data &&
        (data.total ? `${page * limit + 1}–${Math.min((page + 1) * limit, data.total)} of ${data.total}` : "No results")}
    </span>
    {failed ? <button type="button" className="wb-button" onClick={retry}>Try again</button> :
      <div className="flex gap-2">
        <button type="button" className="wb-icon" aria-label="Previous page" aria-disabled={!page || pending}
          onClick={() => page && !pending && setPosition({ scope, page: page - 1 })}><ChevronLeft size={18}/></button>
        <button type="button" className="wb-icon" aria-label="Next page" aria-disabled={!data || (page + 1) * limit >= data.total}
          onClick={() => data && (page + 1) * limit < data.total && setPosition({ scope, page: page + 1 })}><ChevronRight size={18}/></button>
      </div>}
  </div>;
  return { data, pending, failed, retry, pager };
}
