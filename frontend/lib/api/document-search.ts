import { apiClient } from "./client";

export interface DocumentSource {
  document_id: string;
  title: string;
  revision: string;
  ocr_revision?: string | null;
  recognized?: boolean;
  slot: number;
  page?: number | null;
  line: number;
  start: number;
}

export interface Excerpt {
  text: string;
  before: boolean;
  after: boolean;
}

export type SearchMode = "literal" | "ranked" | "semantic";

export async function searchOptions(signal: AbortSignal) {
  return (await apiClient.get<{ semantic: boolean; ocr: boolean }>("/documents/search/options", { signal })).data;
}

export interface SearchResults {
  mode: SearchMode;
  limited: boolean;
  hits: (Excerpt & { title: string; citation: string; recognized: boolean; related: boolean })[];
  resources: string[];
  next_offset: number | null;
  skipped_pages: Record<string, number[]>;
}

export async function searchDocuments(document_ids: string[], query: string, signal: AbortSignal,
                                      mode: SearchMode, ocr: boolean, offset = 0, resources?: string[]) {
  return (await apiClient.post<SearchResults>("/documents/search", { document_ids, query, mode, ocr, offset, resources }, { signal })).data;
}

export const saveAccess = (agent: string, resources: string[], version?: string) =>
  apiClient.put(`/documents/grants/${agent}`, { resources, version });

export const revokeAccess = (agent: string) => apiClient.delete(`/documents/grants/${agent}`);

export async function excerpt(source: DocumentSource, signal: AbortSignal) {
  const { document_id, revision, ocr_revision, page, line, start } = source;
  return (await apiClient.get<Excerpt>(`/documents/${document_id}/excerpt`, {
    signal, params: { revision, ocr_revision, page, line, start },
  })).data;
}

export function renderExcerpt(hit: Excerpt) {
  return (hit.before ? "…" : "") + hit.text + (hit.after ? "…" : "");
}
