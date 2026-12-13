import { useEffect, useState } from "react";
import { Check } from "lucide-react";
import { calendar } from "@/lib/api/calendar";
import { github } from "@/lib/api/github";
import type { Grant } from "@/lib/api/connections";

export type Companion = { grant: Grant; summary: string };

function useSavedNames(grant?: Grant) {
  const [names, setNames] = useState<(string | undefined)[]>();
  useEffect(() => {
    if (!grant) return;
    const request = new AbortController();
    const api = grant.provider === "calendar" ? calendar : github;
    api.list(grant.connection_id, request.signal).then(({ entries }) => {
      if (request.signal.aborted) return;
      const lookup = new Map(entries.map(item => [item.key, item.name]));
      setNames(grant.resources.map(ref => lookup.get(ref.split("/").at(-1)!)));
    }).catch(() => { if (!request.signal.aborted) setNames([]); });
    return () => request.abort();
  }, [grant]);
  return names;
}

type Props = {
  companion?: Companion;
  current: string;
  names: string[];
  choice: string;
  saving: boolean;
  save: () => void;
};

export function SaveAccess({ companion, current, names, choice, saving, save }: Props) {
  const [confirmed, setConfirmed] = useState("");
  const saved = useSavedNames(companion?.grant);
  const ready = !!saved?.length && saved.every(Boolean);
  const approved = ready && confirmed === choice;
  return <div className="space-y-4">
    {companion && <section className="bg-[var(--tint)] rounded-xl p-4 space-y-3" aria-label="Combined briefing">
      <h4 className="font-semibold">Combined briefing</h4>
      <div>
        <p className="font-medium">{companion.summary}</p>
        <p className="wb-muted text-xs mt-1">{!saved ? "Checking selection…" : ready ? saved.join(" · ")
          : "Selection unavailable. Check access or revoke it on the other tab before combining sources."}</p>
      </div>
      <div>
        <p className="font-medium">{current}</p>
        <p className="wb-muted text-xs mt-1">{names.join(" · ") || "Choose a selection above"}</p>
      </div>
      <label className="flex items-start gap-2 cursor-pointer">
        <input type="checkbox" className="size-4 shrink-0 mt-0.5 accent-teal-700" checked={approved}
          disabled={!names.length || saving || !ready} onChange={e => setConfirmed(e.target.checked ? choice : "")}/>
        Allow this agent to combine Calendar and GitHub in manual runs, scheduled runs and saved answers.
      </label>
    </section>}
    <div className="flex justify-end">
      <button className="wb-button wb-primary" disabled={!names.length || saving || (!!companion && !approved)} onClick={save}>
        <Check size={16}/>{saving ? "Saving…" : "Save access"}
      </button>
    </div>
  </div>;
}
