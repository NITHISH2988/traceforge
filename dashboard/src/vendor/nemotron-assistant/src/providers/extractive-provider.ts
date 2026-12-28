import type { GenerateRequest, LoadOptions, ModelProvider } from './types';

export class ExtractiveModelProvider implements ModelProvider {
  readonly id = 'extractive/summary';
  private aborted = false;
  private summary: string;

  constructor(summary: string) {
    this.summary = summary;
  }

  setSummary(summary: string): void {
    this.summary = summary;
  }

  async load(_options?: LoadOptions): Promise<void> {
    this.aborted = false;
  }

  async *generateStream(_request: GenerateRequest): AsyncIterable<string> {
    this.aborted = false;
    const text = this.summary || "I don't know from the provided sources.";
    for (const token of text.split(/(\s+)/)) {
      if (this.aborted) return;
      yield token;
    }
  }

  abort(): void {
    this.aborted = true;
  }

  async unload(): Promise<void> {
    this.aborted = true;
  }
}
