import type { RetrievedChunk } from './types';

export const ABSTAIN_TEXT = "I don't know from the provided sources.";

export function buildGroundedPrompt(question: string, chunks: RetrievedChunk[]): string {
  if (chunks.length === 0) {
    return [
      'Answer the question using only the sources below.',
      'There are no sources. Reply exactly:',
      ABSTAIN_TEXT,
      '',
      `Question: ${question}`,
    ].join('\n');
  }

  const sources = chunks
    .map(
      (chunk) =>
        `[${chunk.citation}] ${chunk.title} (chunk ${chunk.index + 1})\n${chunk.text}`,
    )
    .join('\n\n');

  return [
    'Answer the question using only the sources below.',
    'Cite sources inline like [1] or [2]. Use only those source numbers. Do not cite the trace.',
    `If the sources do not contain the answer, reply exactly: ${ABSTAIN_TEXT}`,
    'Do not use outside knowledge.',
    '',
    'Sources:',
    sources,
    '',
    `Question: ${question}`,
  ].join('\n');
}

export function extractCitations(answer: string): number[] {
  const found = new Set<number>();
  for (const match of answer.matchAll(/\[(\d+)\]/g)) {
    found.add(Number(match[1]));
  }
  return [...found].sort((a, b) => a - b);
}

export function citationRate(answer: string, chunks: RetrievedChunk[]): number {
  if (answer.includes(ABSTAIN_TEXT)) return 1;
  if (chunks.length === 0) {
    return 0;
  }
  const cited = extractCitations(answer);
  if (cited.length === 0) return 0;
  const valid = new Set(chunks.map((chunk) => chunk.citation));
  const good = cited.filter((id) => valid.has(id)).length;
  return good / cited.length;
}
