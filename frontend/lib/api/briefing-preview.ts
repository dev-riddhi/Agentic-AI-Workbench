import { apiClient } from "./client";

export type Scenario = "complete" | "outage" | "empty";

interface Meeting {
  title: string;
  citation: string;
  start: string;
  end: string;
  status: "confirmed" | "tentative";
}

interface Update {
  title: string;
  kind: "pull" | "issue";
  number: number;
  requested_reviews?: number;
}

export interface Sample {
  scenario: Scenario;
  agenda: { calendars: { date: string; zone: string; events: Meeting[] }[] };
  digest: { success: true; items: Update[]; repository: string } | { success: false; error: string };
  coverage: string;
}

export interface Evaluation {
  scenario: Scenario;
  model: string;
  answer: string;
  checks: { label: string; passed: boolean; detail: string }[];
}

const base = "/connections/briefing-preview";

export async function examples(signal: AbortSignal) {
  return (await apiClient.get<Sample[]>(base, { signal })).data;
}

export async function evaluate(scenario: Scenario, signal: AbortSignal) {
  return (await apiClient.post<Evaluation>(base, { scenario }, { signal, timeout: 100_000 })).data;
}
