import { mountAssistant } from './mount';
import type { AssistantHandle, MountAssistantOptions } from './types';

export class NemotronAssistantElement extends HTMLElement {
  private handle: AssistantHandle | null = null;
  private options: MountAssistantOptions | null = null;

  configure(options: MountAssistantOptions): void {
    this.options = options;
    this.handle?.destroy();
    this.handle = mountAssistant(this, this.options);
  }

  setContext(context: unknown): void {
    this.handle?.setContext(context);
  }

  disconnectedCallback(): void {
    this.handle?.destroy();
    this.handle = null;
  }
}

export function defineAssistantElement(tag = 'nemotron-assistant'): void {
  if (!customElements.get(tag)) {
    customElements.define(tag, NemotronAssistantElement);
  }
}
