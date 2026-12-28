import { describe, expect, it } from "vitest";
import { formatMs, formatRate, recoveryLabel } from "./metrics";
import type { MetricRow } from "./types";

describe("metric formatting", () => {
  it("formats rates and missing recovery", () => {
    expect(formatRate({ rate: 0.844, ci95: { low: 0.8, high: 0.88 } })).toBe("84.4%");
    expect(formatRate(null)).toBe("n/a");
    expect(formatMs(12.34)).toBe("12.3 ms");
    const row = { recovery: null } as MetricRow;
    expect(recoveryLabel(row)).toBe("n/a");
  });
});
