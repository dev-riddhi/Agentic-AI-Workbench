import { apiClient } from "./client";

export interface DocumentSource {
  document_id: string;
  title: string;
  revision: string;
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

export interface SearchResults {
  hits: (Excerpt & { title: string; citation: string })[];
  resources: string[];
  next_offset: number | null;
  skipped_pages: Record<string, number[]>;
}

export async function searchDocuments(document_ids: string[], query: string, signal: AbortSignal,
                                      offset = 0, resources?: string[]) {
  return (await apiClient.post<SearchResults>("/documents/search", { document_ids, query, offset, resources }, { signal })).data;
}

export const saveAccess = (agent: string, resources: string[], version?: string) =>
  apiClient.put(`/documents/grants/${agent}`, { resources, version });

export const revokeAccess = (agent: string) => apiClient.delete(`/documents/grants/${agent}`);

export async function excerpt(source: DocumentSource, signal: AbortSignal) {
  const { document_id, revision, page, line, start } = source;
  return (await apiClient.get<Excerpt>(`/documents/${document_id}/excerpt`, {
    signal, params: { revision, page, line, start },
  })).data;
}

export function renderExcerpt(hit: Excerpt) {
  return (hit.before ? "…" : "") + hit.text + (hit.after ? "…" : "");
}
