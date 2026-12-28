import type { RetrievedChunk } from './types';

export function sanitizeCitationMarkers(answer: string, chunks: RetrievedChunk[]): string {
  const valid = new Set(chunks.map((chunk) => chunk.citation));
  return answer
    .replace(/\s*\[(\d+)\]/g, (match, raw: string) => (valid.has(Number(raw)) ? match : ''))
    .replace(/[ \t]{2,}/g, ' ')
    .replace(/ +([.,;:!?])/g, '$1')
    .trim();
}
