"use client";

import { useEffect, useState } from "react";
import { isAxiosError } from "axios";
import { apiClient } from "@/lib/api/client";

interface Preview {
  occurrences: string[];
  overdue: boolean;
}

const supported = Intl as typeof Intl & { supportedValuesOf?: (key: "timeZone") => string[] };

export function SchedulePreview({ trigger, schedule, agentId }: {
  trigger: "onetime" | "schedule"; schedule: string; agentId?: string;
}) {
  const [zone, setZone] = useState(() => Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC");
  const [zones] = useState(() => Array.from(new Set(["UTC", zone, ...(supported.supportedValuesOf?.("timeZone") ??
    ["Asia/Kolkata", "America/New_York", "Europe/London", "Asia/Tokyo", "Australia/Sydney"])])));
  const key = JSON.stringify({ trigger, schedule, agent_id: agentId });
  const [response, setResponse] = useState<{ key: string; preview?: Preview; error?: string }>();
  const result = response?.key === key ? response : undefined;
  useEffect(() => {
    const request = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const { data } = await apiClient.post<Preview>("/agents/schedule-preview", JSON.parse(key), {
          signal: request.signal, timeout: 10000,
        });
        if (!request.signal.aborted) setResponse({ key, preview: data });
      } catch (error) {
        if (!request.signal.aborted) setResponse({ key, error:
          isAxiosError(error) && error.response?.status === 422 ? "Check the UTC date, time and interval. One-time runs must be in the future." :
            "Schedule preview unavailable. Check the connection." });
      }
    }, 350);
    return () => { clearTimeout(timer); request.abort(); };
  }, [key]);
  const format = new Intl.DateTimeFormat(undefined, { timeZone: zone, day: "numeric", month: "short",
    year: "numeric", hour: "numeric", minute: "2-digit", timeZoneName: "short" });
  return <div className="text-xs p-3 rounded-xl space-y-2 bg-[var(--canvas)] wrap-anywhere">
    <label className="flex flex-wrap gap-2 items-center font-medium">Preview time zone
      <select value={zone} onChange={e => setZone(e.target.value)} className="wb-input min-w-0 flex-1 basis-44 text-xs!">
        {zones.map(item => <option key={item}>{item}</option>)}
      </select>
    </label>
    <p className="wb-muted">Schedules use UTC. Local times can change with daylight saving.</p>
    <div role="status" aria-atomic="true">
      {!result ? "Checking schedule…" : result.error}
      {result?.preview?.overdue && <p>Overdue · Missed occurrences are combined into one run.</p>}
      <ol className="divide-y divide-[var(--line)]">
        {result?.preview?.occurrences.map(date => <li className="flex flex-wrap justify-between gap-1 py-2" key={date}>
          <time dateTime={date}>{format.format(new Date(date))}</time>
          {zone !== "UTC" && <span className="wb-muted">{date.slice(0, 16).replace("T", " ")} UTC</span>}
        </li>)}
      </ol>
    </div>
  </div>;
}
