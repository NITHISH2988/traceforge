import type { EvalReport, TraceDetail, TraceSummary } from "./types";

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(path);
  if (!response.ok) {
    throw new Error(`${path} failed with ${response.status}`);
  }
  return response.json() as Promise<T>;
}

export function listTraces(): Promise<{ traces: TraceSummary[] }> {
  return getJson("/v1/traces?limit=100");
}

export function getTrace(traceId: string): Promise<TraceDetail> {
  return getJson(`/v1/traces/${traceId}`);
}

export function getTraceSummary(traceId: string): Promise<{ summary: string }> {
  return getJson(`/v1/traces/${traceId}/summary`);
}

export function getLatestEval(): Promise<EvalReport> {
  return getJson("/v1/evals/latest");
}
