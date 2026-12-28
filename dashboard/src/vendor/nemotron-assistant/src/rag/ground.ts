import { buildGroundedPrompt } from './prompt';
import { retrieveChunks } from './retrieve';
import type { EmbeddingProvider, RetrievedChunk } from './types';
import type { VectorStore } from './store';

export async function groundQuestion(
  question: string,
  store: VectorStore,
  embedder: EmbeddingProvider,
  topK = 4,
): Promise<{ prompt: string; chunks: RetrievedChunk[] }> {
  const stored = await store.listChunks();
  if (stored.length === 0) {
    return { prompt: question, chunks: [] };
  }
  const [queryEmbedding] = await embedder.embed([question]);
  const chunks = retrieveChunks(question, queryEmbedding ?? [], stored, { topK });
  return {
    prompt: buildGroundedPrompt(question, chunks),
    chunks,
  };
}
