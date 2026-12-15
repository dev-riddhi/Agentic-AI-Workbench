"use client";

import Link from "next/link";
import { useState } from "react";
import { ArrowRight, Bot, Cable, Cpu, KeyRound, MessageSquare, Settings, UserPlus, UsersRound } from "lucide-react";
import { DemoLink } from "@/components/demo-link";
import { useAuth } from "@/context/auth-context";

const model = { title: "Set up a local model", text: "Import a GGUF model in Model hub, then start it under Runtime Controls.", href: "/models", icon: Cpu };
const agent = { title: "Create your first agent", text: "Give it instructions and try a manual run before scheduling work.", href: "/agents/new", icon: Bot };
const account = { title: "Review your account", text: "Change your password or review sign-in options in My account.", href: "/settings", icon: Settings };
const personalSteps = [
  model, agent,
  { title: "Connect a source", text: "Choose which notes or provider data your agent can read.", href: "/connections", icon: Cable },
  account,
];
const teamSteps = [
  { title: "Invite new accounts", text: "Open Settings → Members. Share each invitation code privately. Everyone chooses their own password.", href: "/settings", icon: UserPlus },
  { title: "Create a team", text: "Name your team in Workspaces. You’ll become its owner. Your personal files stay separate.", href: "/workspaces", icon: UsersRound },
  { title: "Share an agent", text: "Invite existing accounts in People. Once they join, choose what each person can do on each shared agent.", href: "/workspaces", icon: KeyRound },
  model,
];
const memberSteps = [
  { title: "Check team invitations", text: "Open Workspaces to accept a team invitation. If it’s missing, ask the team owner to invite your account.", href: "/workspaces", icon: UsersRound },
  { title: "Try a conversation", text: "Choose an available model. Ask your administrator if the runtime is stopped.", href: "/chat", icon: MessageSquare },
  agent, account,
];

export default function Welcome() {
  const { user, welcomePath } = useAuth();
  const admin = user?.is_admin === true;
  const [team, setTeam] = useState(welcomePath === "team");
  const steps = admin ? (team ? teamSteps : personalSteps) : memberSteps;

  return <main className="max-w-3xl mx-auto space-y-5 text-sm wrap-anywhere">
    <p className="wb-kicker">{admin ? "Installation administrator" : "Member"}</p>
    <h1 className="wb-title">Welcome, {user?.name}</h1>
    <p className="wb-muted leading-6">{admin
      ? "You manage this workstation. Choose a guide to get started. You can return here from Settings → My account."
      : "Your personal workspace is ready. Joining a team is a separate step. Your administrator manages models and shared settings."}</p>
    {admin && <div className="flex gap-2 flex-wrap" role="group" aria-label="Getting started guide">
      <button className={team ? "wb-button" : "wb-button wb-primary"} aria-pressed={!team} onClick={() => setTeam(false)}>Personal setup</button>
      <button className={team ? "wb-button wb-primary" : "wb-button"} aria-pressed={team} onClick={() => setTeam(true)}>Team setup</button>
    </div>}
    <ol className="grid gap-4 sm:grid-cols-2">
      {steps.map(({ title, text, icon: Icon, href }, index) => <li key={title}>
        <Link href={href} className="wb-panel block h-full p-5 space-y-3 hover:border-[var(--accent)]">
          <div className="flex items-center justify-between text-[var(--accent)]" aria-hidden="true">
            <Icon size={22}/><span className="font-mono text-xs">0{index + 1}</span>
          </div>
          <h2 className="font-semibold text-base">{title}</h2>
          <p className="wb-muted leading-6">{text}</p>
        </Link>
      </li>)}
    </ol>
    <div className="flex gap-3 flex-wrap">
      <Link className="wb-button wb-primary" href="/agents">Go to agents <ArrowRight size={16}/></Link>
      <Link className="wb-button" href="/workspaces">Explore workspaces</Link>
      <DemoLink/>
    </div>
  </main>;
}
