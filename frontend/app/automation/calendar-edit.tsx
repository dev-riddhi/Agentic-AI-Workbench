import { useEffect, useState } from "react";
import { ArrowUpRight, Unplug } from "lucide-react";
import { useToast } from "@/context/toast-context";
import { useRuntime } from "@/context/runtime-context";
import { accountError, type AccountStatus } from "@/lib/api/account";
import { automation, calendarEditor, type Events } from "@/lib/api/automation";
import { formatDateTime } from "@/lib/utils/date";

export function CalendarEdit({ review }: { review: () => void }) {
  const [account, setAccount] = useState<AccountStatus | null>();
  const [list, setList] = useState<Events>();
  const [selected, setSelected] = useState("");
  const [title, setTitle] = useState("");
  const [busy, setBusy] = useState(false);
  const { status } = useRuntime();
  const { toast, confirm } = useToast();
  const paused = !status || status.provider === "gemini" || status.network_mode === "local-only";
  const event = list?.events.find(row => row.event === selected);
  const id = account?.id;

  useEffect(() => {
    const request = new AbortController();
    calendarEditor.status(request.signal).then(result => { if (!request.signal.aborted) setAccount(result); })
      .catch(() => { if (!request.signal.aborted) setAccount(null); });
    return () => request.abort();
  }, []);

  async function act(action: "connect" | "disconnect" | "list" | "prepare") {
    if (action === "disconnect" && !await confirm({
      title: "Disconnect Calendar edits?", message: "Pending changes will be blocked. Your read-only Calendar connection stays separate.",
      confirmText: "Disconnect", danger: true,
    })) return;
    setBusy(true);
    try {
      if (action === "connect") {
        if (location.origin !== "http://127.0.0.1:3000") return toast.warning("Open http://127.0.0.1:3000 before connecting.");
        location.assign(await calendarEditor.start());
      } else if (id && action === "disconnect") {
        const result = await calendarEditor.disconnect(id);
        if (!result.revoked) toast.warning("Disconnected locally. Remove the editor grant in your Google account.");
        setAccount({ configured: !!account?.configured, id: null });
        setList(undefined);
        setSelected("");
        setTitle("");
      } else if (id && action === "list") {
        setSelected("");
        setTitle("");
        setList(undefined);
        setList(await automation.events(id));
      } else if (id && event && action === "prepare") {
        await automation.rename(id, event, title.trim());
        review();
      }
    } catch (err) {
      toast.error(accountError(err));
    } finally {
      setBusy(false);
    }
  }

  return <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_18rem] items-start">
    <section className="wb-panel min-w-0 p-5 sm:p-6 space-y-5">
      <div className="flex flex-wrap gap-3 items-center justify-between">
        <div>
          <h2 className="font-semibold text-lg">Google Calendar edits</h2>
          {id && <p className="wb-muted mt-1">{account?.email}</p>}
        </div>
        {id && <button className="wb-button" disabled={busy} onClick={() => act("disconnect")}><Unplug size={15}/>Disconnect</button>}
      </div>
      {!account && <p role="status">{account === null ? "Account unavailable" : "Checking configuration…"}</p>}
      {account && !account.configured && <p>Host setup required. See <code>.documents/reviewed-automation.md</code> for the separate editor registration.</p>}
      {paused && <p role="status">Calendar changes require connected networking and local inference.</p>}
      <p className="leading-6">Google consent covers reading your calendar list and creating, changing or deleting events on calendars you own. Workbench only changes a reviewed event title. Agents cannot use this account.</p>
      {account?.configured && !paused && (!id ?
        <button className="wb-button" disabled={busy} onClick={() => act("connect")}>Connect editor<ArrowUpRight size={16}/></button> :
        <>
          <button className="wb-button" disabled={busy} onClick={() => act("list")}>{list ? "Refresh events" : "List upcoming events"}</button>
          {list && <>
            <label className="block font-medium">Upcoming event
              <select className="wb-input mt-2 font-normal" value={selected} disabled={busy}
                onChange={e => { setSelected(e.target.value); setTitle(""); }}>
                <option value="">{list.events.length ? "Choose an event" : "No eligible events"}</option>
                {list.events.map(e => <option key={e.event} value={e.event}>{formatDateTime(e.start)} · {e.before}</option>)}
              </select>
            </label>
            {list.limited && <p className="wb-muted">Only the first 50 events were checked.</p>}
          </>}
          {event && <>
            <label className="block font-medium">New title
              <input className="wb-input mt-2 font-normal" maxLength={180} value={title} disabled={busy} onChange={e => setTitle(e.target.value)}/>
            </label>
            <button className="wb-button wb-primary" disabled={busy || !title.trim() || title.trim() === event.before}
              onClick={() => act("prepare")}>Prepare change</button>
          </>}
        </>)}
    </section>
    <aside className="wb-panel p-5 space-y-3 leading-6">
      <h3 className="font-semibold">Eligible events</h3>
      <p>Timed, non-recurring events you organize on your primary calendar within 30 days, without guests.</p>
      <p>Review the exact title change within 15 minutes. Any change to the event requires a fresh review.</p>
      <p className="wb-muted">People with calendar access may see the new title.</p>
    </aside>
  </div>;
}
