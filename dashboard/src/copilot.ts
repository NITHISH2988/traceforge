import { defineAssistantElement, type NemotronAssistantElement } from "./vendor/nemotron-assistant/src/embed/component";
import { HOST_SYSTEM_PROMPT } from "./vendor/nemotron-assistant/src/embed/prompt";
import { ExtractiveModelProvider } from "./vendor/nemotron-assistant/src/providers/extractive-provider";
import type { ModelProvider } from "./vendor/nemotron-assistant/src/providers/types";
import { HashEmbedder } from "./vendor/nemotron-assistant/src/rag/hash-embedder";
import { ingestDocument } from "./vendor/nemotron-assistant/src/rag/ingest";
import { retrieveChunks } from "./vendor/nemotron-assistant/src/rag/retrieve";
import { IndexedDbVectorStore, MemoryVectorStore, type VectorStore } from "./vendor/nemotron-assistant/src/rag/store";
import type { EmbeddingProvider, RetrievedChunk } from "./vendor/nemotron-assistant/src/rag/types";
import { FALLBACK_MODEL } from "./vendor/nemotron-assistant/src/config";
import { CACHE_NAME } from "./vendor/nemotron-assistant/src/config";
import type { Diagnosis } from "./diagnosis";
import type { TraceDetail } from "./types";

export type CopilotTelemetry = {
  triageMs: number | null;
  ragMs: number | null;
  ttftMs: number | null;
  ragBackend: "hash" | "minilm";
  generator: "extractive" | "qwen";
};

export type CopilotHandle = {
  setTrace: (trace: TraceDetail, diagnosis: Diagnosis, summary: string) => void;
  ask: (question: string) => Promise<void>;
  enableMiniLM: () => Promise<void>;
  enableQwen: () => Promise<void>;
  destroy: () => void;
};

const FILLER = /^(based on the information provided[,:]?\s*|according to the (trace|notes|information)[,:]?\s*)/i;

export async function mountCopilot(
  host: HTMLElement,
  onTelemetry: (next: CopilotTelemetry) => void,
): Promise<CopilotHandle> {
  defineAssistantElement();
  const element = document.createElement("nemotron-assistant") as NemotronAssistantElement;
  host.replaceChildren(element);

  const store: VectorStore = typeof indexedDB === "undefined" ? new MemoryVectorStore() : new IndexedDbVectorStore();
  let embedder: EmbeddingProvider = new HashEmbedder();
  await embedder.load();
  let ragBackend: CopilotTelemetry["ragBackend"] = "hash";
  let generator: CopilotTelemetry["generator"] = "extractive";
  const extractive = new ExtractiveModelProvider("Select a trace to diagnose.");
  await extractive.load();
  let provider: ModelProvider = wrapProvider(extractive, onTelemetry, () => generator);

  const telemetry: CopilotTelemetry = {
    triageMs: null,
    ragMs: null,
    ttftMs: null,
    ragBackend,
    generator,
  };

  const retriever = {
    async retrieve(question: string): Promise<RetrievedChunk[]> {
      const started = performance.now();
      const chunks = await store.listChunks();
      if (chunks.length === 0) {
        telemetry.ragMs = performance.now() - started;
        onTelemetry({ ...telemetry, ragBackend, generator });
        return [];
      }
      const [query] = await embedder.embed([question]);
      const hits = retrieveChunks(question, query ?? [], chunks, { topK: 3, minScore: 0.02 });
      telemetry.ragMs = performance.now() - started;
      onTelemetry({ ...telemetry, ragBackend, generator });
      return hits;
    },
  };

  const configure = () => {
    element.configure({
      provider,
      retriever,
      systemPrompt: HOST_SYSTEM_PROMPT,
      title: "Trace copilot",
    });
  };
  configure();

  await preloadRunbook(store, embedder);

  const idle = window.requestIdleCallback ?? ((cb: IdleRequestCallback) => window.setTimeout(() => cb({ didTimeout: false, timeRemaining: () => 0 }), 1));
  idle(() => {
    void prewarmIfCached();
  });

  return {
    setTrace(trace, diagnosis, summary) {
      const text = conciseAnswer(diagnosis, summary);
      extractive.setSummary(text);
      element.setContext({
        id: trace.trace_id,
        agent: trace.service_name,
        status: diagnosis.outcome.toLowerCase(),
        question: questionFrom(trace),
        answer: answerFrom(trace),
        spans: trace.spans.map((span) => ({
          name: span.name,
          status: span.status,
          latencyMs: span.duration_ms ?? undefined,
          error: span.error_message ?? undefined,
        })),
        failure: {
          kind: diagnosis.failure_class,
          reason: diagnosis.root_cause,
        },
      });
    },
    async ask(question: string) {
      await elementHandleAsk(element, question);
    },
    async enableMiniLM() {
      const { WorkerEmbedder } = await import("./vendor/nemotron-assistant/src/rag/worker-embedder");
      const next = new WorkerEmbedder();
      await next.load();
      embedder = next;
      ragBackend = "minilm";
      await preloadRunbook(store, embedder);
      onTelemetry({ ...telemetry, ragBackend, generator });
    },
    async enableQwen() {
      const { WorkerModelProvider } = await import("./vendor/nemotron-assistant/src/providers/worker-provider");
      const next = new WorkerModelProvider(FALLBACK_MODEL);
      await next.load();
      provider = wrapProvider(next, onTelemetry, () => "qwen");
      generator = "qwen";
      configure();
      onTelemetry({ ...telemetry, ragBackend, generator });
    },
    destroy() {
      provider.abort();
      host.replaceChildren();
    },
  };

  async function prewarmIfCached(): Promise<void> {
    if (!("caches" in globalThis)) return;
    try {
      const cache = await caches.open(CACHE_NAME);
      const keys = await cache.keys();
      const cached = keys.some((request) => request.url.includes("Qwen2.5-0.5B-Instruct"));
      if (!cached) return;
      const { WorkerModelProvider } = await import("./vendor/nemotron-assistant/src/providers/worker-provider");
      const next = new WorkerModelProvider(FALLBACK_MODEL);
      await next.load();
      provider = wrapProvider(next, onTelemetry, () => "qwen");
      generator = "qwen";
      configure();
      onTelemetry({ ...telemetry, ragBackend, generator });
    } catch {
      return;
    }
  }
}

async function preloadRunbook(store: VectorStore, embedder: EmbeddingProvider): Promise<void> {
  const existing = await store.listDocuments();
  if (existing.some((doc) => doc.id === "order-service-ops")) return;
  const response = await fetch("/examples/runbooks/order-service-ops.md");
  if (!response.ok) return;
  const text = await response.text();
  await ingestDocument(store, embedder, {
    id: "order-service-ops",
    title: "Order-status chaos service runbook",
    text,
  });
}

function wrapProvider(
  inner: ModelProvider,
  onTelemetry: (next: CopilotTelemetry) => void,
  generator: () => CopilotTelemetry["generator"],
): ModelProvider {
  return {
    id: inner.id,
    load: (options) => inner.load(options),
    abort: () => inner.abort(),
    unload: () => inner.unload(),
    async *generateStream(request) {
      const started = performance.now();
      let first = true;
      let pending = "";
      let opened = false;
      for await (const token of inner.generateStream({
        ...request,
        temperature: 0,
        maxNewTokens: 96,
      })) {
        if (first) {
          onTelemetry({
            triageMs: null,
            ragMs: null,
            ttftMs: performance.now() - started,
            ragBackend: "hash",
            generator: generator(),
          });
          first = false;
        }
        if (!opened) {
          pending += token;
          if (pending.length < 48 && FILLER.test(pending) === false && /[A-Za-z]/.test(pending) && pending.length < 12) {
            continue;
          }
          opened = true;
          yield pending.replace(FILLER, "");
          pending = "";
          continue;
        }
        yield token;
      }
      if (!opened && pending) yield pending.replace(FILLER, "");
    },
  };
}

function conciseAnswer(diagnosis: Diagnosis, summary: string): string {
  const span = diagnosis.failing_span?.name ? ` The failing span is ${diagnosis.failing_span.name}.` : "";
  const retries = ` Retry count is ${diagnosis.retry_count}.`;
  return `${diagnosis.failure_class}: ${diagnosis.root_cause}${span}${retries} ${summary.split("\n")[0] ?? ""}`.trim();
}

function questionFrom(trace: TraceDetail): string | undefined {
  const root = trace.spans.find((span) => span.parent_span_id == null);
  const input = root?.input;
  if (input && typeof input === "object" && "question" in input) {
    return String((input as { question: unknown }).question);
  }
  return undefined;
}

function answerFrom(trace: TraceDetail): string | undefined {
  const root = trace.spans.find((span) => span.parent_span_id == null);
  const output = root?.output;
  if (output && typeof output === "object" && "answer" in output) {
    return String((output as { answer: unknown }).answer);
  }
  return undefined;
}

async function elementHandleAsk(element: NemotronAssistantElement, question: string): Promise<void> {
  const form = element.querySelector("form");
  const input = element.querySelector("textarea");
  if (!form || !input) return;
  input.value = question;
  form.requestSubmit();
}
