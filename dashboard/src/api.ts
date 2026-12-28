import type { Diagnosis } from "./diagnosis";
import type { EvalReport, TraceDetail, TraceSummary } from "./types";

async function getJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init);
  if (!response.ok) {
    throw new Error(`${path} failed with ${response.status}`);
  }
  return response.json() as Promise<T>;
}

export function listTraces(): Promise<{ traces: TraceSummary[] }> {
  return getJson("/v1/traces?limit=200");
}

export function getTrace(traceId: string): Promise<TraceDetail> {
  return getJson(`/v1/traces/${traceId}`);
}

export function getTraceSummary(traceId: string): Promise<{ summary: string }> {
  return getJson(`/v1/traces/${traceId}/summary`);
}

export function getTraceDiagnosis(traceId: string): Promise<Diagnosis & { trace_id: string }> {
  return getJson(`/v1/traces/${traceId}/diagnosis`);
}

export function getLatestEval(): Promise<EvalReport> {
  return getJson("/v1/evals/latest");
}

export function getBenchmarks(): Promise<EvalReport> {
  return getJson("/v1/benchmarks");
}

export type ReplayResult = {
  before: { trace_id: string; status: string; diagnosis: Diagnosis };
  after: { trace_id: string | null; status: string | null; answer: string; variant: string; diagnosis: Diagnosis };
  replay: { question: string; chaos_profile: string; chaos_seed: number; note: string };
};

export function replayTrace(traceId: string): Promise<ReplayResult> {
  return getJson("/v1/replay", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ trace_id: traceId, variant: "resilient" }),
  });
}
