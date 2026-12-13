import { apiClient } from "./client";
import { providerAccount } from "./account";

export interface RepositoryList {
  entries: { key: string; name: string; private: boolean }[];
  limited: boolean;
}

export interface GitHubSource {
  repository: string;
  kind: "issue" | "pull";
  number: number;
  updated: string;
}

const base = "/connections/github";

export const github = {
  ...providerAccount(base),
  async list(id: string, signal: AbortSignal) {
    return (await apiClient.get<RepositoryList>(`${base}/${id}/repositories`, { signal })).data;
  },
  save: (id: string, agent: string, repositories: string[], days: number, descriptions: boolean,
         version?: string, companion_version?: string) =>
    apiClient.put(`${base}/${id}/grants/${agent}`, { repositories, days, descriptions, version, companion_version }),
};
