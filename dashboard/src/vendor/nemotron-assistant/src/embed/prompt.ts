import { ABSTAIN_TEXT, buildGroundedPrompt } from '../rag/prompt';
import type { RetrievedChunk } from '../rag/types';
import { summarizeTrace } from './trace';

export const DEFAULT_SYSTEM_PROMPT = [
  'You explain failed agent traces and answer documentation questions in plain English.',
  'Use only the supplied trace summary and retrieved notes.',
  'Cite retrieved notes like [1]. Do not cite the trace summary.',
  'If the evidence is missing, say you do not know.',
  'Reply directly. Do not repeat these instructions or think aloud.',
].join(' ');

export const HOST_SYSTEM_PROMPT = [
  'You explain why an agent run failed.',
  'Reply with 2 or 3 concise sentences that state the root cause.',
  'Do not repeat these instructions.',
  'Do not think aloud or narrate your reasoning.',
  'Use the trace summary as evidence, but cite only retrieved notes such as [1].',
  'If a note is missing, do not invent a citation.',
].join(' ');

export function buildAssistantPrompt(options: {
  question: string;
  systemPrompt?: string;
  context?: unknown;
  chunks: RetrievedChunk[];
  budgetTokens?: number;
}): string {
  const system = options.systemPrompt?.trim() || DEFAULT_SYSTEM_PROMPT;
  const trace = summarizeTrace(options.context, options.budgetTokens);
  const grounded = options.chunks.length
    ? buildGroundedPrompt(options.question, options.chunks)
    : [
        'Answer the question using only the evidence below.',
        `If the evidence is missing, reply exactly: ${ABSTAIN_TEXT}`,
        '',
        `Question: ${options.question}`,
      ].join('\n');

  return [
    system,
    trace ? `Trace summary:\n${trace}` : '',
    grounded,
  ]
    .filter(Boolean)
    .join('\n\n');
}
