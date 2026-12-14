import { providerAccount } from "./account";
import { apiClient } from "./client";

export type Template = { recipient: string; subject: string; body: string; scheduled: boolean };
export type Workflow = {
  versions: { version: number; template: Template; created_at: string }[];
  runs: { id: string; at: string; preview: string }[];
};
export type CalendarEvent = { event: string; etag: string; before: string; start: string; end: string };
export type Events = { events: CalendarEvent[]; limited: boolean };
export type Review = {
  id: string;
  digest: string;
  status: "pending" | "approved" | "rejected" | "expired" | "superseded" | "sending" | "uncertain" | "stale" | "applied" | "observed";
  created_at: string;
  expires_at: string;
  decided_at: string | null;
  receipt: string | null;
} & ({
  kind: "draft";
  agent_id: string;
  payload: { run: string; agent: string; recipient: string; subject: string; body: string; version: number };
} | {
  kind: "calendar";
  payload: CalendarEvent & { title: string; account: string; connection: string };
});
export type Queue = { items: Review[]; more: boolean };

const editor = "/connections/calendar_edit";
export const calendarEditor = providerAccount(editor);
const base = "/automation";
export const automation = {
  async queue(history: boolean, skip: number, signal: AbortSignal) {
    return (await apiClient.get<Queue>(base, { params: { history, skip }, signal })).data;
  },
  async workflow(agent: string, signal: AbortSignal) {
    return (await apiClient.get<Workflow>(`${base}/agents/${agent}`, { signal })).data;
  },
  save: (agent: string, version: number, template: Template) =>
    apiClient.put(`${base}/agents/${agent}`, { version, template }),
  draft: (agent: string, version: number, run: string) =>
    apiClient.post(`${base}/agents/${agent}/drafts`, { version, run }),
  async events(id: string) {
    return (await apiClient.get<Events>(`${editor}/${id}/events`)).data;
  },
  rename: (id: string, event: CalendarEvent, title: string) =>
    apiClient.post(`${editor}/${id}/reviews`, { event: event.event, etag: event.etag, title }),
  async decide(item: Review, decision: "approve" | "reject") {
    return (await apiClient.post<Review>(`${base}/${item.id}/decision`, { decision, digest: item.digest })).data;
  },
  async check(item: Review) {
    return (await apiClient.post<Review>(`${base}/${item.id}/check`)).data;
  },
  async download(item: Review) {
    const { data } = await apiClient.get<Blob>(`${base}/${item.id}/draft`, { responseType: "blob" });
    const anchor = document.createElement("a");
    anchor.href = URL.createObjectURL(data);
    anchor.download = `draft-${item.id}.eml`;
    anchor.click();
    setTimeout(() => URL.revokeObjectURL(anchor.href), 1000);
  },
};
