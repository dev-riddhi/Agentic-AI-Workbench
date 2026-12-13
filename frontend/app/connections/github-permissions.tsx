import { useState } from "react";
import { BookMarked, LockKeyhole, Search } from "lucide-react";
import { useToast } from "@/context/toast-context";
import { accountError } from "@/lib/api/account";
import { github, type RepositoryList } from "@/lib/api/github";
import type { Catalog, Grant } from "@/lib/api/connections";
import { SaveAccess, type Companion } from "./save-access";
import { schedule } from "./agent-access";

function selection(grant?: Grant) {
  return {
    days: Number(grant?.resources[0]?.split("/")[0] ?? 1),
    descriptions: grant?.actions.includes("github_read") ?? false,
    keys: grant?.resources.map(ref => ref.split("/")[1]) ?? [],
  };
}

export function githubSummary(grant: Grant) {
  return summary(selection(grant));
}

function summary({ days, descriptions, keys }: ReturnType<typeof selection>) {
  return `${keys.length} selected · Last ${days === 1 ? "24 hours" : days + " days"} · ${descriptions ? "With descriptions" : "Metadata only"}`;
}

export function GitHubPermissions({ id, agent, grant, list, reload, companion }: {
  companion?: Companion;
  id: string; agent: Catalog["agents"][number]; grant?: Grant; list: RepositoryList; reload: () => void;
}) {
  const { toast } = useToast();
  const [choice, setChoice] = useState(() => selection(grant));
  const [saving, setSaving] = useState(false);
  const [filter, setFilter] = useState("");
  const keys = choice.keys.filter(key => list.entries.some(repo => repo.key === key));
  const visible = list.entries.filter(repo => repo.name.toLowerCase().includes(filter.trim().toLowerCase()));

  async function save() {
    setSaving(true);
    try {
      await github.save(id, agent.id, keys, choice.days, choice.descriptions, grant?.version, companion?.grant.version);
      toast.success(`GitHub access saved for ${agent.name}`);
      reload();
    } catch (error) {
      toast.error(accountError(error));
      setSaving(false);
    }
  }

  if (!list.entries.length) return <p role="status" className="wb-muted">No accessible repositories. Install the GitHub App on selected repositories and refresh Connections.</p>;

  return <>
    <p className="wb-muted text-xs">{schedule(agent)} · Applies to manual and scheduled runs.</p>
    <fieldset>
      <legend className="font-medium w-full mb-2">Repositories
        <span className="float-right wb-muted font-normal text-xs">{keys.length} of 3 selected</span>
      </legend>
      <div className="border border-[var(--line)] rounded-xl overflow-hidden">
        <label className="flex items-center gap-2 px-3 bg-[var(--canvas)]">
          <Search size={16} className="wb-muted shrink-0"/>
          <input type="search" className="min-w-0 flex-1 py-3" placeholder="Filter repositories"
            aria-label="Filter repositories" value={filter} onChange={e => setFilter(e.target.value)}/>
        </label>
        <div className="max-h-56 overflow-auto">
          {!visible.length && <p className="wb-muted p-3">No matching repositories.</p>}
          {visible.map(repo => {
            const checked = keys.includes(repo.key);
            const Icon = repo.private ? LockKeyhole : BookMarked;
            return <label key={repo.key} className="flex gap-3 items-center cursor-pointer p-3 border-t border-[var(--line)] has-checked:bg-[var(--tint)]">
              <input type="checkbox" checked={checked} className="size-4 shrink-0 accent-teal-700"
                disabled={!checked && keys.length >= 3}
                onChange={() => setChoice({ ...choice, keys: checked ? choice.keys.filter(k => k !== repo.key) : [...choice.keys, repo.key] })}/>
              <Icon size={15} className="shrink-0 wb-muted"/>
              <span className="flex-1 min-w-0 wrap-anywhere">{repo.name}</span>
              <span className="text-xs wb-muted">{repo.private ? "Private" : "Public"}</span>
            </label>;
          })}
        </div>
      </div>
      {!!keys.length && <p className="mt-2 text-xs wb-muted wrap-anywhere">
        {keys.map((key, index) => `${index + 1}. ${list.entries.find(repo => repo.key === key)?.name}`).join(" · ")}
      </p>}
      {list.limited && <p className="wb-muted mt-2">Partial list. Check which repositories the GitHub App can access.</p>}
      {choice.keys.length !== keys.length && <p role="alert" className="mt-2">Some repositories changed or became unavailable. Saving removes unavailable selections.</p>}
    </fieldset>
    <label className="block font-medium">Recently updated
      <select className="wb-input mt-2 font-normal" value={choice.days}
        onChange={e => setChoice({ ...choice, days: Number(e.target.value) })}>
        <option value={1}>Last 24 hours</option>
        <option value={7}>Last 7 days</option>
        <option value={30}>Last 30 days</option>
      </select>
    </label>
    <div className="flex flex-wrap gap-4 items-end justify-between">
      <fieldset className="flex flex-wrap gap-3">
        <legend className="font-medium mb-2">Permission</legend>
        {[false, true].map(descriptions => <label key={String(descriptions)} className="flex items-center gap-2">
          <input type="radio" name="github-mode" className="accent-teal-700" checked={choice.descriptions === descriptions}
            onChange={() => setChoice({ ...choice, descriptions })}/>
          {descriptions ? "Include descriptions" : "Metadata only"}
        </label>)}
      </fieldset>
    </div>
    <SaveAccess key={companion?.grant.version} choice={JSON.stringify(choice)} companion={companion}
      current={"GitHub · " + summary({ ...choice, keys })}
      names={keys.map(key => list.entries.find(item => item.key === key)!.name)}
      saving={saving} save={save}/>
  </>;
}
