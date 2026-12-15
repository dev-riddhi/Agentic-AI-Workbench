import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { PasswordField } from "@/components/password-field";
import { useToast } from "@/context/toast-context";
import { teams, problem, type Team, type Person } from "@/lib/api/teams";
import { formatDateTime } from "@/lib/utils/date";

export type Operation = { label: string; note: string; perform: (password: string) => Promise<unknown> };

export function ConfirmAction({ action, dismiss }: { action: Operation; dismiss: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => { ref.current?.showModal(); }, []);
  return <dialog ref={ref} onClose={dismiss} aria-labelledby="confirm-action" onCancel={e => { if (busy) e.preventDefault(); }}
    className="wb-panel m-auto w-[min(26rem,92vw)] p-6 text-inherit backdrop:bg-black/60">
    <form className="space-y-4 wrap-anywhere" onSubmit={async e => {
      e.preventDefault();
      const password = String(new FormData(e.currentTarget).get("current"));
      e.currentTarget.reset();
      setBusy(true);
      try { await action.perform(password); dismiss(); }
      catch (err) { setError(problem(err)); setBusy(false); }
    }}>
      <h2 id="confirm-action" className="text-lg font-semibold">{action.label}</h2>
      <p>{action.note}</p>
      <PasswordField name="current" label="Your current password" current/>
      {error && <p role="alert">{error}</p>}
      <div className="flex flex-wrap gap-2 justify-end">
        <button className="wb-button" type="button" disabled={busy} onClick={dismiss}>Cancel</button>
        <button className="wb-button wb-primary" disabled={busy}>Confirm</button>
      </div>
    </form>
  </dialog>;
}

export function People({ team, refresh }: { team: Team; refresh: () => void }) {
  const [action, setAction] = useState<Operation>();
  const { toast } = useToast();
  const router = useRouter();
  const owner = team.role === "owner";
  const manager = owner || team.role === "admin";

  function change(person: Person, operation: string, label: string, note: string) {
    return <button className="wb-button" onClick={() => setAction({
      label, note: `${person.email || person.name} · ${note}`,
      perform: async password => {
        await teams.change(team.id, person.id, operation, password);
        if (person.mine) router.replace("/workspaces");
        else refresh();
      },
    })}>{label}</button>;
  }

  return <div className="space-y-4">
    {manager && <form className="wb-panel p-5 space-y-3" onSubmit={e => {
      e.preventDefault();
      const form = e.currentTarget;
      const email = String(new FormData(form).get("email")).trim();
      setAction({ label: "Invite member", note: `Invite ${email} to ${team.name}? They will see your email and have 24 hours to join.`,
        perform: async password => {
          await teams.invite(team.id, email, password);
          toast.success("Invitation ready in their Workspaces page.");
          form.reset();
          refresh();
        },
      });
    }}>
      <h2 className="text-lg font-semibold">Invite a member</h2>
      <p className="wb-muted">Invitations appear in Workspaces for existing accounts. New here? Ask the installation administrator to invite them in Settings → Members first. Grant access to each agent after they join.</p>
      <div className="flex gap-3 flex-wrap items-end">
        <label className="flex-1 min-w-40 font-medium">Account email
          <input className="wb-input mt-2" autoComplete="off" type="email" name="email" required maxLength={254}/>
        </label>
        <button className="wb-button wb-primary">Invite member</button>
      </div>
    </form>}
    <section className="wb-panel p-5 space-y-4">
      <h2 className="font-semibold text-lg">Team members</h2>
      <p className="wb-muted">Owners and admins manage shared agents. Only the owner can change roles or transfer ownership.</p>
      {team.members.map(person => {
        const pending = person.role === "pending";
        const removable = person.role !== "owner" && (owner || person.mine || (manager && person.role !== "admin"));
        return <div key={person.id} className="flex flex-wrap items-center justify-between gap-3 border-t border-[var(--line)] pt-4">
          <div>
            <p className="font-semibold">{person.name}{person.mine && " (you)"} · <span className="capitalize">{person.role}</span></p>
            {person.email && <p className="wb-muted">{person.email}</p>}
            {pending && <p className="wb-muted text-xs">Expires {formatDateTime(person.expires_at)}</p>}
          </div>
          <div className="flex gap-2 flex-wrap">
            {owner && !person.mine && !pending && <>
              {person.role === "member" ? change(person, "admin", "Make admin", "Give access to every agent, team membership controls and activity history.") :
                change(person, "member", "Make member", "Clear management rights, agent permissions and invitations issued by this person.")}
              {change(person, "transfer", "Transfer ownership", "This person will control the team. You will become an admin.")}
            </>}
            {removable && change(person, "remove", pending ? "Withdraw" : person.mine ? "Leave team" : "Remove",
              pending ? "Cancel this invitation." : "End this membership and revoke shared agent permissions.")}
          </div>
        </div>;
      })}
    </section>
    {owner && <button className="wb-button text-rose-700 dark:text-rose-300" onClick={() => setAction({
      label: "Close team", note: `Permanently delete ${team.name}, all shared agents, pending invitations and team history. Remove other active members first.`,
      perform: async password => { await teams.close(team.id, password); router.replace("/workspaces"); },
    })}>Close team</button>}
    {action && <ConfirmAction action={action} dismiss={() => setAction(undefined)}/>}
  </div>;
}
