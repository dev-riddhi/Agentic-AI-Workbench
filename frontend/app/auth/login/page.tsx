"use client";

import { useState, type FormEvent } from "react";
import { ArrowRight, Eye, EyeOff } from "lucide-react";
import { isAxiosError } from "axios";
import { useAuth } from "@/context/auth-context";
import { Brand } from "@/components/layout/brand";
import { ThemeToggle } from "@/components/theme-toggle";

function WorkspaceArt() {
  return <svg className="w-full max-w-[680px] mx-auto" viewBox="0 0 600 405" fill="none" aria-hidden="true">
    <defs>
      <pattern id="lattice" width="100" height="56" patternUnits="userSpaceOnUse">
        <path d="M0 0 100 56M0 56 100 0" stroke="#79dfcf" opacity=".13" strokeWidth=".7"/>
      </pattern>
      <radialGradient id="halo"><stop stopColor="#18d3be" stopOpacity=".35"/><stop offset="1" stopColor="#14ac9c" stopOpacity="0"/></radialGradient>
      <linearGradient id="top" x2=".7" y2="1"><stop stopColor="#ebfffc"/><stop offset="1" stopColor="#6aebda"/></linearGradient>
      <linearGradient id="side"><stop stopColor="#0c9b98"/><stop offset="1" stopColor="#48dcca"/></linearGradient>
      <g id="tile" strokeLinejoin="round" stroke="#c6fff8" strokeWidth="1.2">
        <path fill="url(#side)" d="m-100 0 100 56v21l-100-56Z"/>
        <path fill="#078c8b" d="m100 0-100 56v21l100-56Z"/>
        <path fill="url(#top)" d="m-100 0 100-56 100 56-100 56Z"/>
      </g>
      <g id="node">
        <use href="#tile" transform="scale(.36)"/>
        <path fill="#056964" d="M-10 0 0-6 10 0 0 6Z"/>
      </g>
    </defs>
    <ellipse cx="300" cy="218" rx="285" ry="183" fill="url(#halo)"/>
    <rect width="600" height="405" fill="url(#lattice)"/>
    <g stroke="#5adacc" strokeWidth="1.6" strokeLinejoin="round">
      <path d="m100 112 200 112 200-112M100 280l150-84m250 84-150-84M200 336l100-56 100 56M200 56l100 56 100-56" strokeDasharray="4 4"/>
      <path d="m0 224 100-56 150 84m350-28-100-56-150 84M100 392l150-84m250 84-150-84"/>
    </g>
    <g fill="#94f5e5">
      <circle cx="100" cy="168" r="4"/><circle cx="500" cy="168" r="4"/>
      <circle cx="200" cy="336" r="4"/><circle cx="400" cy="336" r="4"/>
      <circle cx="200" cy="56" r="4"/><circle cx="400" cy="56" r="4"/>
    </g>
    <use href="#node" x="100" y="104"/><use href="#node" x="500" y="104"/>
    <use href="#node" x="100" y="272"/><use href="#node" x="500" y="272"/>
    <use href="#tile" x="300" y="224" opacity=".55"/>
    <use href="#tile" x="300" y="181" opacity=".8"/>
    <use href="#tile" x="300" y="138"/>
    <path d="m260 138 40-22 40 22-40 22Z" stroke="#008780" strokeWidth="4"/>
    <path d="m282 138 18-10 18 10-18 10Z" fill="#008780"/>
  </svg>;
}

export default function LoginPage() {
  const { login, isLoading } = useAuth();
  const [visible, setVisible] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (isLoading) return;
    setError("");
    const data = new FormData(event.currentTarget);
    try {
      await login(String(data.get("email")).trim(), String(data.get("password")));
    } catch (err) {
      setError(isAxiosError(err) && err.response?.status === 429
        ? "Too many attempts. Wait a minute and try again."
        : isAxiosError(err) && err.response?.status === 401
        ? "The email or password is incorrect."
        : "Unable to sign in. Check your connection to the workbench and try again.");
    }
  }

  return <main className="grid w-full min-h-dvh bg-[var(--surface)] lg:grid-cols-2">
    <section className="flex flex-col py-6 px-6 sm:px-12 lg:px-14">
      <div className="flex items-center justify-between"><Brand/><ThemeToggle/></div>
      <form onSubmit={submit} className="m-auto w-full max-w-[375px] space-y-6 py-14 text-sm">
        <div>
          <h1 className="text-3xl font-semibold tracking-tight">Sign in to Workbench</h1>
          <p className="wb-muted mt-2">Use your workspace account to continue.</p>
        </div>
        <label className="block font-medium">Email address
          <input className="wb-input mt-2 h-12 font-normal" required type="email" name="email" placeholder="you@example.com" autoComplete="username"/>
        </label>
        <div><label className="font-medium" htmlFor="password">Password</label>
          <div className="relative mt-2">
            <input id="password" className="wb-input h-12 pr-12!" required name="password" type={visible ? "text" : "password"} placeholder="Enter your password" autoComplete="current-password"/>
            <button type="button" aria-label={visible ? "Hide password" : "Show password"} className="wb-icon absolute top-1 right-1" onClick={() => setVisible(!visible)}>
              {visible ? <EyeOff size={17}/> : <Eye size={17}/>}
            </button>
          </div>
        </div>
        {error && <p role="alert" className="text-rose-600 dark:text-rose-300">{error}</p>}
        <button className="wb-button wb-primary w-full h-12" disabled={isLoading}>{isLoading ? "Signing in…" : "Sign in"} <ArrowRight size={17}/></button>
        <p className="wb-muted text-center text-xs">Need access? Contact your workspace administrator.</p>
      </form>
    </section>
    <section className="hidden lg:flex flex-col justify-center bg-[#083639] text-white m-4 ml-0 rounded-3xl overflow-hidden py-8">
      <WorkspaceArt/>
      <div className="w-4/5 mx-auto max-w-[460px] pt-5 pb-6">
        <p className="text-teal-200 uppercase text-xs tracking-[.18em] font-semibold mb-3">Agent workspace</p>
        <h2 className="text-3xl xl:text-4xl font-medium leading-tight tracking-tight">From instructions to results.</h2>
        <p className="text-teal-50/80 mt-4 max-w-sm leading-relaxed">Bring your models, tools and documents together. Schedule an agent and follow each run through to its outputs.</p>
      </div>
    </section>
  </main>;
}
