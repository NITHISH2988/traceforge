import type { Span, TraceDetail } from "./types";

/** Documented estimate only. reports/v1 does not store a billed cost. */
export const TOKEN_PRICING = {
  label: "scripted-mock estimate",
  inputPerMillionUsd: 0.15,
  outputPerMillionUsd: 0.6,
  note: "Uses the same list prices as gpt-4o-mini input/output tokens. This is an estimate, not an invoice.",
};

export function traceTokenCost(trace: TraceDetail | null): { usd: number | null; input: number; output: number } {
  if (!trace) return { usd: null, input: 0, output: 0 };
  let input = 0;
  let output = 0;
  for (const span of trace.spans) {
    input += numberAttr(span, "gen_ai.usage.input_tokens");
    output += numberAttr(span, "gen_ai.usage.output_tokens");
  }
  if (input === 0 && output === 0) return { usd: null, input, output };
  const usd = (input * TOKEN_PRICING.inputPerMillionUsd + output * TOKEN_PRICING.outputPerMillionUsd) / 1_000_000;
  return { usd, input, output };
}

export function formatUsd(value: number | null): string {
  if (value == null) return "n/a";
  if (value < 0.0001) return `$${value.toFixed(6)}`;
  return `$${value.toFixed(4)}`;
}

function numberAttr(span: Span, key: string): number {
  const value = span.attributes?.[key];
  return typeof value === "number" && Number.isFinite(value) ? value : 0;
}
