import { tokenize } from './similarity';
import type { EmbeddingProvider } from './types';

/** Deterministic bag-of-tokens embedder for tests and the CI grounding eval. */
export class HashEmbedder implements EmbeddingProvider {
  readonly id = 'hash-embedder';
  readonly revision = '1';
  private readonly dim: number;

  constructor(dim = 64) {
    this.dim = dim;
  }

  async load(): Promise<void> {
    return;
  }

  async embed(texts: string[]): Promise<number[][]> {
    return texts.map((text) => hashedVector(text, this.dim));
  }

  async unload(): Promise<void> {
    return;
  }
}

export function hashedVector(text: string, dim = 64): number[] {
  const vector = new Array<number>(dim).fill(0);
  for (const token of tokenize(text)) {
    const index = hashToken(token) % dim;
    vector[index] += 1;
  }
  const norm = Math.sqrt(vector.reduce((sum, value) => sum + value * value, 0));
  if (norm === 0) return vector;
  return vector.map((value) => value / norm);
}

function hashToken(token: string): number {
  let hash = 2166136261;
  for (let i = 0; i < token.length; i += 1) {
    hash ^= token.charCodeAt(i);
    hash = Math.imul(hash, 16777619);
  }
  return hash >>> 0;
}
