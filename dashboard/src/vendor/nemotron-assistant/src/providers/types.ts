export interface LoadProgress {
  status: string;
  file?: string;
  loaded?: number;
  total?: number;
  progress?: number;
}

export interface LoadOptions {
  onProgress?: (progress: LoadProgress) => void;
  signal?: AbortSignal;
}

export interface GenerateRequest {
  prompt: string;
  maxNewTokens?: number;
  reasoning?: boolean;
  temperature?: number;
  topP?: number;
}

export interface GenerateStats {
  tokenEvents: number;
  elapsedMs: number;
}

export interface ModelProvider {
  readonly id: string;
  load(options?: LoadOptions): Promise<void>;
  generateStream(request: GenerateRequest): AsyncIterable<string>;
  abort(): void;
  unload(): Promise<void>;
}
