"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Building2, ClipboardCheck, Activity, History, Bot, Cable, Cpu, Files, FolderOpen, LogOut, MessageSquare, PanelLeftClose, PanelLeftOpen, Settings, X } from "lucide-react";
import { useAuth } from "@/context/auth-context";
import { Brand } from "./brand";

export const navigation = [
  { label: "Workspaces", href: "/workspaces", icon: Building2 },
  { label: "Agents", href: "/agents", icon: Bot },
  { label: "Runs", href: "/runs", icon: History },
  { label: "Chat", href: "/chat", icon: MessageSquare },
  { label: "Documents", href: "/documents", icon: Files },
  { label: "Outputs", href: "/outputs", icon: FolderOpen },
  { label: "Connections", href: "/connections", icon: Cable },
  { label: "Automation", href: "/automation", icon: ClipboardCheck },
  { label: "Model hub", href: "/models", icon: Cpu, admin: true },
  { label: "Runtime", href: "/runtime", icon: Activity, admin: true },
  { label: "Settings", href: "/settings", icon: Settings },
];

export function Sidebar({ compact = false, toggle, close }: {
  compact?: boolean; toggle?: () => void; close?: () => void;
}) {
  const { user, logout } = useAuth();
  const path = usePathname();
  const manageStart = navigation.findIndex(item => item.href === "/models");
  const Collapse = compact ? PanelLeftOpen : PanelLeftClose;
  return <div className="flex h-full flex-col bg-white dark:bg-zinc-950">
    <div className={`flex items-center px-5 ${compact ? "flex-col gap-3 pt-4" : "h-17 justify-between"}`}>
      <Brand compact={compact} />
      {close ? <button className="wb-icon" onClick={close} aria-label="Close navigation"><X size={20}/></button>
        : <button className="wb-icon" onClick={toggle} aria-label={compact ? "Expand sidebar" : "Collapse sidebar"}><Collapse size={17}/></button>}
    </div>
    <nav aria-label="Workspace" className="min-h-0 flex-1 overflow-y-auto px-3">
      {["Personal", "Manage"].map((label, index) => <div key={label} className="mt-7 space-y-1">
        {!compact && <p className="wb-kicker px-3 mb-3">{label}</p>}
        {navigation.slice(index ? manageStart : 0, index ? undefined : manageStart).filter(item => !item.admin || user?.is_admin).map(item => {
          const current = path === item.href || path.startsWith(item.href + "/") || (item.href === "/runtime" && path === "/operations");
          return <Link key={item.href} href={item.href} onClick={close} title={item.label} aria-label={item.label}
            aria-current={current ? "page" : undefined}
            className={`flex items-center gap-3 rounded-lg py-2.5 px-3 text-sm font-medium ${compact ? "justify-center" : ""} ${current
              ? "bg-teal-50 text-teal-800 dark:bg-teal-400/12 dark:text-teal-300"
              : "wb-muted hover:bg-zinc-100 dark:hover:bg-zinc-900"}`}>
            <item.icon size={18} strokeWidth={1.8}/>{!compact && item.label}
          </Link>;
        })}
      </div>)}
    </nav>
    <div className={`flex items-center gap-2 border-t border-[var(--line)] p-4 ${compact ? "flex-col" : ""}`}>
      <Link href="/settings" title={user?.email} aria-label="My profile" onClick={close} className="flex min-w-0 flex-1 items-center gap-2.5">
        <span className="grid size-9 shrink-0 place-items-center rounded-full bg-indigo-100 text-sm font-semibold text-indigo-800">{user?.name.slice(0,2).toUpperCase()}</span>
        {!compact && <span className="min-w-0 text-sm font-medium"><span className="block truncate">{user?.name}</span>
          <span className="wb-muted block text-xs">{user?.is_admin ? "Administrator" : "Member"}</span></span>}
      </Link>
      <button className="wb-icon" aria-label="Sign out" title="Sign out" onClick={logout}><LogOut size={17}/></button>
    </div>
  </div>;
}
