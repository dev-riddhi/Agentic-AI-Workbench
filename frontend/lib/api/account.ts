import { isAxiosError } from "axios";
import { apiClient } from "./client";

export interface AccountStatus {
  configured: boolean;
  id: string | null;
  email?: string | null;
  login?: string | null;
  workspace?: string | null;
}

export function accountError(error: unknown) {
  const detail = isAxiosError(error) && error.response?.data?.detail;
  return typeof detail === "string" ? detail : "Connection unavailable. Refresh and try again.";
}

export function providerAccount(base: string) {
  return {
    async status(signal: AbortSignal) {
      return (await apiClient.get<AccountStatus>(base, { signal })).data;
    },
    async start() {
      return (await apiClient.post<{ url: string }>(base + "/start")).data.url;
    },
    finish: (ticket: string) => apiClient.post(base + "/finish", { ticket }),
    revoke: (id: string, agent: string) => apiClient.delete(`${base}/${id}/grants/${agent}`),
    async disconnect(id: string) {
      return (await apiClient.delete<{ revoked: boolean }>(`${base}/${id}`)).data;
    },
  };
}

export type Selected = { ref: string; name: string | null };

export function documentAccount(base: string) {
  return {
    ...providerAccount(base),
    async selected(id: string, agent: string, signal: AbortSignal) {
      return (await apiClient.get<Selected[]>(`${base}/${id}/grants/${agent}`, { signal })).data;
    },
    save: (id: string, agent: string, resources: string[], read: boolean) =>
      apiClient.put(`${base}/${id}/grants/${agent}`, { resources, read }),
  };
}
