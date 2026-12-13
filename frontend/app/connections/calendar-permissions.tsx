import { useState } from "react";
import { useToast } from "@/context/toast-context";
import { accountError } from "@/lib/api/account";
import { calendar, type CalendarList } from "@/lib/api/calendar";
import type { Catalog, Grant } from "@/lib/api/connections";
import { SaveAccess, type Companion } from "./save-access";
import { schedule } from "./agent-access";

function selection(grant?: Grant) {
  const [days, mode] = grant?.resources[0]?.split("/") ?? ["1", "times"];
  return {
    days: Number(days), titles: mode === "titles",
    keys: grant?.resources.map(ref => ref.split("/")[2]) ?? [],
  };
}

export function calendarSummary(grant: Grant) {
  return summary(selection(grant));
}

function summary({ days, titles, keys }: ReturnType<typeof selection>) {
  const window = days === 1 ? "Today" : `${days} days`;
  return `${keys.length} selected · ${window} · ${titles ? "Times and titles" : "Times only"}`;
}

export function CalendarPermissions({ id, agent, grant, list, reload, companion }: {
  companion?: Companion;
  id: string; agent: Catalog["agents"][number]; grant?: Grant; list: CalendarList; reload: () => void;
}) {
  const { toast } = useToast();
  const [choice, setChoice] = useState(() => selection(grant));
  const [saving, setSaving] = useState(false);
  const keys = choice.keys.filter(key => list.entries.some(item => item.key === key));

  async function save() {
    setSaving(true);
    try {
      await calendar.save(id, agent.id, keys, choice.days, choice.titles, grant?.version, companion?.grant.version);
      toast.success(`Calendar access saved for ${agent.name}`);
      reload();
    } catch (error) {
      toast.error(accountError(error));
      setSaving(false);
    }
  }

  return <>
    <p className="wb-muted text-xs">{schedule(agent)} · Applies to manual and scheduled runs.</p>
    <fieldset>
      <legend className="font-medium w-full mb-2">Calendars
        <span className="float-right wb-muted font-normal text-xs">{keys.length} of 3 selected</span>
      </legend>
      <div className="rounded-xl border border-[var(--line)] overflow-auto max-h-64">
        {!list.entries.length && <p className="wb-muted p-4">No visible calendars with event access.</p>}
        {list.entries.map(item => {
          const index = keys.indexOf(item.key);
          return <label key={item.key} className="flex gap-3 items-center cursor-pointer p-3 border-b last:border-b-0 border-[var(--line)] has-checked:bg-[var(--tint)]">
            <input type="checkbox" className="size-4 shrink-0 accent-teal-700" checked={index >= 0}
              disabled={index < 0 && keys.length >= 3}
              onChange={() => setChoice({ ...choice, keys: index < 0 ? [...choice.keys, item.key] : choice.keys.filter(key => key !== item.key) })}/>
            <span className="flex-1 min-w-0 wrap-anywhere">{item.name}
              <span className="block wb-muted text-xs mt-1">{item.zone}</span>
            </span>
            {index >= 0 && <span className="text-xs font-semibold text-[var(--accent)]">C{index + 1}</span>}
          </label>;
        })}
      </div>
      {list.limited && <p className="wb-muted mt-2">Only the first 200 calendars were checked.</p>}
      {choice.keys.length !== keys.length && <p role="alert" className="mt-2">Some calendars or time zones changed. Saving removes unavailable selections.</p>}
    </fieldset>
    <label className="block font-medium">Rolling window
      <select className="wb-input mt-2 font-normal" value={choice.days}
        onChange={e => setChoice({ ...choice, days: Number(e.target.value) })}>
        <option value={1}>Today only</option>
        <option value={3}>Today and the next 2 days</option>
        <option value={7}>Today and the next 6 days</option>
      </select>
    </label>
    <div className="flex flex-wrap gap-4 justify-between items-end">
      <fieldset className="flex flex-wrap gap-3">
        <legend className="font-medium mb-2">Permission</legend>
        {[false, true].map(titles => <label key={String(titles)} className="flex items-center gap-2">
          <input type="radio" className="accent-teal-700" name="calendar-mode" checked={choice.titles === titles}
            onChange={() => setChoice({ ...choice, titles })}/>
          {titles ? "Times and titles" : "Times only"}
        </label>)}
      </fieldset>
    </div>
    <SaveAccess key={companion?.grant.version} choice={JSON.stringify(choice)} companion={companion}
      current={"Calendar · " + summary({ ...choice, keys })}
      names={keys.map(key => list.entries.find(item => item.key === key)!.name)}
      saving={saving} save={save}/>
  </>;
}
