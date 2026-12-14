import { isAxiosError } from "axios";
import { apiClient } from "./client";

export type Role = "owner" | "admin" | "member" | "pending";
export type Access = "view" | "run" | "edit" | "manage";
export type TeamRef = {
  id: string; name: string; role: Role; membership: string; expires_at: string | null; invited_by: string | null;
};
export type Person = {
  id: string; user_id: string | null; name: string; role: Role; email: string | null; mine: boolean; expires_at: string | null;
};
export type Definition = { name: string; instructions: string };
export type SharedAgent = Definition & { id: string; revision: number; access: Access; grants: Record<string, Access> };
export type Team = { id: string; name: string; role: Role; members: Person[]; agents: SharedAgent[] };
export type EventPage = {
  next: number | null;
  items: { id: number; actor: string; actor_id: string; target: string; target_id: string;
    member_id: string | null; created_at: string; action: string; revision: number | null }[];
};

export function problem(error: unknown) {
  const message = isAxiosError(error) && error.response?.data?.detail;
  if (typeof message === "string") return message;
  return "Could not reach the workspace. Check the connection and refresh before retrying.";
}

const path = (team: string) => `/teams/${team}`;
const agentPath = (team: string, id: string) => `${path(team)}/agents/${id}`;

export const teams = {
  list: async (signal?: AbortSignal) => (await apiClient.get<TeamRef[]>("/teams", { signal })).data,
  create: async (name: string) => (await apiClient.post<{ id: string }>("/teams", { name })).data,
  get: async (team: string, signal: AbortSignal) => (await apiClient.get<Team>(path(team), { signal })).data,
  close: (team: string, current_password: string) => apiClient.delete(path(team), { data: { current_password } }),
  invite: (team: string, email: string, current_password: string) =>
    apiClient.post(`${path(team)}/invite`, { email, current_password }),
  reply: (team: TeamRef, accept: boolean) =>
    apiClient.post(`${path(team.id)}/invitations/${team.membership}`, { accept }),
  change: (team: string, key: string, action: string, current_password: string) =>
    apiClient.post(`${path(team)}/members/${key}`, { action, current_password }),
  activity: async (team: string, signal: AbortSignal, before?: number) =>
    (await apiClient.get<EventPage>(`${path(team)}/activity`, { signal, params: { before } })).data,
  save: (team: string, data: Definition, previous?: SharedAgent) => previous
    ? apiClient.put(agentPath(team, previous.id), { ...data, revision: previous.revision })
    : apiClient.post(`${path(team)}/agents`, data),
  remove: (team: string, id: string, current_password: string) =>
    apiClient.delete(agentPath(team, id), { data: { current_password } }),
  grant: (team: string, id: string, member: string, access: string, current_password: string) =>
    apiClient.put(`${agentPath(team, id)}/access/${member}`, { access, current_password }),
  run: async (team: string, agent: SharedAgent, prompt: string) =>
    (await apiClient.post<{ answer: string }>(`${agentPath(team, agent.id)}/run`, { prompt, revision: agent.revision })).data,
};
