"use client";

import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Bell, CheckCheck, ChevronDown, ChevronRight, Menu, RefreshCw, Trash2 } from "lucide-react";
import { useNotifications } from "@/context/notification-context";
import { useRuntime } from "@/context/runtime-context";
import { ThemeToggle } from "../theme-toggle";
import { navigation } from "./sidebar";
import { parseUTCDate } from "@/lib/utils/date";

export function Header({ open }: { open: () => void }) {
  const path = usePathname();
  const title = path === "/welcome" ? "Getting started" : navigation.find(item => path.startsWith(item.href))?.label ?? "Runtime";
  const { notifications, unreadCount, markAllAsRead, markAsRead, clearNotifications, isConnected } = useNotifications();
  const { status, checked, failed, refresh } = useRuntime();
  const [panel, setPanel] = useState<"notifications" | "status" | null>(null);
  const group = useRef<HTMLDivElement>(null);
  const opener = useRef<HTMLButtonElement | null>(null);
  useEffect(() => {
    if (!panel) return;
    const outside = (event: Event) => {
      if (!group.current?.contains(event.target as Node)) setPanel(null);
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setPanel(null);
        opener.current?.focus();
      }
    };
    document.addEventListener("keydown", escape);
    document.addEventListener("pointerdown", outside);
    document.addEventListener("focusin", outside);
    return () => {
      document.removeEventListener("keydown", escape);
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("focusin", outside);
    };
  }, [panel]);

  const model = status?.model_runtime;
  const hosted = status?.provider === "gemini";
  const provider = !status ? (failed ? "Unavailable" : "Checking") : hosted ? "Gemini · Cloud" : "llama.cpp";
  const engine = !model ? "Unknown" : model.ready ? "Ready" : model.running ? "Loading" : "Stopped";
  return <header className="relative z-30 flex h-16 shrink-0 items-center justify-between gap-2 border-b border-[var(--line)] bg-white px-3 md:px-6 lg:px-8 dark:bg-zinc-950">
    <div className="flex items-center gap-2 text-sm font-medium">
      <button className="wb-icon lg:hidden!" aria-label="Open navigation" onClick={open}><Menu size={20}/></button>
      <span className="wb-muted hidden sm:inline">{path.startsWith("/workspaces/") ? "Team" : "Personal"}</span><ChevronRight className="wb-muted hidden sm:block" size={14}/>
      <span className="hidden min-[390px]:inline">{title}</span>
    </div>
    <div ref={group} className="flex items-center gap-1 sm:gap-2">
      <button className="wb-button text-xs!" aria-expanded={panel === "status"} onClick={event => {
        opener.current = event.currentTarget;
        setPanel(panel === "status" ? null : "status");
      }}>
        <span className={`size-2 rounded-full ${failed || hosted ? "bg-amber-500" : model?.ready ? "bg-emerald-500" : "bg-zinc-400"}`}/>
        {status?.network_mode === "local-only" ? "Local only" : provider}{status && !hosted && <span className="hidden sm:inline wb-muted">· {engine}</span>}<ChevronDown size={14}/>
      </button>
      <ThemeToggle/>
      <button className="wb-icon relative" aria-label={`Notifications, ${unreadCount} unread`} aria-expanded={panel === "notifications"}
        onClick={event => { opener.current = event.currentTarget; setPanel(panel === "notifications" ? null : "notifications"); }}>
        <Bell size={18}/>{unreadCount > 0 && <span className="absolute right-1 top-1 size-2 rounded-full bg-teal-500"/>}
      </button>
      {panel && <section aria-label={panel === "status" ? "Runtime status" : "Notifications"} className="wb-panel absolute top-14 right-3 w-[min(23rem,calc(100vw-1.5rem))] overflow-auto max-h-[75dvh] shadow-xl! text-sm">
        {panel === "status" ? <div className="p-5 space-y-3">
          <div className="flex items-center justify-between"><h2 className="font-semibold">Runtime status</h2><button className="wb-icon" aria-label="Refresh runtime" onClick={refresh}><RefreshCw size={16}/></button></div>
          <p>Inference · {provider}</p>
          <p>Network · {!status ? "Unknown" : status.network_mode === "local-only"
            ? "Local only. Web tools, hosted connectors and model downloads are disabled."
            : "Connected. External requests are allowed."}</p>
          {hosted && <p className="text-amber-700 dark:text-amber-300">Testing mode sends inference requests to Google Gemini.</p>}
          <p className="wrap-anywhere">Local model · {model?.model_name || engine}</p>
          <p>Scheduler · {!status ? "Unknown" : status.agent_runtime.running ? "Running" : "Paused"}</p>
          <p className="wb-muted text-xs">{checked ? "Last verified " + checked.toLocaleTimeString() : "Waiting for a successful check"}</p>
        </div> : <>
          <div className="flex items-center gap-1 p-4"><h2 className="font-semibold flex-1">Notifications</h2>
            <span className="wb-muted text-xs">{isConnected ? "Live" : "Reconnecting"}</span>
            <button disabled={!unreadCount} onClick={markAllAsRead} className="wb-icon" aria-label="Mark all read"><CheckCheck size={17}/></button>
            <button disabled={!notifications.length} onClick={clearNotifications} className="wb-icon" aria-label="Clear notifications"><Trash2 size={16}/></button>
          </div>
          {!notifications.length && <p className="p-5 wb-muted">No notifications</p>}
          {notifications.map(item => <button key={item.id} onClick={() => markAsRead(item.id)}
            className="block w-full border-t border-[var(--line)] text-left px-5 py-3 wrap-anywhere hover:bg-zinc-100 dark:hover:bg-zinc-900">
            <strong>{!item.read && "● "}{item.title}</strong><p>{item.message}</p>
            <small className="wb-muted">{parseUTCDate(item.timestamp).toLocaleString()}</small>
          </button>)}
        </>}
      </section>}
    </div>
  </header>;
}
