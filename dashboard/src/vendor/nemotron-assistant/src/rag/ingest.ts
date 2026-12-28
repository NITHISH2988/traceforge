import { chunkText } from './chunk';
import type { EmbeddingProvider, SourceDocument, StoredChunk } from './types';
import type { VectorStore } from './store';

export async function ingestDocument(
  store: VectorStore,
  embedder: EmbeddingProvider,
  input: { title: string; text: string; id?: string },
): Promise<SourceDocument> {
  const text = input.text.trim();
  if (!text) throw new Error('Document text is empty.');

  const doc: SourceDocument = {
    id: input.id ?? crypto.randomUUID(),
    title: input.title.trim() || 'Untitled',
    text,
    createdAt: Date.now(),
  };

  const chunks = chunkText(doc.id, doc.title, doc.text);
  if (chunks.length === 0) throw new Error('Document produced no chunks.');

  const vectors = await embedder.embed(chunks.map((chunk) => chunk.text));
  const stored: StoredChunk[] = chunks.map((chunk, index) => ({
    ...chunk,
    embedding: vectors[index] ?? [],
    embeddingModel: embedder.id,
    embeddingRevision: embedder.revision,
  }));

  await store.putDocument(doc, stored);
  return doc;
}

export async function readUploadedFile(file: File): Promise<{ title: string; text: string }> {
  const name = file.name || 'upload';
  const lower = name.toLowerCase();
  if (lower.endsWith('.pdf')) {
    throw new Error('PDF upload is not enabled in the TraceForge dashboard.');
  }
  if (lower.endsWith('.txt') || lower.endsWith('.md') || file.type.startsWith('text/')) {
    return { title: name, text: await file.text() };
  }
  throw new Error('Use a .txt, .md, or .pdf file.');
}
