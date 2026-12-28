import { cosineSimilarity, hybridScore, lexicalScore } from './similarity';
import type { RetrievedChunk, StoredChunk } from './types';

export interface RetrieveOptions {
  topK?: number;
  minScore?: number;
}

export function retrieveChunks(
  query: string,
  queryEmbedding: number[],
  chunks: StoredChunk[],
  options: RetrieveOptions = {},
): RetrievedChunk[] {
  const topK = options.topK ?? 4;
  const minScore = options.minScore ?? 0.05;

  const ranked = chunks
    .map((chunk) => {
      const dense = cosineSimilarity(queryEmbedding, chunk.embedding);
      const lexical = lexicalScore(query, `${chunk.title} ${chunk.text}`);
      return {
        ...chunk,
        score: hybridScore(dense, lexical),
      };
    })
    .filter((chunk) => chunk.score >= minScore)
    .sort((a, b) => b.score - a.score)
    .slice(0, topK);

  return ranked.map((chunk, index) => ({
    ...chunk,
    citation: index + 1,
  }));
}
