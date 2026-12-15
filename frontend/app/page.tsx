import { ArrowRight, ArrowUpRight, CirclePlay, Cpu, FileSearch, History, Users } from "lucide-react";
import { Brand } from "@/components/layout/brand";
import { Engine } from "./landing/engine";
import { Film } from "./landing/film";
import { Walkthrough } from "./landing/walkthrough";
import { Architecture, Contact, Navigation, Preview, Sources } from "./landing/tour";
import s from "./landing/site.module.css";

const repo = "https://github.com/dev-riddhi/Agentic-AI-Workbench";

// Only the separate static project supplies a site root, including its trailing slash.
const site = process.env.DESKLOOM_STATIC_SITE;
const origin = site || process.env.DESKLOOM_PUBLIC_URL;
const root = site ? new URL(site).pathname : "/";
const demo = site ? root + "demo/" : "/demo";
const card = site ? site + "deskloom.png" : "/deskloom.png";
const title = "DeskLoom · Local AI workspace for individuals and teams";
const description = "Run local AI agents, connect your tools and review the sources behind each result. Try a morning briefing with sample data.";

export const metadata = {
  title, description,
  ...(origin ? {
    metadataBase: new URL(origin),
    alternates: { canonical: site || "/" },
    openGraph: { type: "website", title, description, url: site || "/", siteName: "DeskLoom",
      images: [{ url: card, width: 1200, height: 630, alt: "DeskLoom · Your workspace, woven together." }] },
    twitter: { card: "summary_large_image", title, description, images: [card] },
  } : {}),
};

const features = [
  [Cpu, "Run a local model", "Load a GGUF model with llama.cpp. Chat with it or give an agent instructions and a schedule."],
  [FileSearch, "Check the source", "Search text, Markdown, DOCX and PDF files. Follow line or page references back to the passage that matters."],
  [History, "Inspect a run", "See which model ran, what tools it used and what it produced. Review warnings before you use the result."],
  [Users, "Share an agent", "Invite teammates to a workspace and choose who can run or edit a shared agent. Personal sources stay separate."],
] as const;

const questions = [
  ["Can I try it without installing a model?", "Yes. The interactive demo uses fictional project data in your browser. You can change the sources, simulate an outage and approve or reject a draft without creating an account."],
  ["What do I need to run DeskLoom?", "Start the Next.js console and FastAPI service on a trusted workstation. For local inference, install the llama.cpp runtime and choose a GGUF model that fits your hardware. The setup guide covers installation and backups."],
  ["What leaves my machine?", "Local model inference runs on the workstation. Connected services, downloads, web tools and optional Gemini testing can send requests externally. Use non-sensitive data on a trusted workstation. DeskLoom is still under development."],
  ["Can an agent send email or change my calendar?", "DeskLoom can prepare a local email draft for review and download. It cannot send email. Changing a Calendar event title requires separate editor access and approval for each change."],
  ["Do I need a team or an administrator?", "You can use DeskLoom alone. The first person sets up the installation with a private code and becomes its administrator. New members use an invitation code. Everyone uses the same sign-in page."],
];

export default function Home() {
  return <div className={s.site} id="top">
    <a className={s.skip} href="#overview">Skip to content</a>
    <header className={s.header}>
      <div className={s.wrap}>
        <a href="#top" aria-label="DeskLoom home"><Brand/></a>
        <Navigation/>
        <a className={s.signin} href={site ? repo : "/start"}>{site ? "GitHub" : "Sign in"} <ArrowUpRight size={17}/></a>
      </div>
    </header>
    <main id="overview">
      <section className={s.hero}>
        <div className={s.wrap}>
          <div className={s.intro}>
            <p className={s.kicker}><span/>Local AI workspace</p>
            <h1>Your workspace,<br/><em>woven together.</em></h1>
            <p className={s.lead}>Run AI agents on your machine. Turn meetings and pull requests into a morning brief, find answers in documents and review drafts before you use them.</p>
            <div className={s.actions}>
              <a className={s.primary} href={demo}><CirclePlay size={21}/>Try the demo</a>
              <a className={s.secondary} href={site ? "#install" : repo + "#windows-quickstart"}>Install locally <ArrowUpRight size={18}/></a>
            </div>
            <p className={s.micro}>The demo uses sample data. No account needed.</p>
          </div>
          <Engine/>
        </div>
      </section>
      <section id="tour" className={s.wrap}>
        <p className={s.kicker}>Workspace tour</p>
        <div className={s.tourTitle}><h2>Build a morning briefing.</h2><Film root={root}/></div>
        <Walkthrough root={root}/>
      </section>
      <section id="demo" className={s.dark}>
        <div className={s.wrap}>
          <div>
            <p className={s.kicker}>Interactive preview</p>
            <h2>Where did that answer come from?</h2>
            <p className={s.lead}>Pick a source to see how a line from the Orbit launch briefing traces back to the original text.</p>
            <a className={s.primary} href={demo}>Run the full demo <ArrowRight size={18}/></a>
          </div>
          <Preview/>
        </div>
      </section>
      <Sources/>
      <section className={s.wrap} id="features">
        <p className={s.kicker}>Inside DeskLoom</p>
        <h2>From your first prompt to a shared agent.</h2>
        <div className={s.features}>
          {features.map(([Icon, name, detail]) => <article key={name}>
            <Icon size={30} strokeWidth={1.6}/><h3>{name}</h3><p>{detail}</p>
          </article>)}
        </div>
        <div className={s.architecture}>
          <div>
            <p className={s.kicker}>Under the hood</p>
            <h2>Follow a run.</h2>
            <a className={s.textLink} href={repo + "#project-guides"}>Read the project guides <ArrowUpRight size={17}/></a>
          </div>
          <Architecture/>
        </div>
      </section>
      <section className={s.boundaries}>
        <div className={s.wrap}>
          <div><p className={s.kicker}>Individuals and teams</p><h2>Choose what to share.</h2></div>
          <div>
            <h3>On your own</h3>
            <p>Connect a Gmail account to a personal agent. Pick a thread to summarize and prepare a local email draft. You decide whether to download it.</p>
            <h3>With your team</h3>
            <p>Copy instructions to a shared agent and choose who can run it. Your personal documents, connections and history stay separate.</p>
            <h3>On the workstation</h3>
            <p>Run a GGUF model locally on a trusted machine. Connected services, model downloads and web tools can contact external servers. Use non-sensitive data while DeskLoom is in development.</p>
          </div>
        </div>
      </section>
      {site && <section className={s.wrap + " " + s.install} id="install">
        <div>
          <p className={s.kicker}>Install locally</p>
          <h2>Run DeskLoom on your computer.</h2>
          <p className={s.lead}>This site hosts the tour and sample demo. You sign in on your own workstation, where your agents and files live.</p>
        </div>
        <ol>
          <li><h3>Get the code</h3>
            <p>Download the project from GitHub. The Windows guide covers Python, uv, Node.js and the local model runtime.</p>
            <a className={s.textLink} href={repo + "#windows-quickstart"}>Windows setup guide <ArrowUpRight size={16}/></a></li>
          <li><h3>Start the workspace</h3>
            <p>Run the API and console locally. Create the first account for yourself or invite colleagues to the same installation.</p>
            <a className={s.textLink} href={root + "account-guide.pdf"}>Login and signup guide (PDF) <ArrowUpRight size={16}/></a></li>
          <li><h3>Need help getting started?</h3>
            <a className={s.textLink} href="#contact">Contact the maintainers <ArrowRight size={16}/></a></li>
        </ol>
      </section>}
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
      <a href={site ? "#install" : "/start"}>{site ? "Install locally" : "Open DeskLoom"} <ArrowRight size={16}/></a>
    </footer>
  </div>;
}
