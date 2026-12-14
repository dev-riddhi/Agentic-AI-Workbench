import type { WorkSource } from "./work-sources";
import { apiClient } from "./client";
import type { GitHubSource } from "./github";
import type { NotionSource } from "./notion";
import type { DriveSource } from "./drive";
import type { DocumentSource } from "./document-search";
import type { Source } from "./connections";
import type { AgentTrigger, RunContext } from "./types";

export interface Run {
  id: string;
  agent_id: string;
  name: string;
  status: string;
  created_at: string;
  execution_time_seconds: number | null;
}

export interface RunDetail extends Run {
  reviewed_at: string | null;
  next_run_at: string | null;
  run_context: RunContext | null;
  execution_id: string | null;
  prompt: string | null;
  final_output: string;
  tool_calls_count: number;
  tools: string[];
  steps: { name: string; status: string; duration_ms: number | null }[];
  sources: Source[];
  document_sources: DocumentSource[];
  work_sources: WorkSource[];
  github_sources: GitHubSource[];
  gmail_threads: string[];
  calendar_sources: { citation: string; eid: string }[];
  drive_sources: DriveSource[];
  notion_sources: NotionSource[];
  outputs: { id: string; title: string; output_type: string }[];
}

export interface Dashboard {
  total: number;
  running: number;
  scheduled: number;
  matched: number;
  days: { day: string; runs: number; completed: number }[];
  agents: {
    id: string;
    name: string;
    model: string | null;
    trigger: AgentTrigger;
    next_run_at: string | null;
    running: boolean;
    last_run: Run | null;
  }[];
  recent: Run[];
  review: Run[];
  review_count: number;
}

export const pageSize = 10;

export async function reviewRun(run: RunDetail) {
  return (await apiClient.post<RunDetail>(`/agents/${run.agent_id}/actions/${run.id}/review`, { acknowledge: true })).data;
}

export async function getDashboard(search: string, group: string, page: number, signal: AbortSignal) {
  const response = await apiClient.get<Dashboard>("/agents/dashboard", {
    params: { search, group, skip: page * pageSize, limit: pageSize },
    signal, timeout: 10000,
  });
  return response.data;
}

export async function getRun(id: string, actionId: string, signal: AbortSignal) {
  const response = await apiClient.get<RunDetail>(`/agents/${id}/actions/${actionId}`, { signal });
  return response.data;
}
