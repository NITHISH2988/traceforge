import { DEFAULT_MAX_NEW_TOKENS, FALLBACK_MODEL, type ModelSpec } from '../config';
import { isWorkerResponse, type WorkerRequest, type WorkerResponse } from '../worker/protocol';
import { isAbortLikeError } from '../errors';
import type { GenerateRequest, LoadOptions, ModelProvider } from './types';

function requestId(): string {
  return crypto.randomUUID();
}

export class WorkerModelProvider implements ModelProvider {
  readonly id: string;
  private readonly spec: ModelSpec;
  private worker: Worker | null = null;
  private pending = new Map<
    string,
    {
      resolve: (value: WorkerResponse) => void;
      reject: (error: Error) => void;
      onProgress?: LoadOptions['onProgress'];
      onToken?: (text: string) => void;
    }
  >();
  private activeGenerateId: string | null = null;

  constructor(spec: ModelSpec) {
    this.spec = spec;
    this.id = spec.id;
  }

  async load(options: LoadOptions = {}): Promise<void> {
    if (options.signal?.aborted) {
      throw new DOMException('Load cancelled.', 'AbortError');
    }

    const worker = this.ensureWorker();
    const id = requestId();
    const device = await resolveRuntimeDevice(this.spec);

    const abort = () => {
      this.abort();
      this.teardownWorker();
    };
    options.signal?.addEventListener('abort', abort, { once: true });

    try {
      const response = await this.send(
        {
          type: 'load',
          requestId: id,
          config: {
            id: this.spec.id,
            revision: this.spec.revision,
            dtype: this.spec.dtype,
            device,
          },
        },
        { onProgress: options.onProgress },
      );
      if (response.type === 'error') throw new Error(response.message);
      if (response.type !== 'ready') {
        throw new Error(`Unexpected worker response: ${response.type}`);
      }
    } finally {
      options.signal?.removeEventListener('abort', abort);
    }

    void worker;
  }

  async *generateStream(request: GenerateRequest): AsyncIterable<string> {
    this.ensureWorker();
    const id = requestId();
    this.activeGenerateId = id;

    const tokens: string[] = [];
    let notify: (() => void) | null = null;
    const state: { finished: WorkerResponse | null; failure: Error | null } = {
      finished: null,
      failure: null,
    };

    const wake = () => {
      notify?.();
      notify = null;
    };

    const pending = this.send(
      {
        type: 'generate',
        requestId: id,
        prompt: request.prompt,
        maxNewTokens:
          request.maxNewTokens ??
          (this.spec.id.includes('Qwen2.5-0.5B-Instruct') ? 96 : DEFAULT_MAX_NEW_TOKENS),
        reasoning: request.reasoning ?? false,
        temperature:
          request.temperature ??
          (this.spec.id.includes('Qwen2.5-0.5B-Instruct')
            ? 0.2
            : request.reasoning
              ? 1.0
              : 0.6),
        topP: request.topP ?? (this.spec.id.includes('Qwen2.5-0.5B-Instruct') ? 0.9 : 0.95),
      },
      {
        onToken: (text) => {
          tokens.push(text);
          wake();
        },
      },
    )
      .then((response) => {
        state.finished = response;
        wake();
      })
      .catch((error: unknown) => {
        state.failure = error instanceof Error ? error : new Error(String(error));
        wake();
      });

    try {
      while (true) {
        if (tokens.length > 0) {
          yield tokens.shift() as string;
          continue;
        }
        if (state.failure) {
          if (isAbortLikeError(state.failure)) return;
          throw state.failure;
        }
        if (state.finished) {
          if (state.finished.type === 'error') {
            if (isAbortLikeError(state.finished.message)) return;
            throw new Error(state.finished.message);
          }
          return;
        }
        await new Promise<void>((resolve) => {
          notify = resolve;
        });
      }
    } finally {
      this.activeGenerateId = null;
      await pending;
    }
  }

  abort(): void {
    if (!this.worker) return;
    const id = this.activeGenerateId ?? requestId();
    this.worker.postMessage({ type: 'abort', requestId: id } satisfies WorkerRequest);
  }

  async unload(): Promise<void> {
    if (!this.worker) return;
    const id = requestId();
    try {
      await this.send({ type: 'unload', requestId: id });
    } finally {
      this.teardownWorker();
    }
  }

  private ensureWorker(): Worker {
    if (this.worker) return this.worker;
    this.worker = new Worker(new URL('../worker/model.worker.ts', import.meta.url), {
      type: 'module',
    });
    this.worker.addEventListener('message', (event: MessageEvent<unknown>) => {
      this.onMessage(event.data);
    });
    this.worker.addEventListener('error', (event) => {
      const error = new Error(event.message || 'The model worker crashed.');
      for (const waiter of this.pending.values()) {
        waiter.reject(error);
      }
      this.pending.clear();
    });
    return this.worker;
  }

  private teardownWorker(): void {
    this.worker?.terminate();
    this.worker = null;
    for (const waiter of this.pending.values()) {
      waiter.reject(new Error('Model worker was stopped.'));
    }
    this.pending.clear();
  }

  private send(
    message: WorkerRequest,
    hooks: {
      onProgress?: LoadOptions['onProgress'];
      onToken?: (text: string) => void;
    } = {},
  ): Promise<WorkerResponse> {
    const worker = this.ensureWorker();
    return new Promise((resolve, reject) => {
      this.pending.set(message.requestId, { resolve, reject, ...hooks });
      worker.postMessage(message);
    });
  }

  private onMessage(raw: unknown): void {
    if (!isWorkerResponse(raw)) return;
    const waiter = this.pending.get(raw.requestId);
    if (!waiter) return;

    if (raw.type === 'progress') {
      waiter.onProgress?.(raw.progress);
      return;
    }
    if (raw.type === 'token') {
      waiter.onToken?.(raw.text);
      return;
    }

    this.pending.delete(raw.requestId);
    waiter.resolve(raw);
  }
}

async function resolveRuntimeDevice(spec: ModelSpec): Promise<'webgpu' | 'wasm'> {
  if (spec.device === 'wasm') return 'wasm';
  if (spec.id !== FALLBACK_MODEL.id) return 'webgpu';
  try {
    const adapter = await navigator.gpu?.requestAdapter();
    return adapter ? 'webgpu' : 'wasm';
  } catch {
    return 'wasm';
  }
}
