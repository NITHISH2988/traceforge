import type { MetricRow, RateBlock } from "./types";

export function formatRate(block: RateBlock | null | undefined): string {
  if (!block) return "n/a";
  return `${(block.rate * 100).toFixed(1)}%`;
}

export function formatMs(value: number | null | undefined): string {
  if (value == null) return "—";
  return `${value.toFixed(1)} ms`;
}

export function recoveryLabel(row: MetricRow): string {
  return formatRate(row.recovery);
}
