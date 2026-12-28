export interface SplitGeneration {
  answer: string;
  reasoning: string;
}

const OPEN_TAG = '<think>';
const CLOSE_TAG = '</think>';

const PREAMBLE =
  /^(?:we need to|i need to|let me(?:\s+\w+){0,4}|the user (?:asked|wants|is asking)|using only (?:the )?(?:evidence|sources|notes)|answer the question|i should|okay[,.]?\s+(?:so\s+)?(?:the user|i need)|first[, ]+i(?:'ll| will))\b/i;

export function splitReasoning(raw: string): SplitGeneration {
  let answer = '';
  let reasoning = '';
  let index = 0;
  let inThink = false;

  while (index < raw.length) {
    if (!inThink) {
      const open = raw.indexOf(OPEN_TAG, index);
      if (open === -1) {
        const rest = raw.slice(index);
        answer += rest.slice(0, rest.length - partialTagSuffix(rest, OPEN_TAG).length);
        break;
      }
      answer += raw.slice(index, open);
      inThink = true;
      index = open + OPEN_TAG.length;
      continue;
    }

    const close = raw.indexOf(CLOSE_TAG, index);
    if (close === -1) {
      const rest = raw.slice(index);
      reasoning += rest.slice(0, rest.length - partialTagSuffix(rest, CLOSE_TAG).length);
      break;
    }
    reasoning += raw.slice(index, close);
    inThink = false;
    index = close + CLOSE_TAG.length;
  }

  return {
    answer: answer.replace(/^\s+/, ''),
    reasoning: reasoning.trim(),
  };
}

export function stripInstructionEcho(answer: string): string {
  const trimmed = answer.trim();
  if (!trimmed) return '';

  const sentences = trimmed.split(/(?<=[.!?])\s+/);
  let start = 0;
  while (start < sentences.length && PREAMBLE.test(sentences[start]!.trim())) {
    start += 1;
  }

  if (start === 0) {
    return looksLikeOpenPreamble(trimmed) ? '' : trimmed;
  }
  return sentences.slice(start).join(' ').trim();
}

export function visibleGeneration(
  raw: string,
  showReasoning: boolean,
): { answer: string; reasoning: string | null } {
  const split = splitReasoning(raw);
  return {
    answer: stripInstructionEcho(split.answer),
    reasoning: showReasoning && split.reasoning ? split.reasoning : null,
  };
}

function looksLikeOpenPreamble(text: string): boolean {
  return PREAMBLE.test(text) && !/[.!?]\s+\S/.test(text);
}

function partialTagSuffix(text: string, tag: string): string {
  const max = Math.min(text.length, tag.length - 1);
  for (let size = max; size > 0; size -= 1) {
    const suffix = text.slice(-size);
    if (tag.startsWith(suffix)) return suffix;
  }
  return '';
}
