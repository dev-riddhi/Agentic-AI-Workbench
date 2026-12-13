import { apiClient } from "./client";
import { documentAccount } from "./account";

const base = "/connections/notion";

export type NotionItem = { id: string; name: string } & (
  { kind: "database" } | { kind: "page" | "row"; ref: string }
);
export interface NotionPage {
  entries: NotionItem[];
  next_cursor: string | null;
}
export interface NotionSource {
  page_id: string;
  block_id: string;
  title: string;
  edited: string;
  line_start: number;
  line_end: number;
}

export const notion = {
  ...documentAccount(base),
  async browse(id: string, query: string, source: string | undefined, cursor: string | undefined, signal: AbortSignal) {
    return (await apiClient.post<NotionPage>(`${base}/${id}/browse`, { query, source, cursor }, { signal })).data;
  },
};
