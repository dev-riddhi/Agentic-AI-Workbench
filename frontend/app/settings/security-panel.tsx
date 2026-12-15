import Image from "next/image";
import { useEffect, useState, type FormEvent } from "react";
import { PasswordField } from "@/components/password-field";
import { useAuth } from "@/context/auth-context";
import { accountMessage } from "@/lib/api/accounts";
import { apiClient } from "@/lib/api/client";
import { formatDateTime } from "@/lib/utils/date";

type Overview = {
  enabled: boolean;
  configured: boolean;
  remaining: number;
  sessions: { id: string; client: string; current: boolean; expires_at: string }[];
  history: { id: number; client: string; action: string; created_at: string }[];
};
type Enrollment = { secret: string; qr: string };
const path = "/users/me/security";
const labels = {
  setup: "Set up authenticator", enable: "Enable verification",
  replace: "Replace backup codes", disable: "Disable verification",
};

export function SecurityPanel() {
  const { user } = useAuth();
  const [info, setInfo] = useState<Overview>();
  const [action, setAction] = useState<keyof typeof labels>();
  const [setup, setSetup] = useState<Enrollment>();
  const [codes, setCodes] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");

  async function refresh(signal?: AbortSignal) {
    await apiClient.get<Overview>(path, { signal })
      .then(({ data }) => { if (!signal?.aborted) setInfo(data); })
      .catch(() => {
        if (!signal?.aborted) setProblem("Could not load security information. Reload this page to try again.");
      });
  }
  useEffect(() => {
    const request = new AbortController();
    void refresh(request.signal);
    return () => request.abort();
  }, []);

  async function update(operation: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    setProblem("");
    try {
      await operation();
    } catch (error) {
      setProblem(accountMessage(error));
    } finally {
      setBusy(false);
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!action) return;
    const data = new FormData(event.currentTarget);
    const current_password = data.get("current");
    void update(async () => {
      if (action === "setup") {
        setSetup((await apiClient.post<Enrollment>(path + "/setup", { current_password })).data);
        setAction("enable");
        return;
      }
      const response = await apiClient.post<{ codes: string[] }>(path + "/factor/" + action, {
        current_password, code: data.get("code"),
      });
      setSetup(undefined);
      setCodes(response.data.codes);
      setAction(undefined);
      await refresh();
    });
  }

  return <section aria-label="Account security" className="lg:col-span-2 wb-panel space-y-5 p-5 sm:p-6 wrap-anywhere">
    <h2 className="text-lg font-semibold">Two-step verification</h2>
    {problem && <p role="alert" className="text-rose-600 dark:text-rose-300">{problem}</p>}
    {info && <>
      <p role="status">{info.enabled ? `On · ${info.remaining} backup codes left` :
        "Off. Add an authenticator app to protect your next sign-in."}</p>
      {!info.configured && <p className="wb-muted">
        {user?.is_admin ? "Configure WORKBENCH_MFA_KEY on the API server before setup." :
          "Ask your administrator to configure the authenticator key."}
        {info.enabled && " Use a backup code while the key is unavailable."}
      </p>}
      {codes.length > 0 ? <div className="space-y-4">
        <p>Save these single-use backup codes in a secure place. You won’t see them again.</p>
        <ul aria-label="Backup codes" className="grid sm:grid-cols-2 gap-2 font-mono select-all bg-[var(--tint)] p-4 rounded-xl">
          {codes.map(code => <li key={code}>{code}</li>)}
        </ul>
        <button className="wb-button" onClick={() => setCodes([])}>Hide backup codes</button>
      </div> : action ? <form key={action} onSubmit={submit} className="max-w-md space-y-4">
        {setup && <>
          <p>Scan with your authenticator app or enter the secret manually. Confirm within 10 minutes.</p>
          <Image src={setup.qr} width={240} height={240} unoptimized alt="Authenticator setup QR code"/>
          <code className="block select-all">{setup.secret}</code>
        </>}
        <PasswordField name="current" label="Confirm your password" current/>
        {action !== "setup" && <>
          <label className="block">{setup ? "Authenticator code" : "Authenticator or backup code"}
            <input className="wb-input mt-2" name="code" required autoComplete="one-time-code"
              type="password" maxLength={setup ? 6 : 40}/>
          </label>
          <p className="wb-muted">This signs out all other sessions. {action !== "enable" && "Old backup codes will stop working."}</p>
        </>}
        <div className="flex gap-3 flex-wrap">
          <button disabled={busy} className="wb-button wb-primary">{labels[action]}</button>
          <button type="button" disabled={busy} className="wb-button" onClick={() => {
            setAction(undefined); setSetup(undefined); setProblem("");
          }}>Cancel</button>
        </div>
      </form> : <div className="flex flex-wrap gap-3">
        {(info.enabled ? (["replace", "disable"] as const) : info.configured ? (["setup"] as const) : []).map(key =>
          <button key={key} className="wb-button" disabled={busy} onClick={() => setAction(key)}>{labels[key]}</button>)}
      </div>}
      <h2 className="text-lg font-semibold">Active sessions</h2>
      {info.sessions.map(item => <div key={item.id} className="flex flex-wrap justify-between items-center gap-2">
        <div>{item.client} {item.current && "· This session"}
          <p className="wb-muted">Expires {formatDateTime(item.expires_at)}</p>
        </div>
        {!item.current && <button className="wb-button" disabled={busy} onClick={() => update(async () => {
          await apiClient.delete(path + "/sessions/" + item.id);
          await refresh();
        })}>Sign out session</button>}
      </div>)}
      <details>
        <summary className="cursor-pointer font-semibold">Recent security activity</summary>
        {info.history.length === 0 && <p>No activity yet.</p>}
        {info.history.map(item => <p key={item.id} className="mt-3">{item.action} · {item.client}
          <span className="wb-muted block">{formatDateTime(item.created_at)}</span></p>)}
      </details>
    </>}
  </section>;
}
