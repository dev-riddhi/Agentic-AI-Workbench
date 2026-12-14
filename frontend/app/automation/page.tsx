"use client";

import { useEffect, useState } from "react";
import { CalendarDays, ClipboardCheck, History, MailPlus, RefreshCw } from "lucide-react";
import { useToast } from "@/context/toast-context";
import { calendarEditor } from "@/lib/api/automation";
import { accountError } from "@/lib/api/account";
import { DraftWorkflow } from "./draft-workflow";
import { CalendarEdit } from "./calendar-edit";
import { Inbox } from "./inbox";

const tabs = [
  { key: "review", title: "Review queue", icon: ClipboardCheck },
  { key: "draft", title: "Draft workflow", icon: MailPlus },
  { key: "calendar", title: "Calendar edits", icon: CalendarDays },
  { key: "history", title: "History", icon: History },
] as const;
type Tab = typeof tabs[number]["key"];

export default function Automation() {
  const [tab, setTab] = useState<Tab>("review");
  const [revision, setRevision] = useState(0);
  const { toast } = useToast();

  useEffect(() => {
    const ticket = new URLSearchParams(location.hash.slice(1)).get("calendar_edit");
    if (!ticket) return;
    history.replaceState(null, "", location.pathname);
    async function finish(value: string) {
      try {
        if (value === "denied") toast.warning("Calendar consent was cancelled or expired.");
        else {
          await calendarEditor.finish(value);
          toast.success("Calendar editing connected. Each change needs approval.");
        }
      } catch (err) {
        toast.error(accountError(err));
      }
      setTab("calendar");
      setRevision(v => v + 1);
    }
    void finish(ticket);
  }, [toast]);

  function review() {
    setTab("review");
    setRevision(v => v + 1);
  }

  return <div className="mx-auto max-w-5xl space-y-6 text-sm wrap-anywhere">
    <div className="flex flex-wrap justify-between items-center gap-3">
      <div>
        <h1 className="wb-title">Automation</h1>
        <p className="wb-muted mt-2">Prepare drafts from agent runs and review calendar changes before they take effect.</p>
      </div>
      {(tab === "review" || tab === "history") &&
        <button className="wb-button" onClick={() => setRevision(v => v + 1)}><RefreshCw size={15}/>Refresh</button>}
    </div>
    <div role="group" aria-label="Automation views" className="inline-flex flex-wrap p-1 gap-1 wb-panel">
      {tabs.map(({ key, title, icon: Icon }) =>
        <button key={key} aria-pressed={tab === key} onClick={() => setTab(key)}
          className="flex items-center gap-2 px-3 py-2 rounded-lg font-medium wb-muted aria-pressed:bg-[var(--tint)] aria-pressed:text-[var(--accent)]">
          <Icon size={16}/>{title}
        </button>)}
    </div>
    {tab === "draft" ? <DraftWorkflow review={review}/> :
      tab === "calendar" ? <CalendarEdit key={revision} review={review}/> :
        <Inbox key={tab + revision} history={tab === "history"} draft={() => setTab("draft")}/>}
  </div>;
}
