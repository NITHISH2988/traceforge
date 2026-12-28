/// <reference lib="webworker" />

import { pipeline, type FeatureExtractionPipeline } from '@huggingface/transformers';
import { EMBEDDING_MODEL } from './embed-config';
import { configureOrtRuntime } from '../runtime/ort';

configureOrtRuntime('wasm');

let extractor: FeatureExtractionPipeline | null = null;

self.addEventListener('message', (event: MessageEvent<unknown>) => {
  void handle(event.data);
});

async function handle(raw: unknown): Promise<void> {
  if (!raw || typeof raw !== 'object') return;
  const message = raw as Record<string, unknown>;
  const requestId = typeof message.requestId === 'string' ? message.requestId : 'invalid';

  try {
    if (message.type === 'load') {
      extractor = await pipeline('feature-extraction', EMBEDDING_MODEL.id, {
        device: EMBEDDING_MODEL.device,
        dtype: EMBEDDING_MODEL.dtype,
        revision: EMBEDDING_MODEL.revision,
        progress_callback: (progress: { status: string; progress?: number; file?: string }) => {
          self.postMessage({ type: 'progress', requestId, progress });
        },
      });
      self.postMessage({ type: 'ready', requestId });
      return;
    }

    if (message.type === 'embed') {
      if (!extractor) throw new Error('Embedding model is not loaded.');
      const texts = Array.isArray(message.texts) ? message.texts.map(String) : [];
      const vectors: number[][] = [];
      for (const text of texts) {
        const output = await extractor(text, { pooling: 'mean', normalize: true });
        vectors.push(Array.from(output.data as Float32Array));
      }
      self.postMessage({ type: 'vectors', requestId, vectors });
      return;
    }

    if (message.type === 'unload') {
      if (extractor) {
        await extractor.dispose();
        extractor = null;
      }
      self.postMessage({ type: 'unloaded', requestId });
    }
  } catch (error) {
    self.postMessage({
      type: 'error',
      requestId,
      message: error instanceof Error ? error.message : String(error),
    });
  }
}
