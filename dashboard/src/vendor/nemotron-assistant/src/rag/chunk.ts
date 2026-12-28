import type { TextChunk } from './types';

export interface ChunkOptions {
  maxChars?: number;
  overlapChars?: number;
}

const DEFAULT_MAX_CHARS = 900;
const DEFAULT_OVERLAP_CHARS = 120;

export function chunkText(
  docId: string,
  title: string,
  text: string,
  options: ChunkOptions = {},
): TextChunk[] {
  const maxChars = options.maxChars ?? DEFAULT_MAX_CHARS;
  const overlapChars = Math.min(options.overlapChars ?? DEFAULT_OVERLAP_CHARS, Math.floor(maxChars / 2));
  const normalized = text.replace(/\r\n/g, '\n').replace(/[ \t]+\n/g, '\n').trim();
  if (!normalized) return [];

  const paragraphs = normalized.split(/\n{2,}/).map((part) => part.trim()).filter(Boolean);
  const pieces: string[] = [];
  let buffer = '';

  const flush = () => {
    if (buffer.trim()) pieces.push(buffer.trim());
    buffer = '';
  };

  for (const paragraph of paragraphs) {
    if (paragraph.length > maxChars) {
      flush();
      pieces.push(...splitLong(paragraph, maxChars, overlapChars));
      continue;
    }
    if (!buffer) {
      buffer = paragraph;
      continue;
    }
    if (`${buffer}\n\n${paragraph}`.length <= maxChars) {
      buffer = `${buffer}\n\n${paragraph}`;
    } else {
      flush();
      buffer = paragraph;
    }
  }
  flush();

  return pieces.map((chunk, index) => ({
    id: `${docId}:${index}`,
    docId,
    title,
    text: chunk,
    index,
  }));
}

function splitLong(text: string, maxChars: number, overlapChars: number): string[] {
  const chunks: string[] = [];
  let start = 0;
  while (start < text.length) {
    let end = Math.min(start + maxChars, text.length);
    if (end < text.length) {
      const slice = text.slice(start, end);
      const breakAt = Math.max(slice.lastIndexOf('. '), slice.lastIndexOf(' '), slice.lastIndexOf('\n'));
      if (breakAt > maxChars * 0.5) {
        end = start + breakAt + 1;
      }
    }
    chunks.push(text.slice(start, end).trim());
    if (end >= text.length) break;
    start = Math.max(end - overlapChars, start + 1);
  }
  return chunks.filter(Boolean);
}
