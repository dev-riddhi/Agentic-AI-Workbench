import { isAxiosError } from "axios";
import { apiClient } from "./client";

export interface MailStatus {
  configured: boolean;
  id: string | null;
  email: string | null;
}
export type Label = { id: string; name: string };
export interface ThreadPage {
  matches: { thread_id: string; subject: string; sender: string; date: string }[];
  next_page: number | null;
  truncated: boolean;
}

const base = "/connections/gmail";

export function mailError(error: unknown) {
  const detail = isAxiosError(error) && error.response?.data?.detail;
  return typeof detail === "string" ? detail : "Gmail unavailable. Refresh and try again.";
}

export const gmail = {
  async status(signal: AbortSignal) {
    return (await apiClient.get<MailStatus>(base, { signal })).data;
  },
  async start() {
    return (await apiClient.post<{ url: string }>(base + "/start")).data.url;
  },
  finish: (ticket: string) => apiClient.post(base + "/finish", { ticket }),
  async labels(id: string, signal: AbortSignal) {
    return (await apiClient.get<Label[]>(`${base}/${id}/labels`, { signal })).data;
  },
  async threads(id: string, label: string, page: number, signal: AbortSignal) {
    return (await apiClient.get<ThreadPage>(`${base}/${id}/threads`, { params: { label, page }, signal })).data;
  },
  save: (id: string, agent: string, label: string, thread_id: string | null) =>
    apiClient.put(`${base}/${id}/grants/${agent}`, { label, thread_id }),
  revoke: (id: string, agent: string) => apiClient.delete(`${base}/${id}/grants/${agent}`),
  async disconnect(id: string) {
    return (await apiClient.delete<{ revoked: boolean }>(`${base}/${id}`)).data;
  },
};
