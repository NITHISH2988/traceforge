import type { GenerateRequest, LoadOptions, ModelProvider } from './types';

export class DemoModelProvider implements ModelProvider {
  readonly id = 'demo/trace-explainer';
  private aborted = false;

  async load(_options?: LoadOptions): Promise<void> {
    this.aborted = false;
  }

  async *generateStream(request: GenerateRequest): AsyncIterable<string> {
    this.aborted = false;
    const text = demoAnswer(request.prompt);
    for (const token of text.split(/(\s+)/)) {
      if (this.aborted) return;
      yield token;
      await wait(12);
    }
  }

  abort(): void {
    this.aborted = true;
  }

  async unload(): Promise<void> {
    this.aborted = true;
  }
}

function demoAnswer(prompt: string): string {
  if (/run_1842|why did this fail|inlet/i.test(prompt)) {
    return [
      'The run failed because the live manual lookup timed out after 8 seconds.',
      'The retry reused a stale cached page from 2025-11-02, which still listed the inlet target as 19 C.',
      'The current Harbor Lab note says the target is 22 C [1].',
    ].join(' ');
  }
  return "I don't know from the provided sources.";
}

function wait(ms: number): Promise<void> {
  return new Promise((resolve) => {
    setTimeout(resolve, ms);
  });
}
