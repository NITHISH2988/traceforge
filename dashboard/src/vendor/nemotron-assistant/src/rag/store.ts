import type { SourceDocument, StoredChunk } from './types';

const DB_NAME = 'nemotron-rag';
const DB_VERSION = 1;
const DOC_STORE = 'documents';
const CHUNK_STORE = 'chunks';

export interface VectorStore {
  listDocuments(): Promise<SourceDocument[]>;
  putDocument(doc: SourceDocument, chunks: StoredChunk[]): Promise<void>;
  deleteDocument(id: string): Promise<void>;
  listChunks(): Promise<StoredChunk[]>;
  clear(): Promise<void>;
}

export class MemoryVectorStore implements VectorStore {
  private documents = new Map<string, SourceDocument>();
  private chunks = new Map<string, StoredChunk>();

  async listDocuments(): Promise<SourceDocument[]> {
    return [...this.documents.values()].sort((a, b) => a.createdAt - b.createdAt);
  }

  async putDocument(doc: SourceDocument, chunks: StoredChunk[]): Promise<void> {
    this.documents.set(doc.id, doc);
    for (const [id, chunk] of this.chunks) {
      if (chunk.docId === doc.id) this.chunks.delete(id);
    }
    for (const chunk of chunks) this.chunks.set(chunk.id, chunk);
  }

  async deleteDocument(id: string): Promise<void> {
    this.documents.delete(id);
    for (const [chunkId, chunk] of this.chunks) {
      if (chunk.docId === id) this.chunks.delete(chunkId);
    }
  }

  async listChunks(): Promise<StoredChunk[]> {
    return [...this.chunks.values()];
  }

  async clear(): Promise<void> {
    this.documents.clear();
    this.chunks.clear();
  }
}

export class IndexedDbVectorStore implements VectorStore {
  private dbPromise: Promise<IDBDatabase> | null = null;

  async listDocuments(): Promise<SourceDocument[]> {
    const db = await this.open();
    const docs = await requestToPromise<SourceDocument[]>(
      db.transaction(DOC_STORE, 'readonly').objectStore(DOC_STORE).getAll(),
    );
    return docs.sort((a, b) => a.createdAt - b.createdAt);
  }

  async putDocument(doc: SourceDocument, chunks: StoredChunk[]): Promise<void> {
    const db = await this.open();
    const existing = await this.listChunks();
    const tx = db.transaction([DOC_STORE, CHUNK_STORE], 'readwrite');
    tx.objectStore(DOC_STORE).put(doc);
    for (const chunk of existing) {
      if (chunk.docId === doc.id) tx.objectStore(CHUNK_STORE).delete(chunk.id);
    }
    for (const chunk of chunks) tx.objectStore(CHUNK_STORE).put(chunk);
    await transactionDone(tx);
  }

  async deleteDocument(id: string): Promise<void> {
    const db = await this.open();
    const chunks = await this.listChunks();
    const tx = db.transaction([DOC_STORE, CHUNK_STORE], 'readwrite');
    tx.objectStore(DOC_STORE).delete(id);
    for (const chunk of chunks) {
      if (chunk.docId === id) tx.objectStore(CHUNK_STORE).delete(chunk.id);
    }
    await transactionDone(tx);
  }

  async listChunks(): Promise<StoredChunk[]> {
    const db = await this.open();
    return requestToPromise<StoredChunk[]>(
      db.transaction(CHUNK_STORE, 'readonly').objectStore(CHUNK_STORE).getAll(),
    );
  }

  async clear(): Promise<void> {
    const db = await this.open();
    const tx = db.transaction([DOC_STORE, CHUNK_STORE], 'readwrite');
    tx.objectStore(DOC_STORE).clear();
    tx.objectStore(CHUNK_STORE).clear();
    await transactionDone(tx);
  }

  private open(): Promise<IDBDatabase> {
    if (this.dbPromise) return this.dbPromise;
    this.dbPromise = new Promise((resolve, reject) => {
      const request = indexedDB.open(DB_NAME, DB_VERSION);
      request.onupgradeneeded = () => {
        const db = request.result;
        if (!db.objectStoreNames.contains(DOC_STORE)) {
          db.createObjectStore(DOC_STORE, { keyPath: 'id' });
        }
        if (!db.objectStoreNames.contains(CHUNK_STORE)) {
          db.createObjectStore(CHUNK_STORE, { keyPath: 'id' });
        }
      };
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error ?? new Error('IndexedDB open failed'));
    });
    return this.dbPromise;
  }
}

function requestToPromise<T>(request: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error ?? new Error('IndexedDB request failed'));
  });
}

function transactionDone(tx: IDBTransaction): Promise<void> {
  return new Promise((resolve, reject) => {
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error ?? new Error('IndexedDB transaction failed'));
    tx.onabort = () => reject(tx.error ?? new Error('IndexedDB transaction aborted'));
  });
}
