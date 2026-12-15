import { RotateCcw } from "lucide-react";
import { Brand } from "@/components/layout/brand";
import { Demo } from "./demo";

const site = process.env.DESKLOOM_STATIC_SITE;
const home = site ? new URL(site).pathname : "/";

export const metadata = {
  ...(site ? { alternates: { canonical: site + "demo/" } } : {}),
  title: "Demo workspace · DeskLoom",
  description: "Try a sample agent with fictional project data and review its draft.",
};

function Sunrise() {
  return <svg aria-hidden="true" className="absolute right-0 bottom-0 h-full hidden md:block"
    viewBox="0 0 440 160" fill="none">
    <defs>
      <linearGradient id="light" x1="0" y1="0" x2="0" y2="1">
        <stop stopColor="#ffe39c"/><stop offset="1" stopColor="#ffa37a"/>
      </linearGradient>
    </defs>
    {[74, 92, 110, 128].map(r => <circle key={r} cx="281" cy="96" r={r} stroke="#a3e4d2" strokeOpacity=".19"/>)}
    <circle cx="281" cy="96" r="54" fill="url(#light)"/>
    <path d="M0 160Q64 154 145 105T295 113Q351 130 440 51V160Z" fill="#56b9a5"/>
    <path d="M0 160Q100 127 168 133T308 103Q375 69 440 90V160Z" fill="#197e78"/>
    <path d="M67 160Q138 106 236 138T440 99V160Z" fill="#0e5759"/>
    <path d="M0 160Q91 125 191 146T374 148L440 123V160Z" fill="#083639"/>
    <path d="M171 50q6-1 11 5 3-7 11-8m-41 17q5-2 8 3 3-6 9-6" stroke="#d8fff3" strokeWidth="2" strokeLinecap="round"/>
  </svg>;
}

export default function DemoPage() {
  return <div className="min-h-dvh bg-[var(--canvas)] text-sm">
    <header className="bg-[var(--surface)] border-b border-[var(--line)]">
      <div className="max-w-6xl mx-auto px-4 sm:px-8 py-4 flex gap-3 items-center justify-between flex-wrap">
        <div className="flex items-center gap-3">
          <span className="hidden sm:block"><Brand/></span>
          <span className="hidden min-[370px]:block sm:hidden"><Brand compact/></span>
          <span className="text-xs font-semibold rounded-full px-3 py-1.5 bg-[var(--tint)] text-[var(--accent)]">Demo workspace</span>
        </div>
        <nav className="flex items-center gap-3 sm:gap-5" aria-label="Demo controls">
          {/* Reload to discard the entire simulation, including open citations. */}
          <a className="wb-link inline-flex items-center justify-center gap-1.5 min-h-10 min-w-10" aria-label="Reset demo" title="Reset demo" href={site ? home + "demo/" : "/demo"}>
            <RotateCcw size={16}/><span className="hidden sm:inline">Reset demo</span>
          </a>
          {/* Leave the demo policy behind before the console starts its session checks. */}
          <a href={site ? home : "/start"} className="wb-button">Exit demo</a>
        </nav>
      </div>
    </header>
    <main className="max-w-6xl mx-auto p-4 sm:p-8 space-y-5">
      <div className="bg-[#083639] relative isolate overflow-hidden rounded-2xl p-6 sm:px-8 sm:py-7 text-white">
        <Sunrise/>
        <div className="relative md:max-w-[54%]">
          <p className="text-xs text-teal-200 uppercase tracking-widest font-medium">Sample agent · Project Orbit</p>
          <h1 className="text-3xl sm:text-4xl font-semibold tracking-tight mt-2">Try a sample agent</h1>
          <p className="text-teal-50 mt-2 leading-relaxed">Choose what the agent can read, check its sources and review a draft.</p>
        </div>
      </div>
      <Demo/>
      <p className="wb-muted text-center text-xs leading-5 pb-3">This simulation uses fictional records. It runs without a model, connected accounts or email delivery.</p>
    </main>
  </div>;
}
