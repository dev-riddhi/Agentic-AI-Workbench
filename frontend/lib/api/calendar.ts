import { apiClient } from "./client";
import { providerAccount } from "./account";

export interface CalendarList {
  entries: { key: string; name: string; zone: string }[];
  limited: boolean;
}

const base = "/connections/calendar";

export const calendar = {
  ...providerAccount(base),
  async list(id: string, signal: AbortSignal) {
    return (await apiClient.get<CalendarList>(`${base}/${id}/calendars`, { signal })).data;
  },
  save: (id: string, agent: string, calendars: string[], days: number, titles: boolean) =>
    apiClient.put(`${base}/${id}/grants/${agent}`, { calendars, days, titles }),
};
