import { isAxiosError } from "axios";
import { apiClient } from "./client";

export interface GoogleStatus {
  configured: boolean;
  id: string | null;
  email: string | null;
}

export function googleError(error: unknown) {
  const detail = isAxiosError(error) && error.response?.data?.detail;
  return typeof detail === "string" ? detail : "Google connection unavailable. Refresh and try again.";
}

export function googleAccount(base: string) {
  return {
    async status(signal: AbortSignal) {
      return (await apiClient.get<GoogleStatus>(base, { signal })).data;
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
