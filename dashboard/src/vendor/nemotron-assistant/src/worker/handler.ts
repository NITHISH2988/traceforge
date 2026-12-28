import { isAbortLikeError } from '../errors';
import type { LoadProgress } from '../providers/types';
import {
  isWorkerRequest,
  type RuntimeModelConfig,
  type WorkerRequest,
  type WorkerResponse,
} from './protocol';

export interface InferenceBackend {
  load(
    config: RuntimeModelConfig,
    onProgress: (progress: LoadProgress) => void,
  ): Promise<void>;
  generate(
    request: Extract<WorkerRequest, { type: 'generate' }>,
    onToken: (text: string) => void,
  ): Promise<{ tokenEvents: number }>;
  abort(): void;
  unload(): Promise<void>;
}

export function createWorkerHandler(
  backend: InferenceBackend,
  post: (message: WorkerResponse) => void,
): (raw: unknown) => Promise<void> {
  let loaded = false;
  let busy = false;

  return async (raw: unknown) => {
    if (!isWorkerRequest(raw)) {
      post({
        type: 'error',
        requestId: 'invalid',
        message: 'Worker received a message that does not match the protocol.',
      });
      return;
    }

    const message = raw;

    try {
      if (message.type === 'load') {
        if (busy) {
          post({ type: 'error', requestId: message.requestId, message: 'Worker is busy.' });
          return;
        }
        busy = true;
        const started = performance.now();
        await backend.load(message.config, (progress) => {
          post({ type: 'progress', requestId: message.requestId, progress });
        });
        loaded = true;
        busy = false;
        post({
          type: 'ready',
          requestId: message.requestId,
          loadMs: performance.now() - started,
        });
        return;
      }

      if (message.type === 'generate') {
        if (!loaded) {
          post({
            type: 'error',
            requestId: message.requestId,
            message: 'Load the model before generating.',
          });
          return;
        }
        if (busy) {
          post({ type: 'error', requestId: message.requestId, message: 'Worker is busy.' });
          return;
        }
        busy = true;
        const started = performance.now();
        const result = await backend.generate(message, (text) => {
          post({ type: 'token', requestId: message.requestId, text });
        });
        busy = false;
        post({
          type: 'done',
          requestId: message.requestId,
          tokenEvents: result.tokenEvents,
          elapsedMs: performance.now() - started,
        });
        return;
      }

      if (message.type === 'abort') {
        backend.abort();
        busy = false;
        post({ type: 'aborted', requestId: message.requestId });
        return;
      }

      if (message.type === 'unload') {
        backend.abort();
        await backend.unload();
        loaded = false;
        busy = false;
        post({ type: 'unloaded', requestId: message.requestId });
      }
    } catch (error) {
      busy = false;
      if (message.type === 'generate' && isAbortLikeError(error)) {
        post({ type: 'aborted', requestId: message.requestId });
        return;
      }
      post({
        type: 'error',
        requestId: message.requestId,
        message: error instanceof Error ? error.message : String(error),
      });
    }
  };
}
