import type { WorkProvider } from "./work-sources";
import { apiClient } from "./client";

export interface Connection {
  id: string;
  alias: string;
  available: boolean;
  provider: "local_notes";
}

export interface AccessCheck {
  status: "ok" | "missing" | "limited" | "folder" | "setup" | "reauthorize" | "retry" |
    "testing" | "offline" | "tools" | "denied";
  missing: number;
  checked_at: string;
  next_run_at: string | null;
}

export interface Grant {
  provider: WorkProvider | "uploads" | "calendar" | "github" | "gmail" | "local_notes" | "notion" | "drive";
  version: string;
  agent_id: string;
  connection_id: string;
  resources: string[];
  actions: string[];
}

export interface Catalog {
  owner: string;
  testing: boolean;
  connections: Connection[];
  agents: { id: string; name: string; has_tools: boolean; next_run_at: string | null }[];
  grants: Grant[];
  providers: { id: "local_notes"; aliases: string[]; max_grant: number }[];
}

export interface Inventory {
  notes: { id: string; title: string }[];
  limited: boolean;
}

export interface Source {
  connection_id: string;
  title: string;
  note_id: string;
  revision: string;
  line_start: number;
  line_end: number;
}

export const connections = {
  async list(signal: AbortSignal) {
    return (await apiClient.get<Catalog>("/connections", { signal })).data;
  },
  async check(grant: Grant, signal: AbortSignal) {
    const path = `/connections/${grant.connection_id}/grants/${grant.agent_id}/check`;
    return (await apiClient.post<AccessCheck>(path, { version: grant.version }, { signal })).data;
  },
  async connect(alias: string) {
    return (await apiClient.post<{ id: string }>("/connections", { provider: "local_notes", alias })).data;
  },
  disconnect: (id: string) => apiClient.delete(`/connections/${id}`),
  async notes(id: string, signal: AbortSignal) {
    return (await apiClient.get<Inventory>(`/connections/${id}/notes`, { signal })).data;
  },
  async preview(source: Source, signal: AbortSignal) {
    const path = `/connections/${source.connection_id}/notes/${source.note_id}`;
    return (await apiClient.get<{ text: string; truncated: boolean }>(path, {
      signal, params: { revision: source.revision, line: source.line_start },
    })).data;
  },
  save: (id: string, agent: string, resources: string[], read: boolean) =>
    apiClient.put(`/connections/${id}/grants/${agent}`, { resources, read }),
  revoke: (id: string, agent: string) => apiClient.delete(`/connections/${id}/grants/${agent}`),
};
