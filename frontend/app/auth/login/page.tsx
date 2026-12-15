"use client";

import { useEffect, useState, type FormEvent } from "react";
import { ArrowLeft, ArrowRight, KeyRound, ShieldCheck, UserRound, UsersRound } from "lucide-react";
import { accounts, accountMessage, type Enrollment } from "@/lib/api/accounts";
import { PasswordField } from "@/components/password-field";
import { isAxiosError } from "axios";
import Link from "next/link";
import { useAuth, type WelcomePath } from "@/context/auth-context";
import { DemoLink } from "@/components/demo-link";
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

type Mode = Enrollment | "login";
type SetupPath = Exclude<WelcomePath, "member">;

function SetupChoice({ choose }: { choose: (path: SetupPath) => void }) {
  const [help, setHelp] = useState(false);
  const paths = [
    { path: "personal", title: "For myself", icon: UserRound, detail: "Start with my own agents, files and local models." },
    { path: "team", title: "For my team", icon: UsersRound, detail: "Invite colleagues to this workstation and share selected agents." },
  ] as const;

  return <div className="space-y-5">
    <div>
      <h1 className="text-3xl font-semibold tracking-tight">Set up DeskLoom</h1>
      <p className="wb-muted mt-2 leading-6">This workstation has no accounts yet. You’ll be its first administrator either way. You can add a team later.</p>
    </div>
    <div className="space-y-3">
      {paths.map(({ path, title, detail, icon: Icon }) =>
        <button key={path} aria-labelledby={path} aria-describedby={path + "-detail"} onClick={() => choose(path)}
          className="wb-panel w-full flex items-center gap-3 p-4 text-left cursor-pointer hover:border-[var(--accent)]">
          <span className="rounded-xl bg-[var(--tint)] text-[var(--accent)] p-3"><Icon size={20}/></span>
          <span className="flex-1">
            <span id={path} className="block text-base font-semibold">{title}</span>
            <span id={path + "-detail"} className="wb-muted block mt-1 leading-5">{detail}</span>
          </span>
          <ArrowRight size={17} className="text-[var(--accent)]"/>
        </button>)}
    </div>
    <div className="border-t border-[var(--line)] pt-5 text-center">
      <button className="wb-link" aria-expanded={help} onClick={() => setHelp(!help)}>I have an invitation or account</button>
      {help && <div className="mt-3 space-y-3 leading-6">
        <p>Open the workstation where your account or invitation was created. Ask its administrator if you’re unsure which one to use.</p>
        <button className="wb-link" onClick={() => window.location.reload()}>Check this workstation again</button>
      </div>}
    </div>
  </div>;
}

const copy = {
  login: { title: "Sign in to DeskLoom", intro: "Use the email and password you chose on this workstation. Administrators and members sign in here.", action: "Sign in" },
  setup: { title: "Create your account", intro: "You’ll manage models, settings and accounts on this workstation.", action: "Create administrator account" },
  join: { title: "Join DeskLoom", intro: "Use the exact email and private code from your administrator. Choose your own password. Your invitation lasts 24 hours.", action: "Create account" },
  reset: { title: "Reset your password", intro: "Use a private recovery code from the person who manages this workstation. Changing your password signs out all sessions.", action: "Reset password" },
};

function AccessForm({ first }: { first: boolean }) {
  const { login, isLoading } = useAuth();
  const [path, setPath] = useState<SetupPath>();
  const [mode, setMode] = useState<Mode>(first ? "setup" : "login");
  const [attempt, setAttempt] = useState(0);
  const [email, setEmail] = useState("");
  const [success, setSuccess] = useState<Enrollment>();
  const [error, setError] = useState("");
  const [factor, setFactor] = useState(false);
  const [saving, setSaving] = useState(false);
  const busy = saving || isLoading;
  const signingIn = mode === "login";
  const create = mode === "setup" || mode === "join";
  const { title, intro, action } = copy[mode];

  function change(next: Mode) {
    setMode(next);
    setEmail("");
    setFactor(false);
    setSuccess(undefined);
    setError("");
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const data = new FormData(event.currentTarget);
    const address = String(data.get("email")).trim();
    const password = String(data.get("password"));
    setError("");
    setSaving(true);
    try {
      if (mode === "login") {
        const guide = success === "setup" ? path : success === "join" ? "member" : undefined;
        await login(address, password, address === email ? guide : undefined,
          factor ? String(data.get("verification_code")).trim() : undefined);
      } else {
        if (Array.from(password.trim()).length < 15) return setError("Use at least 15 characters excluding surrounding spaces.");
        if (password !== data.get("confirm")) return setError("The passwords don’t match. Please enter them again.");
        const code = String(data.get("code")).trim();
        if (!/^[a-zA-Z0-9_-]{43}$/.test(code)) return setError("Paste the full 43-character code.");
        await accounts.enroll(mode, { email: address, password, code, ...(create ? { name: String(data.get("name")).trim() } : {}) });
        setEmail(address);
        setSuccess(mode);
        setMode("login");
      }
    } catch (err) {
      if (isAxiosError(err) && err.response?.data?.detail === "Second factor required.") {
        setFactor(true);
      } else {
        setError(accountMessage(err));
      }
    } finally {
      setSaving(false);
    }
  }

  if (mode === "setup" && !path) return <SetupChoice choose={setPath}/>;

  return <form key={`${mode}-${attempt}`} onSubmit={submit} className="space-y-5">
    {!signingIn && <button type="button" onClick={() => {
      if (mode === "setup") setPath(undefined);
      change(mode === "setup" ? "setup" : "login");
    }} disabled={busy} className="wb-link inline-flex items-center gap-2">
      <ArrowLeft size={15}/>{mode === "setup" ? "Change setup choice" : "Back to sign in"}</button>}
    <div>
      {mode === "setup" && <p className="wb-kicker mb-2">{path === "team" ? "Team setup" : "Personal setup"}</p>}
      <h1 className="text-3xl font-semibold tracking-tight">{title}</h1>
      <p className="wb-muted mt-2 leading-6">{intro}</p>
    </div>
    {success && <p role="status" className="rounded-xl p-3 bg-[var(--tint)] text-[var(--accent)]">
      {success === "reset" ? "Password updated. Sign in with your new password." :
        "Account created. Sign in to get started."}</p>}
    {mode === "setup" && <div className="p-4 space-y-2 rounded-xl bg-[var(--tint)] leading-5">
      <p className="font-medium flex gap-2 items-center"><KeyRound size={16}/>Get a setup code</p>
      <p>In a private terminal, run this from the backend folder on this computer.</p>
      <code className="block text-xs select-all">uv run python -m database.accounts setup</code>
      <p className="text-xs">The code expires in 15 minutes. Keep it private.</p>
    </div>}
    {mode === "reset" && <details className="wb-muted text-sm">
      <summary className="cursor-pointer wb-link">I manage this workstation</summary>
      <p className="my-2">From the backend folder, run the following command and enter your account email. Use the code within 15 minutes.</p>
      <code className="block text-xs select-all">uv run python -m database.accounts reset</code>
    </details>}
    {create && <label className="block font-medium">Full name
      <input className="wb-input mt-2 h-12 font-normal" required name="name" autoComplete="name" maxLength={100}/>
    </label>}
    <label className="block font-medium">Email address
      <input className="wb-input mt-2 h-12 font-normal" required type="email" name="email" placeholder="you@example.com"
        defaultValue={email} autoComplete="username" maxLength={254}/>
    </label>
    {!signingIn && <label className="block font-medium">
      {mode === "join" ? "Invitation code" : mode === "setup" ? "Setup code" : "Recovery code"}
      <input className="wb-input mt-2 h-12 font-normal" type="password" autoComplete="one-time-code" name="code" required maxLength={100}/>
    </label>}
    <PasswordField name="password" current={signingIn} label={signingIn ? "Password" : "New password"}/>
    {factor && <div>
      <label className="block font-medium">Verification code
        <input autoFocus className="wb-input mt-2 h-12" type="password" name="verification_code"
          autoComplete="one-time-code" required maxLength={40} aria-describedby="factor-help"/>
      </label>
      <p id="factor-help" className="wb-muted mt-2">Use a fresh six-digit authenticator code or a single-use backup code.</p>
      <button type="button" className="wb-link mt-2" disabled={busy} onClick={() => { setAttempt(value => value + 1); change("login"); }}>Use another account</button>
    </div>}
    {!signingIn && <label className="block font-medium">Confirm password
      <input className="wb-input mt-2 h-12 font-normal" type="password" name="confirm" autoComplete="new-password" required maxLength={1024}/>
    </label>}
    {signingIn && <div className="text-right">
      <button className="wb-link text-sm" type="button" disabled={busy} onClick={() => change("reset")}>Forgot password?</button>
    </div>}
    {error && <p role="alert" className="text-rose-600 dark:text-rose-300">{error}</p>}
    <button className="wb-button wb-primary w-full min-h-12" disabled={busy}>{busy ? "Please wait…" : action} <ArrowRight size={17}/></button>
    {signingIn && <div className="border-t border-[var(--line)] pt-5 text-center">
      <span className="wb-muted">Have an invitation code? </span>
      <button type="button" disabled={busy} onClick={() => change("join")} className="wb-link">Create account</button>
      <p className="wb-muted text-xs mt-2 leading-5">For a team invitation, sign in and open Workspaces.</p>
    </div>}
  </form>;
}

export default function LoginPage() {
  const { isAuthenticated } = useAuth();
  const [first, setFirst] = useState<boolean | null>();
  useEffect(() => {
    const request = new AbortController();
    if (!isAuthenticated) accounts.needsSetup(request.signal)
      .then(value => { if (!request.signal.aborted) setFirst(value); })
      .catch(() => { if (!request.signal.aborted) setFirst(null); });
    return () => request.abort();
  }, [isAuthenticated]);

  return <main className="grid w-full min-h-dvh bg-[var(--surface)] lg:grid-cols-2">
    <section className="flex flex-col py-6 px-6 sm:px-12 lg:px-14 min-w-0">
      <div className="flex items-center justify-between"><Brand/><ThemeToggle/></div>
      <div className="m-auto w-full max-w-[400px] py-10 text-sm wrap-anywhere">
        {isAuthenticated ? <Link className="wb-button wb-primary" href="/agents">Continue to DeskLoom <ArrowRight size={17}/></Link> :
          first === undefined ? <p role="status">Checking this installation…</p> :
          first === null ? <div className="space-y-4">
            <h1 className="text-2xl font-semibold">DeskLoom is unavailable</h1>
            <p role="alert">Check that the local API is running, then try again.</p>
            <button className="wb-button" onClick={() => window.location.reload()}>Try again</button>
          </div> : <AccessForm first={first}/>}
        {!isAuthenticated && <div className="mt-6 text-center">
          <DemoLink/>
          <p className="wb-muted text-xs mt-2">Explore with sample data. No account needed.</p>
        </div>}
      </div>
    </section>
    <section className="hidden lg:flex flex-col justify-center bg-[#083639] text-white m-4 ml-0 rounded-3xl overflow-hidden py-8">
      <WorkspaceArt/>
      <div className="w-4/5 mx-auto max-w-[470px] pt-4 pb-6">
        <p className="text-teal-200 flex items-center gap-2 uppercase text-xs tracking-[.16em] font-semibold mb-4">
          <ShieldCheck size={16}/> Local-first AI workspace
        </p>
        <h2 className="text-3xl xl:text-4xl font-medium leading-tight tracking-tight">Your agents, on your terms.</h2>
        <p className="text-teal-50/80 mt-4 max-w-md leading-relaxed">Run models on this computer, connect the sources you choose and review what your agents produce.</p>
      </div>
    </section>
  </main>;
}
