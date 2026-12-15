import { ArrowRight, ArrowUpRight, CirclePlay, Cpu, FileSearch, History, Users } from "lucide-react";
import { Brand } from "@/components/layout/brand";
import { Engine } from "./landing/engine";
import { Contact, Navigation, Preview, Sources } from "./landing/tour";
import s from "./landing/site.module.css";

const repo = "https://github.com/dev-riddhi/Agentic-AI-Workbench";

export const metadata = {
  title: "Workbench — Run AI agents on your machine",
  description: "Run a local model, connect selected sources and check the evidence behind an agent’s draft. Try Workbench with sample data before you install.",
};

const features = [
  [Cpu, "Run a local model", "Load a GGUF model with llama.cpp. Chat with it or give an agent instructions and a schedule."],
  [FileSearch, "Check the source", "Search text, Markdown, DOCX and PDF files. Follow line or page references back to the passage that matters."],
  [History, "Inspect a run", "See which model ran, what tools it used and what it produced. Review warnings before you use the result."],
  [Users, "Share an agent", "Invite teammates to a workspace and choose who can run or edit a shared agent. Personal sources stay separate."],
] as const;

const questions = [
  ["Can I try it without installing a model?", "Yes. The interactive demo uses fictional project data in your browser. You can change the sources, simulate an outage and approve or reject a draft without creating an account."],
  ["What do I need to run Workbench?", "Start the Next.js console and FastAPI service on a trusted workstation. For local inference, install the llama.cpp runtime and choose a GGUF model that fits your hardware. The setup guide covers installation and backups."],
  ["What leaves my machine?", "Local model inference runs on the workstation. Connected services, downloads, web tools and optional Gemini testing can send requests externally. Use non-sensitive data on a trusted workstation. Workbench is still under development."],
  ["Can an agent send email or change my calendar?", "Workbench can prepare a local email draft for review and download. It cannot send email. Changing a Calendar event title requires separate editor access and approval for each change."],
  ["Do I need a team or an administrator?", "You can use Workbench alone. The first person sets up the installation with a private code and becomes its administrator. New members use an invitation code. Everyone uses the same sign-in page."],
];

export default function Home() {
  return <div className={s.site} id="top">
    <a className={s.skip} href="#overview">Skip to content</a>
    <header className={s.header}>
      <div className={s.wrap}>
        <a href="#top" aria-label="Workbench home"><Brand/></a>
        <Navigation/>
        <a className={s.signin} href="/start">Sign in <ArrowUpRight size={17}/></a>
      </div>
    </header>
    <main id="overview">
      <section className={s.hero}>
        <div className={s.wrap}>
          <div className={s.intro}>
            <p className={s.kicker}><span/>Local-first AI workspace</p>
            <h1>Your AI agents.<br/><em>Your machine.</em></h1>
            <p className={s.lead}>Turn calendar events and pull requests into a morning briefing. Run the model locally and check each source before you act.</p>
            <div className={s.actions}>
              <a className={s.primary} href="/demo"><CirclePlay size={21}/>Try the demo</a>
              <a className={s.secondary} href={repo + "#windows-quickstart"}>Install locally <ArrowUpRight size={18}/></a>
            </div>
            <p className={s.micro}>The demo uses sample data. No account needed.</p>
          </div>
          <Engine/>
        </div>
      </section>
      <Sources/>
      <section id="demo" className={s.dark}>
        <div className={s.wrap}>
          <div>
            <p className={s.kicker}>Interactive preview</p>
            <h2>Where did that answer come from?</h2>
            <p className={s.lead}>Pick a source to see how a line from the Orbit launch briefing traces back to the original text.</p>
            <a className={s.primary} href="/demo">Run the full demo <ArrowRight size={18}/></a>
          </div>
          <Preview/>
        </div>
      </section>
      <section className={s.wrap} id="features">
        <p className={s.kicker}>Inside Workbench</p>
        <h2>From your first prompt to a shared agent.</h2>
        <div className={s.features}>
          {features.map(([Icon, name, detail]) => <article key={name}>
            <Icon size={30} strokeWidth={1.6}/><h3>{name}</h3><p>{detail}</p>
          </article>)}
        </div>
        <a className={s.textLink} href={repo + "#project-guides"}>Read the project guides <ArrowUpRight size={17}/></a>
      </section>
      <section className={s.wrap} id="faq">
        <div><p className={s.kicker}>FAQ</p><h2>Before you start</h2></div>
        <div>{questions.map(([title, answer]) => <details key={title}>
          <summary>{title}</summary><p>{answer}</p>
        </details>)}</div>
      </section>
      <Contact/>
    </main>
    <footer className={s.wrap}>
      <a href="#top" aria-label="Back to top"><Brand/></a>
      <a href={repo}>GitHub <ArrowUpRight size={16}/></a>
      <a href={repo + "/tree/main/.documents"}>Docs <ArrowUpRight size={16}/></a>
      <a href="/start">Open Workbench <ArrowRight size={16}/></a>
    </footer>
  </div>;
}
