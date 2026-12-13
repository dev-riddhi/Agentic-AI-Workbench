import { apiClient } from "./client";
import { documentAccount } from "./account";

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

export const drive = {
  ...documentAccount(base),
  async files(id: string, parent: string, cursor: string | undefined, signal: AbortSignal) {
    return (await apiClient.get<DrivePage>(`${base}/${id}/files`, { params: { parent, cursor }, signal })).data;
  },
};
