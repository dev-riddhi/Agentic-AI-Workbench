import { useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { Copy, KeyRound, LogOut, UserPlus } from "lucide-react";
import { SecurityPanel } from "./security-panel";
import { PasswordField } from "@/components/password-field";
import { useAuth } from "@/context/auth-context";
import { useToast } from "@/context/toast-context";
import { accounts, accountMessage, type Invite } from "@/lib/api/accounts";
import { formatDateTime } from "@/lib/utils/date";

export function AccountPanel() {
  const { user, logout } = useAuth();
  const { toast, confirm } = useToast();
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");

  async function update(event: FormEvent<HTMLFormElement>, change: "name" | "password") {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setBusy(true);
    setProblem("");
    try {
      if (change === "name") {
        await accounts.rename(String(data.get("name")).trim());
        window.location.reload();
      } else {
        const password = String(data.get("password"));
        if (password !== data.get("confirm")) return setProblem("The passwords don’t match.");
        if (Array.from(password.trim()).length < 15) return setProblem("Use at least 15 characters excluding surrounding spaces.");
        await accounts.changePassword(String(data.get("current")), password);
        toast.success("Password changed. Sign in again.");
        await logout();
      }
    } catch (err) {
      setProblem(accountMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function endAll() {
    if (!await confirm({
      title: "Sign out everywhere?", message: "You’ll need to sign in again on every device, including this one.",
      confirmText: "Sign out everywhere", danger: true,
    })) return;
    setBusy(true);
    try {
      await accounts.endSessions();
      await logout();
    } catch (err) {
      toast.error(accountMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return <section className="grid gap-5 items-start lg:grid-cols-2 text-sm">
    <div className="wb-panel p-5 sm:p-6 space-y-5 min-w-0 wrap-anywhere">
      <h2 className="text-lg font-semibold">Your account</h2>
      <div><p>{user?.email}</p><p className="wb-muted mt-1">
        {user?.is_admin ? "Administrator · Manage models, members and shared settings." : "Member · Manage your own agents, documents and connections."}
      </p></div>
      <form className="space-y-4" onSubmit={e => update(e, "name")}>
        <label className="block font-medium">Display name
          <input name="name" required autoComplete="name" defaultValue={user?.name} maxLength={100} className="wb-input h-12 mt-2 font-normal"/>
        </label>
        <button className="wb-button" disabled={busy}>Save name</button>
      </form>
      <div className="pt-4 border-t border-[var(--line)] space-y-4">
        <Link href="/welcome" className="wb-link block">View getting started guide</Link>
        <button className="wb-button" disabled={busy} onClick={endAll}><LogOut size={15}/>Sign out everywhere</button>
      </div>
    </div>
    <form className="wb-panel p-5 sm:p-6 space-y-4 min-w-0" onSubmit={e => update(e, "password")}>
      <h2 className="text-lg font-semibold flex gap-2 items-center"><KeyRound size={18}/>Change password</h2>
      <input hidden autoComplete="username" readOnly value={user?.email ?? ""}/>
      <PasswordField label="Current password" name="current" current/>
      <PasswordField label="New password" name="password"/>
      <label className="block font-medium">Confirm password
        <input type="password" name="confirm" required autoComplete="new-password" maxLength={1024} className="wb-input mt-2 h-12 font-normal"/>
      </label>
      <p className="wb-muted">Changing your password signs you out everywhere and cancels outstanding invitations and password resets. Two-step verification stays enabled.</p>
      {problem && <p role="alert" className="text-rose-600 dark:text-rose-300">{problem}</p>}
      <button className="wb-button wb-primary" disabled={busy}>Change password</button>
    </form>
    <SecurityPanel/>
  </section>;
}

export function Invitations() {
  const { toast } = useToast();
  const [entries, setEntries] = useState<Invite[]>([]);
  const [issued, setIssued] = useState<(Invite & { code: string }) | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    accounts.invitations(controller.signal)
      .then(list => { if (!controller.signal.aborted) setEntries(list); })
      .catch(() => { if (!controller.signal.aborted) setError("Could not list active invitations. Refresh this page."); });
    return () => controller.abort();
  }, []);

  async function invite(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const data = new FormData(form);
    setBusy(true);
    setError("");
    try {
      const result = await accounts.invite(String(data.get("email")).trim(), String(data.get("current")));
      setIssued(result);
      const { id, email, expires_at } = result;
      setEntries(old => [{ id, email, expires_at }, ...old.filter(i => i.email !== email)]);
      form.reset();
    } catch (err) {
      setError(accountMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function withdraw(id: string) {
    setBusy(true);
    try {
      await accounts.revoke(id);
      if (issued?.id === id) setIssued(null);
      setEntries(list => list.filter(i => i.id !== id));
      toast.success("Invitation withdrawn");
    } catch (err) {
      setError(accountMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return <section className="wb-panel p-5 sm:p-6 text-sm space-y-4 wrap-anywhere">
    <h2 className="font-semibold text-base flex gap-2 items-center"><UserPlus size={18}/>Invite a member</h2>
    <p className="wb-muted">This code lets someone create an account and choose their own password. It replaces any earlier code for that email. To share agents, invite their account separately under Workspaces → People.</p>
    <form onSubmit={invite} className="grid items-end gap-4 sm:grid-cols-2 lg:grid-cols-[1fr_1fr_auto]">
      <label className="block font-medium min-w-0">Member email
        <input type="email" name="email" autoComplete="off" required maxLength={254} className="wb-input h-12 mt-2 font-normal"/>
      </label>
      <PasswordField name="current" label="Your administrator password" current/>
      <button className="wb-button wb-primary h-12" disabled={busy}>Create invitation</button>
    </form>
    {error && <p role="alert" className="text-rose-600 dark:text-rose-300">{error}</p>}
    {issued && <div role="status" className="p-4 rounded-xl bg-[var(--tint)] space-y-3">
      <p>Share this one-time code privately with <strong>{issued.email}</strong>. It expires in 24 hours. DeskLoom does not send an email.</p>
      <code className="select-all block" aria-label="Invitation code">{issued.code}</code>
      <div className="flex flex-wrap gap-2">
        <button className="wb-button" onClick={async () => {
          try { await navigator.clipboard.writeText(issued.code); toast.success("Code copied"); }
          catch { toast.error("Select the code and copy it manually."); }
        }}><Copy size={15}/>Copy code</button>
        <button className="wb-button" onClick={() => setIssued(null)}>Hide code</button>
      </div>
    </div>}
    {entries.length > 0 && <div className="space-y-3">
      <h3 className="wb-kicker">Pending invitations</h3>
      {entries.map(entry => <div key={entry.id} className="flex flex-wrap gap-3 items-center justify-between">
        <div>{entry.email}<p className="text-xs wb-muted">Expires {formatDateTime(entry.expires_at)}</p></div>
        <button className="wb-button" onClick={() => withdraw(entry.id)} disabled={busy}>Withdraw</button>
      </div>)}
    </div>}
  </section>;
}
