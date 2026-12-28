import { isAbortLikeError } from '../errors';
import { sanitizeCitationMarkers } from '../rag/citations';
import { visibleGeneration } from '../stream/reasoning';
import { renderMarkdown } from '../ui/markdown';
import { buildAssistantPrompt } from './prompt';
import { summarizeTrace, TRACE_TOKEN_BUDGET } from './trace';
import type { AssistantHandle, MountAssistantOptions } from './types';
import type { RetrievedChunk } from '../rag/types';

export function mountAssistant(
  el: HTMLElement,
  options: MountAssistantOptions,
): AssistantHandle {
  const root = document.createElement('section');
  root.className = 'assistant';
  root.setAttribute('aria-label', options.title ?? 'Trace assistant');

  const status = document.createElement('p');
  status.className = 'assistant-status';
  status.id = `assistant-status-${crypto.randomUUID()}`;
  status.setAttribute('role', 'status');
  status.setAttribute('aria-live', 'polite');
  status.textContent = 'Ready.';

  const log = document.createElement('div');
  log.className = 'assistant-log';
  log.setAttribute('role', 'log');
  log.setAttribute('aria-relevant', 'additions');
  log.tabIndex = 0;

  const form = document.createElement('form');
  form.className = 'assistant-form';

  const label = document.createElement('label');
  label.className = 'field';
  const labelText = document.createElement('span');
  labelText.textContent = 'Ask about this trace or the notes';
  const input = document.createElement('textarea');
  input.rows = 3;
  input.maxLength = 4000;
  input.required = true;
  input.placeholder = 'Why did this fail?';
  label.append(labelText, input);

  const actions = document.createElement('div');
  actions.className = 'row';
  const send = document.createElement('button');
  send.type = 'submit';
  send.textContent = 'Send';
  const stop = document.createElement('button');
  stop.type = 'button';
  stop.className = 'ghost';
  stop.textContent = 'Stop';
  stop.disabled = true;
  actions.append(send, stop);
  form.append(label, actions);

  root.append(status, log, form);
  el.replaceChildren(root);

  let context = options.context;
  let busy = false;
  let stopped = false;

  const setStatus = (text: string) => {
    status.textContent = text;
  };

  const ask = async (question: string) => {
    const trimmed = question.trim();
    if (!trimmed || busy) return;
    busy = true;
    stopped = false;
    send.disabled = true;
    stop.disabled = false;
    setStatus('Generating…');

    appendMessage(log, 'user', trimmed);
    const assistant = appendMessage(log, 'assistant', '');
    const body = assistant.querySelector('.assistant-body') as HTMLElement;
    const showReasoning = options.showReasoning === true;

    try {
      const chunks = options.retriever ? await options.retriever.retrieve(trimmed) : [];
      const prompt = buildAssistantPrompt({
        question: trimmed,
        systemPrompt: options.systemPrompt,
        context,
        chunks,
        budgetTokens: options.provider.id.includes('Qwen')
          ? TRACE_TOKEN_BUDGET.qwen
          : TRACE_TOKEN_BUDGET.nemotron,
      });

      let raw = '';
      const paint = () => {
        const visible = visibleGeneration(raw, showReasoning);
        body.innerHTML = renderMarkdown(sanitizeCitationMarkers(visible.answer, chunks));
        renderReasoning(assistant, visible.reasoning);
        log.scrollTop = log.scrollHeight;
      };

      for await (const token of options.provider.generateStream({ prompt })) {
        raw += token;
        paint();
      }
      paint();
      renderCitations(assistant, chunks);
      setStatus(stopped ? 'Stopped.' : 'Ready.');
    } catch (error) {
      if (stopped || isAbortLikeError(error)) {
        setStatus('Stopped.');
        return;
      }
      const message = error instanceof Error ? error.message : 'Generation failed.';
      body.textContent = message;
      setStatus(message);
      const retry = document.createElement('button');
      retry.type = 'button';
      retry.className = 'ghost';
      retry.textContent = 'Retry';
      retry.addEventListener('click', () => {
        void ask(trimmed);
      });
      assistant.append(retry);
    } finally {
      busy = false;
      send.disabled = false;
      stop.disabled = true;
    }
  };

  form.addEventListener('submit', (event) => {
    event.preventDefault();
    const question = input.value;
    input.value = '';
    void ask(question);
  });

  input.addEventListener('keydown', (event) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      form.requestSubmit();
    }
  });

  stop.addEventListener('click', () => {
    stopped = true;
    options.provider.abort();
    setStatus('Stopped.');
  });

  return {
    setContext(next) {
      const budget = options.provider.id.includes('Qwen')
        ? TRACE_TOKEN_BUDGET.qwen
        : options.provider.id.includes('extractive')
          ? TRACE_TOKEN_BUDGET.extractive
          : TRACE_TOKEN_BUDGET.nemotron;
      context = next == null || typeof next === 'string' ? next : summarizeTrace(next, budget);
    },
    ask,
    destroy() {
      options.provider.abort();
      el.replaceChildren();
    },
  };
}

function appendMessage(log: HTMLElement, role: 'user' | 'assistant', text: string): HTMLElement {
  const article = document.createElement('article');
  article.className = `assistant-msg assistant-msg-${role}`;
  const heading = document.createElement('h3');
  heading.textContent = role === 'user' ? 'You' : 'Assistant';
  const body = document.createElement('div');
  body.className = 'assistant-body';
  if (role === 'user') body.textContent = text;
  else body.innerHTML = renderMarkdown(text);
  article.append(heading, body);

  if (role === 'assistant') {
    const copy = document.createElement('button');
    copy.type = 'button';
    copy.className = 'ghost copy-btn';
    copy.textContent = 'Copy';
    copy.addEventListener('click', async () => {
      await navigator.clipboard.writeText(body.textContent ?? '');
      copy.textContent = 'Copied';
      window.setTimeout(() => {
        copy.textContent = 'Copy';
      }, 1200);
    });
    article.append(copy);
  }

  log.append(article);
  return article;
}

function renderReasoning(article: HTMLElement, reasoning: string | null): void {
  const existing = article.querySelector('.assistant-reasoning');
  if (!reasoning) {
    existing?.remove();
    return;
  }
  const block = existing ?? document.createElement('details');
  block.className = 'assistant-reasoning';
  block.replaceChildren();
  const summary = document.createElement('summary');
  summary.textContent = 'Reasoning trace';
  const body = document.createElement('p');
  body.textContent = reasoning;
  block.append(summary, body);
  if (!existing) article.append(block);
}

function renderCitations(article: HTMLElement, chunks: RetrievedChunk[]): void {
  if (chunks.length === 0) return;
  const wrap = document.createElement('div');
  wrap.className = 'citations';
  for (const chunk of chunks) {
    const details = document.createElement('details');
    const summary = document.createElement('summary');
    summary.textContent = `[${chunk.citation}] ${chunk.title}`;
    const body = document.createElement('p');
    body.textContent = chunk.text;
    details.append(summary, body);
    wrap.append(details);
  }
  article.append(wrap);
}
