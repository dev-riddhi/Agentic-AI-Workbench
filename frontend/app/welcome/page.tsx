"use client";

import Link from "next/link";
import { ArrowRight, Bot, Cable, Cpu, MessageSquare, Settings } from "lucide-react";
import { DemoLink } from "@/components/demo-link";
import { useAuth } from "@/context/auth-context";

export default function Welcome() {
  const { user } = useAuth();
  const admin = user?.is_admin === true;
  const steps = [
    admin ? { title: "Set up a local model", text: "Import a GGUF model in Model hub, then start it under Runtime Controls.", href: "/models", icon: Cpu }
      : { title: "Try a conversation", text: "Choose an available model. Ask your administrator if the runtime is stopped.", href: "/chat", icon: MessageSquare },
    { title: "Create your first agent", text: "Give it instructions and try a manual run before scheduling work.", href: "/agents/new", icon: Bot },
    { title: "Connect a source", text: "Optional. Choose which notes or provider data your agent can read.", href: "/connections", icon: Cable },
    { title: "Review your account", text: admin ? "Manage your password and invite members if needed." : "Update your name or change your password.", href: "/settings", icon: Settings },
  ];
  return <main className="max-w-3xl mx-auto space-y-6 text-sm wrap-anywhere">
    <p className="wb-kicker">{admin ? "Administrator" : "Member"}</p>
    <h1 className="wb-title">Welcome, {user?.name}</h1>
    <p className="wb-muted">{admin ? "You manage this installation. You can use it on your own or invite others on this workstation." :
      "You can build agents and manage your own work. Your administrator manages models and shared settings."}</p>
    <div className="grid gap-4 sm:grid-cols-2">
      {steps.map(({ title, text, icon: Icon, href }) => <Link key={href} href={href} className="wb-panel p-5 space-y-3 hover:border-[var(--accent)]">
        <Icon size={22} className="text-[var(--accent)]"/>
        <h2 className="font-semibold text-base">{title}</h2>
        <p className="wb-muted leading-6">{text}</p>
      </Link>)}
    </div>
    <div className="flex gap-3 flex-wrap">
      <Link className="wb-button wb-primary" href="/agents">Go to agents <ArrowRight size={16}/></Link>
      <Link className="wb-button" href="/workspaces">Explore workspaces</Link>
      <DemoLink/>
    </div>
  </main>;
}
