import type { MetricRow, RateBlock } from "./types";

export function formatRate(block: RateBlock | null | undefined): string {
  if (!block) return "n/a";
  // Match the published report's one-decimal percent. JS toFixed rounds 53.25 up to 53.3.
  const percent = block.rate * 100;
  const scaled = percent * 10;
  const floor = Math.floor(scaled + 1e-8);
  const fraction = scaled - floor;
  const rounded = Math.abs(fraction - 0.5) < 1e-8 ? (floor % 2 === 0 ? floor : floor + 1) : Math.round(scaled);
  return `${(rounded / 10).toFixed(1)}%`;
}

export function formatMs(value: number | null | undefined): string {
  if (value == null) return "—";
  return `${value.toFixed(1)} ms`;
}

export function recoveryLabel(row: MetricRow): string {
  return formatRate(row.recovery);
}
