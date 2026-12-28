import type { ModelProvider } from '../providers/types';
import type { RetrievedChunk } from '../rag/types';

export interface Retriever {
  retrieve(question: string): Promise<RetrievedChunk[]>;
}

export interface AssistantHandle {
  setContext(context: unknown): void;
  ask(question: string): Promise<void>;
  destroy(): void;
}

export interface MountAssistantOptions {
  provider: ModelProvider;
  retriever?: Retriever;
  systemPrompt?: string;
  context?: unknown;
  title?: string;
  showReasoning?: boolean;
}
