import { apiClient } from "./client";
import { providerAccount } from "./account";

export type Label = { id: string; name: string };
export interface ThreadPage {
  matches: { thread_id: string; subject: string; sender: string; date: string }[];
  next_page: number | null;
  truncated: boolean;
}

const base = "/connections/gmail";

export const gmail = {
  ...providerAccount(base),
  async labels(id: string, signal: AbortSignal) {
    return (await apiClient.get<Label[]>(`${base}/${id}/labels`, { signal })).data;
  },
  async threads(id: string, label: string, page: number, signal: AbortSignal) {
    return (await apiClient.get<ThreadPage>(`${base}/${id}/threads`, { params: { label, page }, signal })).data;
  },
  save: (id: string, agent: string, label: string, thread_id: string | null) =>
    apiClient.put(`${base}/${id}/grants/${agent}`, { label, thread_id }),
};
