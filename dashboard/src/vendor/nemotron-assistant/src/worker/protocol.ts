import type { ModelDtype } from '../config';
import type { LoadProgress } from '../providers/types';

export interface RuntimeModelConfig {
  id: string;
  revision: string;
  dtype: ModelDtype;
  device: 'webgpu' | 'wasm';
}

export type WorkerRequest =
  | { type: 'load'; requestId: string; config: RuntimeModelConfig }
  | {
      type: 'generate';
      requestId: string;
      prompt: string;
      maxNewTokens: number;
      reasoning: boolean;
      temperature: number;
      topP: number;
    }
  | { type: 'abort'; requestId: string }
  | { type: 'unload'; requestId: string };

export type WorkerResponse =
  | { type: 'progress'; requestId: string; progress: LoadProgress }
  | { type: 'ready'; requestId: string; loadMs: number }
  | { type: 'token'; requestId: string; text: string }
  | { type: 'done'; requestId: string; tokenEvents: number; elapsedMs: number }
  | { type: 'aborted'; requestId: string }
  | { type: 'unloaded'; requestId: string }
  | { type: 'error'; requestId: string; message: string };

const REQUEST_TYPES = new Set(['load', 'generate', 'abort', 'unload']);
const RESPONSE_TYPES = new Set([
  'progress',
  'ready',
  'token',
  'done',
  'aborted',
  'unloaded',
  'error',
]);

export function isWorkerRequest(value: unknown): value is WorkerRequest {
  if (!value || typeof value !== 'object') return false;
  const message = value as Record<string, unknown>;
  if (typeof message.type !== 'string' || !REQUEST_TYPES.has(message.type)) return false;
  if (typeof message.requestId !== 'string' || message.requestId.length === 0) return false;

  if (message.type === 'load') {
    const config = message.config as Record<string, unknown> | undefined;
    return Boolean(
      config &&
        typeof config.id === 'string' &&
        typeof config.revision === 'string' &&
        typeof config.dtype === 'string' &&
        (config.device === 'webgpu' || config.device === 'wasm'),
    );
  }

  if (message.type === 'generate') {
    return (
      typeof message.prompt === 'string' &&
      typeof message.maxNewTokens === 'number' &&
      typeof message.reasoning === 'boolean' &&
      typeof message.temperature === 'number' &&
      typeof message.topP === 'number'
    );
  }

  return true;
}

export function isWorkerResponse(value: unknown): value is WorkerResponse {
  if (!value || typeof value !== 'object') return false;
  const message = value as Record<string, unknown>;
  if (typeof message.type !== 'string' || !RESPONSE_TYPES.has(message.type)) return false;
  if (typeof message.requestId !== 'string' || message.requestId.length === 0) return false;

  if (message.type === 'token') return typeof message.text === 'string';
  if (message.type === 'error') return typeof message.message === 'string';
  if (message.type === 'ready') return typeof message.loadMs === 'number';
  if (message.type === 'done') {
    return typeof message.tokenEvents === 'number' && typeof message.elapsedMs === 'number';
  }
  return true;
}
