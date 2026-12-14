import { useEffect, useState } from "react";
import { isAxiosError } from "axios";
import { MailPlus, Save } from "lucide-react";
import { useToast } from "@/context/toast-context";
import { automation, type Workflow, type Template } from "@/lib/api/automation";
import { connections, type Catalog } from "@/lib/api/connections";
import { accountError } from "@/lib/api/account";
import { formatDateTime } from "@/lib/utils/date";

const empty: Template = { recipient: "", subject: "", body: "{{result}}", scheduled: false };

function Editor({ agent, review }: { agent: string; review: () => void }) {
  const [data, setData] = useState<Workflow | null>();
  const [form, setForm] = useState<Template>(empty);
  const [run, setRun] = useState("");
  const [revision, setRevision] = useState(0);
  const [busy, setBusy] = useState(false);
  const { toast } = useToast();

  useEffect(() => {
    const controller = new AbortController();
    automation.workflow(agent, controller.signal).then(result => {
      if (controller.signal.aborted) return;
      setData(result);
      setForm(result.versions[0]?.template ?? empty);
    }).catch(() => { if (!controller.signal.aborted) setData(null); });
    return () => controller.abort();
  }, [agent, revision]);

  if (!data) return <p role="status">{data === null ? "Could not load workflow." : "Loading workflow…"}</p>;
  const saved = data.versions[0];
  const version = saved?.version ?? 0;
  const changed = !saved || (Object.keys(form) as (keyof Template)[]).some(k => form[k] !== saved.template[k]);
  const valid = form.body.split("{{result}}").length === 2 && form.subject.trim() && form.recipient.trim();

  async function save() {
    setBusy(true);
    try {
      await automation.save(agent, version, form);
      toast.success("Workflow v" + (version + 1) + " saved");
      setData(undefined);
      setRevision(n => n + 1);
    } catch (err) {
      toast.error(isAxiosError(err) && err.response?.status === 422
        ? "Use one plain email address and a subject without surrounding spaces or encoded headers."
        : accountError(err));
    } finally {
      setBusy(false);
    }
  }

  async function prepare() {
    setBusy(true);
    try {
      await automation.draft(agent, version, run);
      review();
    } catch (err) {
      toast.error(accountError(err));
    } finally {
      setBusy(false);
    }
  }

  return <>
    <form className="space-y-4" onSubmit={e => { e.preventDefault(); if (changed && valid && !busy) void save(); }}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-semibold">{version ? `Workflow v${version}` : "New workflow"}</h3>
        {data.versions.length > 1 && <select className="wb-input max-w-60" aria-label="Copy a saved version" value=""
          onChange={e => { const prior = data.versions.find(v => v.version === Number(e.target.value)); if (prior) setForm(prior.template); }}>
          <option value="">Copy a saved version</option>
          {data.versions.map(v => <option key={v.version} value={v.version}>v{v.version} · {formatDateTime(v.created_at)}</option>)}
        </select>}
      </div>
      <label className="block font-medium">Recipient
        <input className="wb-input mt-2 font-normal" required type="email" maxLength={254} value={form.recipient}
          placeholder="name@example.org" onChange={e => setForm({ ...form, recipient: e.target.value })}/>
      </label>
      <label className="block font-medium">Subject
        <input className="wb-input mt-2 font-normal" required maxLength={180} value={form.subject}
          onChange={e => setForm({ ...form, subject: e.target.value })}/>
      </label>
      <label className="block font-medium">Message template
        <textarea className="wb-input mt-2 font-normal min-h-32" required maxLength={4000} value={form.body}
          onChange={e => setForm({ ...form, body: e.target.value })}/>
      </label>
      <p className="wb-muted text-xs">Include <code>{"{{result}}"}</code> once for the full run answer. Maximum draft length is 32,000 characters.</p>
      <label className="flex gap-2 items-start">
        <input type="checkbox" className="mt-1" checked={form.scheduled} onChange={e => setForm({ ...form, scheduled: e.target.checked })}/>
        Prepare a draft after each successful scheduled run
      </label>
      {version > 0 && changed && <p role="status">Saving replaces pending drafts for this agent. Approved drafts remain in History.</p>}
      <button className="wb-button" disabled={!valid || busy || !changed}><Save size={15}/>Save version</button>
    </form>
    {saved && !changed && <div className="border-t border-[var(--line)] pt-5 space-y-4">
      <label className="block font-medium">Completed run
        <select className="wb-input mt-2 font-normal" value={run} onChange={e => setRun(e.target.value)}>
          <option value="">{data.runs.length ? "Choose a recent result" : "No completed runs yet"}</option>
          {data.runs.map(r => <option key={r.id} value={r.id}>{formatDateTime(r.at)} · {r.preview}</option>)}
        </select>
      </label>
      <button className="wb-button wb-primary" disabled={busy || !run} onClick={prepare}><MailPlus size={16}/>Prepare draft</button>
    </div>}
  </>;
}

export function DraftWorkflow({ review }: { review: () => void }) {
  const [catalog, setCatalog] = useState<Catalog | null>();
  const [agent, setAgent] = useState("");
  useEffect(() => {
    const request = new AbortController();
    connections.list(request.signal).then(result => { if (!request.signal.aborted) setCatalog(result); })
      .catch(() => { if (!request.signal.aborted) setCatalog(null); });
    return () => request.abort();
  }, []);
  return <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_18rem] items-start">
    <section className="wb-panel min-w-0 p-5 sm:p-6 space-y-5">
      <h2 className="font-semibold text-lg">Email draft workflow</h2>
      <label className="block font-medium">Agent
        <select className="wb-input mt-2 font-normal" value={agent} onChange={e => setAgent(e.target.value)}>
          <option value="">{catalog === null ? "Agents unavailable" : "Choose an agent"}</option>
          {catalog?.agents.map(a => <option key={a.id} value={a.id}>{a.name}</option>)}
        </select>
      </label>
      {agent && <Editor key={agent} agent={agent} review={review}/>}
    </section>
    <aside className="wb-panel p-5 space-y-3 leading-6">
      <h3 className="font-semibold">Local drafts only</h3>
      <p>Choose one of the last ten completed runs or use the agent’s existing schedule.</p>
      <p>Review the exact message within 24 hours. Approval unlocks a download for your email app.</p>
      <p className="wb-muted">No mailbox access is required. Check for private information before sharing.</p>
    </aside>
  </div>;
}
