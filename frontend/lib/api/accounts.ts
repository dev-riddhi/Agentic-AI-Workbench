import { isAxiosError } from "axios";
import { apiClient, browserSession } from "./client";
import type { User } from "./types";

export type Enrollment = "setup" | "join" | "reset";
export type Invite = { id: string; email: string; expires_at: string };

export function accountMessage(error: unknown) {
  const status = isAxiosError(error) && error.response?.status;
  if (status === 429) return "Too many attempts. Wait a minute and try again.";
  if (status === 401) return "The email or password is incorrect.";
  const detail = isAxiosError(error) && error.response?.data?.detail;
  if (status === 422) return detail === "Choose a less predictable passphrase." ? detail : "Check your email, name, password length and code format.";
  if (status === 503 && typeof detail === "string" && detail.startsWith("Authenticator key unavailable")) return detail;
  if (typeof detail === "string" && [400, 403, 409].includes(status || 0)) return detail;
  return "Workbench could not complete the request. Check the API connection and try again.";
}

export const accounts = {
  async needsSetup(signal: AbortSignal) {
    return (await apiClient.get<{ needs_setup: boolean }>("/users/setup", { signal })).data.needs_setup;
  },
  enroll: (mode: Enrollment, data: { email: string; password: string; code: string; name?: string }) =>
    browserSession.post(mode, data),
  async invitations(signal: AbortSignal) {
    return (await apiClient.get<Invite[]>("/users/invitations", { signal })).data;
  },
  async invite(email: string, current_password: string) {
    return (await apiClient.post<Invite & { code: string }>("/users/invitations", { email, current_password })).data;
  },
  revoke: (id: string) => apiClient.delete(`/users/invitations/${id}`),
  rename: (name: string) => apiClient.patch<User>("/users/me", { name }),
  changePassword: (current_password: string, password: string) =>
    apiClient.post("/users/me/password", { current_password, password }),
  endSessions: () => apiClient.delete("/users/me/sessions"),
};
