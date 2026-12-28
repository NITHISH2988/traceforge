async function getJson(path) {
  const response = await fetch(path);
  if (!response.ok) {
    throw new Error(`${path} failed with ${response.status}`);
  }
  return response.json();
}

export function listTraces() {
  return getJson("/v1/traces?limit=100");
}

export function getTrace(traceId) {
  return getJson(`/v1/traces/${traceId}`);
}

export function getTraceSummary(traceId) {
  return getJson(`/v1/traces/${traceId}/summary`);
}

export function getLatestEval() {
  return getJson("/v1/evals/latest");
}
