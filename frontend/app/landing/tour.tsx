"use client";

import { useState } from "react";
import {
  ArrowUpRight, CalendarDays, Check, Cloud, FileText, Folder, GitPullRequest,
  Mail, Menu, MessagesSquare, Notebook, PanelsTopLeft, Ticket, Users, X,
} from "lucide-react";
import { sources } from "../demo/sample";
import s from "./site.module.css";

export function Navigation() {
  const [open, setOpen] = useState(false);
  return <nav aria-label="Main" onKeyDown={event => {
    if (event.key === "Escape") {
      setOpen(false);
      event.currentTarget.querySelector("button")?.focus();
    }
  }}>
    <button aria-expanded={open} aria-controls="sections" aria-label="Menu" onClick={() => setOpen(!open)}>
      {open ? <X/> : <Menu/>}
    </button>
    <div id="sections" data-open={open}>
      {["Tour", "Demo", "Features", "Integrations", "FAQ", "Contact"].map(name =>
        <a key={name} href={"#" + name.toLowerCase()} onClick={() => setOpen(false)}>{name}</a>)}
    </div>
  </nav>;
}

const providers = [
  [Mail, "Gmail", "Read selected message content for a briefing. Email drafts stay local."],
  [Folder, "Google Drive", "Bring selected Drive documents into a run."],
  [CalendarDays, "Calendar", "Check upcoming Google Calendar events and prepare for meetings."],
  [GitPullRequest, "GitHub", "Review repository activity and pull requests."],
  [PanelsTopLeft, "Notion", "Use text from a selected Notion page."],
  [MessagesSquare, "Slack", "Catch up on messages in a connected channel."],
  [Ticket, "Jira Cloud", "Check issue details while planning your work."],
  [Cloud, "OneDrive", "Read a selected file from your OneDrive."],
  [Notebook, "OneNote", "Include a OneNote page in your research."],
  [Users, "Teams", "Read updates from a Microsoft Teams channel."],
  [FileText, "Local notes", "Use a file on this workstation without a cloud account."],
] as const;

export function Sources() {
  const [selected, setSelected] = useState(0);
  return <section className={s.connectors} id="integrations">
    <div className={s.wrap}>
      <h2 className={s.kicker}>Connect your tools</h2>
      <div role="group" aria-label="Explore connections">
        {providers.map(([Icon, name], i) =>
          <button key={name} aria-pressed={selected === i} onClick={() => setSelected(i)}><Icon size={19}/>{name}</button>)}
      </div>
      <p aria-live="polite">{providers[selected][2]} <span>Agents need explicit access.</span></p>
    </div>
  </section>;
}

const icons = [CalendarDays, GitPullRequest, FileText];

export function Preview() {
  const [index, setIndex] = useState(0);
  const record = sources[index];
  return <div className={s.preview}>
    <div className={s.window}><i/><i/><i/><span>Orbit / Sample briefing</span></div>
    <div role="group" aria-label="Sample source">
      {sources.map(({ provider }, i) => {
        const Icon = icons[i];
        return <button key={provider} aria-pressed={index === i} onClick={() => setIndex(i)}><Icon size={16}/>{provider}</button>;
      })}
    </div>
    <div aria-live="polite">
      <h3>{record.finding}</h3>
      <blockquote><b>{record.title}</b><p>{record.excerpt}</p></blockquote>
    </div>
  </div>;
}

const addresses = ["satyapradip7602@gmail.com", "riddhiramansarkar43@gmail.com"];

export function Contact() {
  const [audience, setAudience] = useState("Individual");
  return <section className={s.contact} id="contact">
    <div className={s.wrap}>
      <div><p className={s.kicker}>Contact</p><h2>What would you like your agent to do?</h2></div>
      <div>
        <div role="group" aria-label="Inquiry type">
          {["Individual", "Team"].map(name => <button key={name} aria-pressed={name === audience} onClick={() => setAudience(name)}>
            {name === audience && <Check size={16}/>}{name}
          </button>)}
        </div>
        <p>{audience === "Team" ? "Tell us about your team and the work you want to share." : "Tell us about your setup or an idea you want to try."}</p>
        {addresses.map(address => <a key={address} href={`mailto:${address}?subject=DeskLoom%20${audience}%20inquiry`}>
          {address}<ArrowUpRight size={19}/>
        </a>)}
      </div>
    </div>
  </section>;
}

const system = [
  ["Console", "Next.js and TypeScript render the agent editor, source permissions and run history. The public demo runs entirely in your browser."],
  ["API", "FastAPI validates each request and checks your access. The scheduler starts recurring jobs. OAuth connects individual provider accounts."],
  ["Agent", "The runtime passes instructions to a local llama.cpp model. Tool calls can search selected documents or read from permitted online sources."],
  ["Review", "SQLite stores run history and approval decisions. Files stay on the workstation. You can inspect the evidence and review a draft before downloading it."],
];

export function Architecture() {
  const [index, setIndex] = useState(0);
  return <div className={s.system}>
    <div role="group" aria-label="Explore architecture">
      {system.map(([name], i) => <button key={name} aria-label={name} aria-pressed={index === i} onClick={() => setIndex(i)}>
        <span aria-hidden="true">0{i + 1}</span> {name}
      </button>)}
    </div>
    <p aria-live="polite">{system[index][1]}</p>
  </div>;
}
