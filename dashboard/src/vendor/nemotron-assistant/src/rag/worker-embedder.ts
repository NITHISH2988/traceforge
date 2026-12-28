import { EMBEDDING_MODEL } from './embed-config';
import type { EmbeddingProvider } from './types';

export class WorkerEmbedder implements EmbeddingProvider {
  readonly id = EMBEDDING_MODEL.id;
  readonly revision = EMBEDDING_MODEL.revision;
  private worker: Worker | null = null;

  async load(
    onProgress?: (progress: { status: string; progress?: number; file?: string }) => void,
  ): Promise<void> {
    const worker = this.ensureWorker();
    await this.request(worker, { type: 'load' }, (message) => {
      if (message.type === 'progress' && onProgress) {
        onProgress(message.progress as { status: string; progress?: number; file?: string });
      }
    }, 'ready');
  }

  async embed(texts: string[]): Promise<number[][]> {
    const worker = this.ensureWorker();
    const response = await this.request(worker, { type: 'embed', texts }, undefined, 'vectors');
    return (response.vectors as number[][]) ?? [];
  }

  async unload(): Promise<void> {
    if (!this.worker) return;
    try {
      await this.request(this.worker, { type: 'unload' }, undefined, 'unloaded');
    } finally {
      this.worker.terminate();
      this.worker = null;
    }
  }

  private ensureWorker(): Worker {
    if (this.worker) return this.worker;
    this.worker = new Worker(new URL('./embed.worker.ts', import.meta.url), { type: 'module' });
    return this.worker;
  }

  private request(
    worker: Worker,
    payload: Record<string, unknown>,
    onInterim: ((message: Record<string, unknown>) => void) | undefined,
    doneType: string,
  ): Promise<Record<string, unknown>> {
    const requestId = crypto.randomUUID();
    return new Promise((resolve, reject) => {
      const onMessage = (event: MessageEvent<Record<string, unknown>>) => {
        const message = event.data;
        if (!message || message.requestId !== requestId) return;
        if (message.type === 'error') {
          worker.removeEventListener('message', onMessage);
          reject(new Error(String(message.message ?? 'Embedding worker failed')));
          return;
        }
        if (message.type === doneType) {
          worker.removeEventListener('message', onMessage);
          resolve(message);
          return;
        }
        onInterim?.(message);
      };
      worker.addEventListener('message', onMessage);
      worker.postMessage({ ...payload, requestId });
    });
  }
}
