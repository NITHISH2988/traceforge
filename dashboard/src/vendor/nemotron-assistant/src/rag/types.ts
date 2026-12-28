export interface SourceDocument {
  id: string;
  title: string;
  text: string;
  createdAt: number;
}

export interface TextChunk {
  id: string;
  docId: string;
  title: string;
  text: string;
  index: number;
}

export interface StoredChunk extends TextChunk {
  embedding: number[];
  embeddingModel: string;
  embeddingRevision: string;
}

export interface RetrievedChunk extends StoredChunk {
  score: number;
  citation: number;
}

export interface EmbeddingProvider {
  readonly id: string;
  readonly revision: string;
  load(onProgress?: (progress: { status: string; progress?: number; file?: string }) => void): Promise<void>;
  embed(texts: string[]): Promise<number[][]>;
  unload(): Promise<void>;
}
