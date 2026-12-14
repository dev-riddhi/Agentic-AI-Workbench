import { useState } from "react";
import { Bot, Copy, Play, Plus } from "lucide-react";
import { agentsApi } from "@/lib/api/agents";
import { teams, problem, type Definition, type Team, type SharedAgent } from "@/lib/api/teams";
import { useToast } from "@/context/toast-context";
import { ConfirmAction, type Operation } from "./people";

function Editor({ team, agent, done, cancel }: {
  team: Team; agent?: SharedAgent; done: (id: string) => void; cancel: () => void;
}) {
  const [draft, setDraft] = useState<Definition>({ name: agent?.name ?? "", instructions: agent?.instructions ?? "" });
  const [personal, setPersonal] = useState<(Definition & { id: string })[]>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [more, setMore] = useState(true);

  async function load() {
    setBusy(true);
    try {
      const rows = await agentsApi.getAgents(personal?.length ?? 0, 100);
      setPersonal(old => [...(old ?? []), ...rows.map(({ id, name, instructions }) => ({ id, name, instructions }))]);
      setMore(rows.length === 100);
      if (!rows.length) setError("No more personal agents.");
    } catch (err) { setError(problem(err)); }
    finally { setBusy(false); }
  }

  return <form className="wb-panel p-5 sm:p-6 space-y-4" onSubmit={async e => {
    e.preventDefault();
    setBusy(true);
    try {
      const result = await teams.save(team.id, draft, agent);
      done(agent?.id ?? result.data.id);
    } catch (err) { setError(problem(err)); }
    finally { setBusy(false); }
  }}>
    <h2 className="text-lg font-semibold">{agent ? "Edit shared agent" : "New shared agent"}</h2>
    <p className="wb-muted">Review the name and instructions before sharing with {team.name}. Remove private details. Tools, files, schedules and credentials stay in your personal workspace.</p>
    {!agent && <div className="flex flex-wrap gap-2">
      {personal && personal.length > 0 && <select className="wb-input" aria-label="Personal agent" defaultValue="" onChange={event => {
        const source = personal.find(item => item.id === event.target.value);
        if (source) { setDraft({ name: source.name, instructions: source.instructions }); setError(""); }
      }}>
        <option value="">Choose a personal agent to copy</option>
        {personal.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select>}
      {more &&
        <button type="button" className="wb-button" disabled={busy} onClick={load}><Copy size={15}/>{personal ? "Load more" : "Copy personal instructions"}</button>}
    </div>}
    <label className="block font-medium">Agent name
      <input name="name" required maxLength={100} value={draft.name} onChange={e => setDraft({ ...draft, name: e.target.value })} className="wb-input mt-2"/>
    </label>
    <label className="block font-medium">Shared instructions
      <textarea aria-label="Shared instructions" name="instructions" required rows={6} maxLength={8000} className="wb-input mt-2" value={draft.instructions}
        onChange={e => setDraft({ ...draft, instructions: e.target.value })}/>
    </label>
    {draft.instructions.length > 8000 && <p role="alert">Shorten the instructions to 8,000 characters.</p>}
    {error && <p role="alert">{error}</p>}
    <div className="flex gap-2 flex-wrap">
      <button disabled={busy || !draft.name.trim() || !draft.instructions.trim() || draft.instructions.length > 8000} className="wb-button wb-primary">
        {agent ? "Save changes" : "Create shared agent"}
      </button>
      <button type="button" className="wb-button" disabled={busy} onClick={cancel}>Cancel</button>
    </div>
  </form>;
}

function Permissions({ team, agent, refresh }: { team: Team; agent: SharedAgent; refresh: () => void }) {
  const [action, setAction] = useState<Operation>();
  const { toast } = useToast();
  const members = team.members.filter(person => person.role === "member");
  return <section className="wb-panel p-5 sm:p-6 space-y-3">
    <h3 className="font-semibold text-base">Agent permissions</h3>
    <p className="wb-muted">Owners and admins have full access. View shows instructions. Run adds local inference. Edit also allows instruction changes.</p>
    {!members.length && <p className="wb-muted">Invite a member in People to assign access.</p>}
    {members.map(person => <label key={person.id} className="flex gap-3 flex-wrap justify-between items-center border-t border-[var(--line)] pt-3">
      <span>{person.name}<span className="block wb-muted text-xs">{person.email}</span></span>
      <select className="wb-input max-w-36" aria-label={`Access for ${person.name}`} value={agent.grants[person.id] ?? "none"}
        onChange={e => {
          const access = e.target.value;
          setAction({
            label: "Change agent access",
            note: `Set ${person.email} to “${e.target.selectedOptions[0].text}” for ${agent.name} in ${team.name}?`,
            perform: async password => {
              await teams.grant(team.id, agent.id, person.id, access, password);
              toast.success("Agent access updated.");
              refresh();
            },
          });
        }}>
        <option value="none">No access</option><option value="view">View</option>
        <option value="run">Run</option><option value="edit">Edit</option>
      </select>
    </label>)}
    {action && <ConfirmAction action={action} dismiss={() => setAction(undefined)}/>}
  </section>;
}

function AgentPanel({ team, agent, refresh, edit }: {
  team: Team; agent: SharedAgent; refresh: () => void; edit: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [answer, setAnswer] = useState("");
  const [error, setError] = useState("");
  const [deleting, setDeleting] = useState(false);
  return <div className="space-y-4">
    <section className="wb-panel overflow-hidden">
      <div className="p-5 sm:p-6 bg-[var(--tint)] space-y-2">
        <div className="flex gap-3 flex-wrap items-center">
          <Bot className="text-[var(--accent)]"/><h2 className="font-semibold text-lg">{agent.name}</h2>
          <span className="wb-kicker">v{agent.revision} · {agent.access}</span>
        </div>
        <p className="whitespace-pre-wrap max-h-60 overflow-auto leading-relaxed">{agent.instructions}</p>
      </div>
      <div className="p-5 sm:p-6 space-y-4">
        {agent.access !== "view" ? <form className="space-y-3" onSubmit={async e => {
          e.preventDefault();
          const prompt = String(new FormData(e.currentTarget).get("prompt")).trim();
          if (!prompt) return;
          setAnswer("");
          setError("");
          setBusy(true);
          try { setAnswer((await teams.run(team.id, agent, prompt)).answer); }
          catch (err) { setError(problem(err)); }
          finally { setBusy(false); }
        }}>
          <label className="block font-medium">Your prompt
            <textarea aria-label="Your prompt" name="prompt" required maxLength={8000} rows={3} className="wb-input mt-2" placeholder="What should this agent work on?"/>
          </label>
          <p className="wb-muted text-xs leading-5">Uses the running local model without tools. Team activity records who ran the agent. Prompts and replies aren’t saved to the team.</p>
          <button disabled={busy} className="wb-button wb-primary"><Play size={15}/>{busy ? "Running…" : "Run shared agent"}</button>
        </form> : <p className="wb-muted">View only. Ask a team manager for permission to run this agent.</p>}
        {error && <p role="alert">{error}</p>}
        {answer && <div role="status" className="whitespace-pre-wrap leading-relaxed p-4 rounded-xl bg-[var(--canvas)]">{answer}</div>}
        {(agent.access === "manage" || agent.access === "edit") && <div className="flex gap-2 border-t border-[var(--line)] pt-4">
          <button className="wb-button" onClick={edit} disabled={busy}>Edit agent</button>
          {agent.access === "manage" && <button className="wb-button" onClick={() => setDeleting(true)} disabled={busy}>Delete agent</button>}
        </div>}
      </div>
    </section>
    {agent.access === "manage" && <Permissions team={team} agent={agent} refresh={refresh}/>}
    {deleting && <ConfirmAction dismiss={() => setDeleting(false)} action={{
      label: "Delete shared agent", note: `Remove ${agent.name} for everyone in ${team.name}? Personal agents are unaffected.`,
      perform: async password => { await teams.remove(team.id, agent.id, password); refresh(); },
    }}/>}
  </div>;
}

export function Agents({ team, refresh }: { team: Team; refresh: () => void }) {
  const [selected, setSelected] = useState("");
  const [mode, setMode] = useState<"read" | "create" | "edit">("read");
  const agent = team.agents.find(a => a.id === selected) ?? team.agents[0];
  const manage = team.role === "owner" || team.role === "admin";
  return <div className="grid gap-4 md:grid-cols-[minmax(13rem,1fr)_minmax(0,2.2fr)] items-start">
    <section className="space-y-2">
      {manage && <button className="wb-button w-full" onClick={() => setMode("create")}><Plus size={16}/>New shared agent</button>}
      {team.agents.map(item => <button key={item.id} onClick={() => { setMode("read"); setSelected(item.id); }}
        aria-pressed={mode !== "create" && item.id === agent?.id}
        className="wb-panel w-full p-4 text-left aria-pressed:border-[var(--accent)] aria-pressed:bg-[var(--tint)]">
        <span className="font-semibold">{item.name}</span>
        <span className="block wb-kicker mt-2">v{item.revision} · {item.access}</span>
      </button>)}
    </section>
    {mode === "edit" && (agent?.id !== selected || !["manage", "edit"].includes(agent.access)) ?
      <p role="alert">Editing access changed. Select an available agent.</p> :
      mode !== "read" && (manage || mode === "edit") ? <Editor key={mode === "edit" ? `#{agent.id}-#{agent.revision}` : mode} team={team} agent={mode === "edit" ? agent : undefined}
      cancel={() => setMode("read")} done={id => { setMode("read"); setSelected(id); refresh(); }}/> :
      agent ? <AgentPanel key={`${agent.id}-${agent.revision}-${agent.access}`} team={team} agent={agent}
        refresh={refresh} edit={() => { setSelected(agent.id); setMode("edit"); }}/> :
        <div className="wb-panel p-8 text-center space-y-3">
          <Bot className="mx-auto text-[var(--accent)]" size={28}/>
          <h2 className="text-lg font-semibold">No shared agents yet</h2>
          <p className="wb-muted">{manage ? "Create a new agent or copy instructions from a personal one." : "A team owner or admin can grant access to an agent."}</p>
        </div>}
  </div>;
}
