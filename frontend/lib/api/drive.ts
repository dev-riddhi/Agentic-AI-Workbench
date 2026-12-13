import { apiClient } from "./client";
import { googleAccount } from "./google";

const base = "/connections/drive";

export interface Entry {
  id: string;
  name: string;
  kind: "folder" | "doc" | "text";
}

export interface DrivePage {
  entries: Entry[];
  next_cursor: string | null;
  skipped: boolean;
}

export interface DriveSource {
  file_id: string;
  version: string;
  title: string;
  line_start: number;
  line_end: number;
}

export type Selected = { ref: string; name: string | null };

export const drive = {
  ...googleAccount(base),
  async files(id: string, parent: string, cursor: string | undefined, signal: AbortSignal) {
    return (await apiClient.get<DrivePage>(`${base}/${id}/files`, { params: { parent, cursor }, signal })).data;
  },
  async selected(id: string, agent: string, signal: AbortSignal) {
    return (await apiClient.get<Selected[]>(`${base}/${id}/grants/${agent}`, { signal })).data;
  },
  save: (id: string, agent: string, resources: string[], read: boolean) =>
    apiClient.put(`${base}/${id}/grants/${agent}`, { resources, read }),
};
