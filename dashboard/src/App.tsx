import { useEffect, useMemo, useRef, useState } from "react";
import { getBenchmarks, getLatestEval, getTrace, getTraceSummary, listTraces, replayTrace, type ReplayResult } from "./api";
import { mountCopilot, type CopilotHandle, type CopilotTelemetry } from "./copilot";
import { formatUsd, TOKEN_PRICING, traceTokenCost } from "./cost";
import { diagnoseTrace, type Diagnosis } from "./diagnosis";
import { formatMs, formatRate, recoveryLabel } from "./metrics";
import type { EvalReport, MetricRow, Span, TraceDetail, TraceSummary } from "./types";

type Theme = "dark" | "light";

export default function App() {
  const [theme, setTheme] = useState<Theme>("dark");
  const [traces, setTraces] = useState<TraceSummary[]>([]);
  const [query, setQuery] = useState("");
  const [outcomeFilter, setOutcomeFilter] = useState<"ALL" | "PASSED" | "RECOVERED" | "FAILED">("ALL");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [trace, setTrace] = useState<TraceDetail | null>(null);
  const [spanId, setSpanId] = useState<string | null>(null);
  const [summary, setSummary] = useState("");
  const [diagnosis, setDiagnosis] = useState<Diagnosis | null>(null);
  const [triageMs, setTriageMs] = useState<number | null>(null);
  const [benchmarks, setBenchmarks] = useState<EvalReport | null>(null);
  const [evalReport, setEvalReport] = useState<EvalReport | null>(null);
  const [showEval, setShowEval] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [inspectorTab, setInspectorTab] = useState<"input" | "output" | "attributes">("input");
  const [replay, setReplay] = useState<ReplayResult | null>(null);
  const [replaying, setReplaying] = useState(false);
  const [modelPhase, setModelPhase] = useState<"idle" | "warming" | "generating">("idle");
  const [telemetry, setTelemetry] = useState<CopilotTelemetry>({
    triageMs: null,
    ragMs: null,
    ttftMs: null,
    ragBackend: "hash",
    generator: "extractive",
  });
  const copilotHost = useRef<HTMLDivElement | null>(null);
  const copilot = useRef<CopilotHandle | null>(null);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const payload = await listTraces();
        if (cancelled) return;
        setTraces(payload.traces);
        setSelectedId((current) => current ?? payload.traces[0]?.trace_id ?? null);
        setError("");
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "failed to load traces");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    void load();
    const timer = setInterval(() => void load(), 4000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, []);

  useEffect(() => {
    getBenchmarks()
      .then(setBenchmarks)
      .catch(() => {
        getLatestEval()
          .then(setBenchmarks)
          .catch(() => undefined);
      });
  }, []);

  useEffect(() => {
    if (!selectedId) return;
    let cancelled = false;
    async function loadTrace() {
      try {
        const [detail, summaryPayload] = await Promise.all([
          getTrace(selectedId as string),
          getTraceSummary(selectedId as string),
        ]);
        if (cancelled) return;
        const started = performance.now();
        const card = diagnoseTrace(detail);
        setTrace(detail);
        setSummary(summaryPayload.summary);
        setDiagnosis(card);
        setSpanId(detail.spans[0]?.span_id ?? null);
        setReplay(null);
        const elapsed = performance.now() - started;
        setTriageMs(elapsed);
        setTelemetry((current) => ({ ...current, triageMs: elapsed }));
        copilot.current?.setTrace(detail, card, summaryPayload.summary);
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "failed to load trace");
      }
    }
    void loadTrace();
    return () => {
      cancelled = true;
    };
  }, [selectedId]);

  useEffect(() => {
    const host = copilotHost.current;
    if (!host) return;
    let handle: CopilotHandle | null = null;
    void mountCopilot(host, (next) => {
      setTelemetry((current) => ({
        ...current,
        ragMs: next.ragMs ?? current.ragMs,
        ttftMs: next.ttftMs ?? current.ttftMs,
        ragBackend: next.ragBackend,
        generator: next.generator,
      }));
    }).then((mounted) => {
      handle = mounted;
      copilot.current = mounted;
    });
    return () => {
      handle?.destroy();
      copilot.current = null;
    };
  }, []);

  useEffect(() => {
    if (!showEval) return;
    getLatestEval()
      .then(setEvalReport)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : "failed to load eval"));
  }, [showEval]);

  const selectedSpan = useMemo(() => {
    if (!trace) return null;
    return trace.spans.find((span) => span.span_id === spanId) ?? trace.spans[0] ?? null;
  }, [trace, spanId]);

  const visibleTraces = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return traces.filter((item) => {
      const outcome = item.outcome ?? listOutcome(item);
      if (outcomeFilter !== "ALL" && outcome !== outcomeFilter) return false;
      if (!needle) return true;
      return `${item.name} ${item.trace_id} ${item.status} ${String(item.attributes?.["traceforge.agent.variant"] ?? "")}`
        .toLowerCase()
        .includes(needle);
    });
  }, [traces, query, outcomeFilter]);

  const cost = traceTokenCost(trace);

  async function onReplay() {
    if (!selectedId) return;
    setReplaying(true);
    try {
      const result = await replayTrace(selectedId);
      setReplay(result);
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "replay failed");
    } finally {
      setReplaying(false);
    }
  }

  return (
    <div className="shell">
      <header className="topbar">
        <div>
          <p className="eyebrow">TraceForge</p>
          <h1>Observability console</h1>
        </div>
        <div className="top-actions">
          <button type="button" className="ghost" onClick={() => setShowEval((value) => !value)}>
            {showEval ? "Back to console" : "Recovery eval"}
          </button>
          <button
            type="button"
            className="icon-btn"
            aria-label={theme === "dark" ? "Light theme" : "Dark theme"}
            title={theme === "dark" ? "Light theme" : "Dark theme"}
            onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
          >
            {theme === "dark" ? <SunIcon /> : <MoonIcon />}
          </button>
          <a
            className="icon-btn"
            href="https://github.com/NITHISH2988/traceforge"
            target="_blank"
            rel="noopener noreferrer"
            aria-label="TraceForge on GitHub"
            title="TraceForge on GitHub"
          >
            <GitHubIcon />
          </a>
        </div>
      </header>

      <MetricsStrip report={benchmarks} costNote={TOKEN_PRICING.note} selectedCost={formatUsd(cost.usd)} />

      {error ? (
        <p className="banner" role="alert">
          {error}
        </p>
      ) : null}

      {showEval ? (
        <EvalView report={evalReport ?? benchmarks} />
      ) : (
        <main className="console">
          <section className="panel stream" aria-labelledby="trace-list-heading">
            <h2 id="trace-list-heading">Trace stream</h2>
            <label className="field">
              <span>Search runs</span>
              <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="trace id, variant, status" />
            </label>
            <div className="filters" role="group" aria-label="Outcome filters">
              {(["ALL", "PASSED", "RECOVERED", "FAILED"] as const).map((item) => (
                <button
                  key={item}
                  type="button"
                  className={outcomeFilter === item ? "chip active" : "chip"}
                  aria-pressed={outcomeFilter === item}
                  onClick={() => setOutcomeFilter(item)}
                >
                  {item}
                </button>
              ))}
            </div>
            {loading ? (
              <>
                <p className="muted">Loading traces…</p>
                <LoadingState theme={theme} label="Analyzing spans…" />
              </>
            ) : null}
            {!loading && visibleTraces.length === 0 ? (
              <p className="muted">
                {traces.length === 0
                  ? "No traces yet. Run `make demo` or send traces via the SDK."
                  : "No matching runs."}
              </p>
            ) : (
              <ul className="run-list">
                {visibleTraces.map((item) => {
                  const outcome = item.outcome ?? listOutcome(item);
                  const failure = item.failure_class && item.failure_class !== "NONE" ? item.failure_class : null;
                  return (
                    <li key={item.trace_id}>
                      <button
                        type="button"
                        className={item.trace_id === selectedId ? "trace-row active" : "trace-row"}
                        onClick={() => setSelectedId(item.trace_id)}
                      >
                        <span className="run-meta">
                          <span className={`pill ${outcome.toLowerCase()}`}>{outcome}</span>
                          <strong>{item.name}</strong>
                          <span className="mono">{item.trace_id.slice(0, 8)}</span>
                          {failure && (outcome === "FAILED" || outcome === "RECOVERED") ? (
                            <span className="badge failure">{failure}</span>
                          ) : null}
                        </span>
                        <span className="run-meta">
                          <span className="muted">
                            {String(item.attributes?.["traceforge.agent.variant"] ?? item.service_name)}
                          </span>
                          <span className="badge">{formatMs(item.duration_ms)}</span>
                          <span className="badge">{formatUsd(item.estimated_cost_usd ?? null)}</span>
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </section>

          <section className="center">
            <div className="panel waterfall" aria-labelledby="waterfall-heading">
              <h2 id="waterfall-heading">Waterfall</h2>
              {trace ? (
                <Waterfall trace={trace} selectedId={spanId} onSelect={setSpanId} />
              ) : (
                <p className="muted">Select a trace to inspect spans.</p>
              )}
            </div>
            <div className="panel inspector" data-testid="span-inspector">
              <h2>Span inspector</h2>
              {selectedSpan ? (
                <SpanInspector span={selectedSpan} tab={inspectorTab} onTab={setInspectorTab} />
              ) : (
                <p className="muted">No span selected.</p>
              )}
            </div>
          </section>

          <aside className="panel copilot" aria-labelledby="copilot-heading">
            <div className="copilot-sticky">
              <h2 id="copilot-heading">AI copilot</h2>
              <div className="telemetry" aria-label="Copilot telemetry">
                <span>Instant Triage {triageMs == null ? "—" : `${triageMs.toFixed(2)} ms`}</span>
                <span>RAG {telemetry.ragMs == null ? "—" : `${telemetry.ragMs.toFixed(2)} ms`} ({telemetry.ragBackend})</span>
                <span>LLM TTFT {telemetry.ttftMs == null ? "—" : `${telemetry.ttftMs.toFixed(1)} ms`} ({telemetry.generator})</span>
              </div>
            </div>
            <div className="copilot-scroll" data-testid="copilot-scroll">
            {diagnosis ? <RootCauseCard diagnosis={diagnosis} triageMs={triageMs} /> : <p className="muted">Select a trace for instant triage.</p>}
            {summary ? <p className="muted">{summary.split("\n")[0]}</p> : null}
            <div className="copilot-actions">
              <button
                type="button"
                onClick={() => {
                  setModelPhase("generating");
                  void copilot.current
                    ?.ask("Why did this run fail, and what does the runbook say?")
                    .finally(() => setModelPhase("idle"));
                }}
              >
                Ask copilot
              </button>
              <button
                type="button"
                className="ghost"
                onClick={() => {
                  setModelPhase("warming");
                  void copilot.current
                    ?.enableMiniLM()
                    .catch((err: unknown) => {
                      setError(err instanceof Error ? err.message : "MiniLM load failed");
                    })
                    .finally(() => setModelPhase("idle"));
                }}
              >
                Enable MiniLM
              </button>
              <button
                type="button"
                className="ghost"
                onClick={() => {
                  setModelPhase("warming");
                  void copilot.current
                    ?.enableQwen()
                    .catch((err: unknown) => {
                      setError(err instanceof Error ? err.message : "Qwen load failed");
                    })
                    .finally(() => setModelPhase("idle"));
                }}
              >
                Load Qwen
              </button>
              <button type="button" onClick={() => void onReplay()} disabled={!selectedId || replaying}>
                {replaying ? "Replaying…" : "Apply Suggested Fix & Replay"}
              </button>
            </div>
            <p className="muted">
              Replay re-runs the same question on the chaos service with the stored profile and seed, using the resilient
              variant. It does not rewind the original process.
            </p>
            {replaying ? <LoadingState theme={theme} label="Replaying trace…" /> : null}
            {modelPhase !== "idle" ? (
              <LoadingState theme={theme} label={theme === "light" ? "Thinking…" : "Warming WebGPU…"} />
            ) : null}
            {replay ? <ReplayDiff replay={replay} /> : null}
            <div ref={copilotHost} className="copilot-host" />
            </div>
          </aside>
        </main>
      )}
    </div>
  );
}

function SunIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41" />
    </svg>
  );
}

function MoonIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M21 14.5A8.5 8.5 0 1 1 9.5 3 7 7 0 0 0 21 14.5z" />
    </svg>
  );
}

function GitHubIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
      <path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82A7.65 7.65 0 0 1 8 3.87c.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42-3.58-8-8-8z" />
    </svg>
  );
}

function LoadingState({ theme, label }: { theme: Theme; label: string }) {
  return (
    <div className="skeleton" role="status" aria-live="polite">
      <p className="skeleton-label">{label}</p>
      {theme === "dark" ? (
        <div className="skeleton-bars" aria-hidden="true">
          <span />
          <span />
          <span />
        </div>
      ) : null}
    </div>
  );
}

function MetricsStrip({
  report,
  costNote,
  selectedCost,
}: {
  report: EvalReport | null;
  costNote: string;
  selectedCost: string;
}) {
  const naive = report?.summary.naive;
  const resilient = report?.summary.resilient;
  return (
    <section className="metrics" aria-label="Benchmark metrics">
      <article>
        <p className="muted">Resilient task success</p>
        <strong>{formatRate(resilient?.task_success)}</strong>
      </article>
      <article>
        <p className="muted">Naive task success</p>
        <strong>{formatRate(naive?.task_success)}</strong>
      </article>
      <article>
        <p className="muted">Recovery</p>
        <strong>{resilient ? recoveryLabel(resilient) : "n/a"}</strong>
      </article>
      <article>
        <p className="muted">Resilient p95</p>
        <strong>{resilient ? formatMs(resilient.p95_latency_ms) : "n/a"}</strong>
      </article>
      <article>
        <p className="muted">Est. cost</p>
        <strong>{selectedCost}</strong>
        <p className="muted tiny">{costNote}</p>
      </article>
    </section>
  );
}

function RootCauseCard({ diagnosis, triageMs }: { diagnosis: Diagnosis; triageMs: number | null }) {
  return (
    <section className="root-cause" aria-labelledby="root-cause-heading" data-testid="root-cause-card">
      <h3 id="root-cause-heading">Root-Cause Card</h3>
      <p>
        <span className={`pill ${diagnosis.outcome.toLowerCase()}`}>{diagnosis.failure_class}</span>{" "}
        <span className="muted">{diagnosis.outcome}</span>
      </p>
      <p>{diagnosis.root_cause}</p>
      <dl>
        <div>
          <dt>Failing span</dt>
          <dd>{diagnosis.failing_span?.name ?? "none"}</dd>
        </div>
        <div>
          <dt>Retries</dt>
          <dd>{diagnosis.retry_count}</dd>
        </div>
        <div>
          <dt>Triage</dt>
          <dd>{triageMs == null ? "—" : `${triageMs.toFixed(2)} ms`}</dd>
        </div>
      </dl>
    </section>
  );
}

function ReplayDiff({ replay }: { replay: ReplayResult }) {
  return (
    <section className="replay-diff" data-testid="replay-diff" aria-labelledby="replay-heading">
      <h3 id="replay-heading">Before vs After</h3>
      <p className="muted">{replay.replay.note}</p>
      <table>
        <thead>
          <tr>
            <th>Side</th>
            <th>Status</th>
            <th>Class</th>
            <th>Outcome</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td>Before</td>
            <td>{replay.before.status}</td>
            <td>{replay.before.diagnosis.failure_class}</td>
            <td>{replay.before.diagnosis.outcome}</td>
          </tr>
          <tr>
            <td>After</td>
            <td>{replay.after.status ?? "unknown"}</td>
            <td>{replay.after.diagnosis.failure_class}</td>
            <td>{replay.after.diagnosis.outcome}</td>
          </tr>
        </tbody>
      </table>
      <p>{replay.after.answer}</p>
    </section>
  );
}

function Waterfall({
  trace,
  selectedId,
  onSelect,
}: {
  trace: TraceDetail;
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  const start = Math.min(...trace.spans.map((span) => span.started_at));
  const end = Math.max(...trace.spans.map((span) => span.ended_at || span.started_at));
  const total = Math.max((end - start) * 1000, 1);
  const ordered = flattenTree(trace.tree);

  return (
    <div className="wf">
      <p className="muted">
        {trace.trace_id} · {formatMs(trace.duration_ms)} · {trace.span_count} spans
      </p>
      {ordered.map(({ span, depth }) => {
        const offset = ((span.started_at - start) * 1000 * 100) / total;
        const width = Math.max(((span.duration_ms || 0) * 100) / total, 1.2);
        const flags = spanFlags(span);
        return (
          <button
            key={span.span_id}
            type="button"
            className={span.span_id === selectedId ? "wf-row active" : "wf-row"}
            onClick={() => onSelect(span.span_id)}
          >
            <span className={`wf-label depth-${Math.min(depth, 4)}`}>
              <span className={`kind ${span.kind}`}>{span.kind}</span>
              <span>{span.name}</span>
              {flags.map((flag) => (
                <span key={flag} className="flag">
                  {flag}
                </span>
              ))}
            </span>
            <svg className="wf-track" viewBox="0 0 100 8" preserveAspectRatio="none" aria-hidden="true">
              <rect className={`wf-bar ${span.kind} ${span.status} ${flags.join(" ")}`} x={offset} y="1" width={width} height="6" rx="3" />
            </svg>
            <span className="wf-time">{formatMs(span.duration_ms)}</span>
          </button>
        );
      })}
    </div>
  );
}

function SpanInspector({
  span,
  tab,
  onTab,
}: {
  span: Span;
  tab: "input" | "output" | "attributes";
  onTab: (tab: "input" | "output" | "attributes") => void;
}) {
  const body = tab === "input" ? span.input : tab === "output" ? span.output : span.attributes;
  return (
    <div className="detail">
      <p>
        <strong>{span.name}</strong> <span className={`pill ${span.status}`}>{span.status}</span>
      </p>
      <div className="filters" role="tablist" aria-label="Span inspector tabs">
        {(["input", "output", "attributes"] as const).map((item) => (
          <button key={item} type="button" role="tab" aria-selected={tab === item} className={tab === item ? "chip active" : "chip"} onClick={() => onTab(item)}>
            {item}
          </button>
        ))}
      </div>
      {span.error_message ? <p className="error-text">{span.error_message}</p> : null}
      <pre>{JSON.stringify(body, null, 2)}</pre>
    </div>
  );
}

function EvalView({ report }: { report: EvalReport | null }) {
  if (!report) {
    return (
      <main className="panel eval-empty">
        <h2>Recovery eval</h2>
        <p className="muted">No report stored yet. Run make demo or traceforge eval.</p>
      </main>
    );
  }
  return (
    <main className="eval">
      <section className="panel">
        <h2>Naive vs resilient</h2>
        <p className="muted">
          {report.config.n_per_profile} seeded scenarios per profile · LLM {report.config.llm}
        </p>
        <MetricsTable rows={["naive", "resilient"].map((variant) => [variant, report.summary[variant]])} />
      </section>
      {report.config.profiles.map((profile) => (
        <section className="panel" key={profile}>
          <h2>{profile}</h2>
          <MetricsTable rows={["naive", "resilient"].map((variant) => [variant, report.by_profile[profile][variant]])} />
        </section>
      ))}
    </main>
  );
}

function MetricsTable({ rows }: { rows: Array<[string, MetricRow]> }) {
  return (
    <table>
      <thead>
        <tr>
          <th>Variant</th>
          <th>Task success</th>
          <th>Correct answer</th>
          <th>Recovery</th>
          <th>p95 ms</th>
          <th>Mean retries</th>
        </tr>
      </thead>
      <tbody>
        {rows.map(([variant, row]) => (
          <tr key={variant}>
            <td>{variant}</td>
            <td>{formatRate(row.task_success)}</td>
            <td>{formatRate(row.correct_answer)}</td>
            <td>{recoveryLabel(row)}</td>
            <td>{row.p95_latency_ms.toFixed(1)}</td>
            <td>{row.mean_retries.toFixed(2)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function flattenTree(nodes: Span[] | undefined, depth = 0): Array<{ span: Span; depth: number }> {
  const rows: Array<{ span: Span; depth: number }> = [];
  for (const node of nodes || []) {
    rows.push({ span: node, depth });
    rows.push(...flattenTree(node.children, depth + 1));
  }
  return rows;
}

function spanFlags(span: Span): string[] {
  const flags: string[] = [];
  const error = (span.error_message || "").toLowerCase();
  if (error.includes("timeout")) flags.push("timeout");
  if (span.attributes?.["traceforge.retry.count"]) flags.push("retry");
  if (span.attributes?.["traceforge.fallback.used"]) flags.push("stale");
  return flags;
}

function listOutcome(item: TraceSummary): "PASSED" | "RECOVERED" | "FAILED" {
  if (item.attributes?.["traceforge.recovery.recovered"] === true) return "RECOVERED";
  if (item.status === "ok") return "PASSED";
  return "FAILED";
}

