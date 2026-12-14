import { providerAccount } from "./account";
import { apiClient } from "./client";

export const workNames = { slack: "Slack", jira: "Jira", onedrive: "OneDrive", onenote: "OneNote", teams: "Teams" };
export type WorkProvider = keyof typeof workNames;
export type WorkSource = { provider: WorkProvider; citation: string; url: string };
export type Selection = { ref: string; title: string };
export type Pages = { entries: Selection[]; limited: boolean };

export function isWorkProvider(provider: string): provider is WorkProvider {
  return Object.hasOwn(workNames, provider);
}

function workAccount(provider: WorkProvider) {
  const base = `/connections/${provider}`;
  return {
    ...providerAccount(base),
    async lookup(id: string, value: string) {
      return (await apiClient.post<Selection>(`${base}/${id}/lookup`, { value })).data;
    },
    save: (id: string, agent: string, ref: string, version?: string) =>
      apiClient.put(`${base}/${id}/grants/${agent}`, { ref, version }),
  };
}

export const workAccounts = {
  slack: workAccount("slack"),
  jira: workAccount("jira"),
  teams: workAccount("teams"),
  onedrive: workAccount("onedrive"),
  onenote: workAccount("onenote"),
};

export async function listPages(id: string) {
  return (await apiClient.get<Pages>(`/connections/onenote/${id}/pages`)).data;
}
