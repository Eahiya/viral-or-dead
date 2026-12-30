import { describe, expect, it } from "vitest";

import type { FixReport } from "./api";
import { describeGain, formatPoints, summarise } from "./fixes";

const report = (changes: Partial<FixReport>): FixReport => ({
  source: "Rule-based",
  note: null,
  fixes: [],
  before: 0.4,
  combined: null,
  caveat: "",
  ...changes,
});
const fix = { second: 1, cause: "", change: "", operations: [], evidence: [], gain: null };

describe("formatPoints", () => {
  it("always shows the direction, and none for nothing", () => {
    expect(formatPoints(0.0234)).toBe("+2.3 points");
    expect(formatPoints(-0.0234)).toBe("−2.3 points");
    expect(formatPoints(-0.0001)).toBe("0.0 points");
  });
});

describe("summarise", () => {
  it("separates what the length gives from what the edits give", () => {
    const combined = { duration: 14, score: 0.62, from_length: 0.024, gain: 0.196 };
    const { title, detail } = summarise(report({ combined }), 20, 3);
    expect(title).toContain("from 40% to 62%");
    expect(detail).toContain("6.0 s shorter");
    expect(detail).toContain("alone gives +2.4 points");
    expect(detail).toContain("edits add +19.6 points");
  });
  it("does not mention the length when it stays the same", () => {
    const combined = { duration: 20, score: 0.42, from_length: 0, gain: 0.02 };
    expect(summarise(report({ combined }), 20, 3).detail).not.toContain("shorter");
  });
  it("says that advice was not tested", () => {
    expect(summarise(report({ fixes: [fix] }), 20, 1).detail).toContain("could not be tested");
  });
  it("tells a strong video from a search that found nothing", () => {
    expect(summarise(report({}), 20, 0).title).toBe("Nothing to fix.");
    expect(summarise(report({}), 20, 2).title).toBe("No fix to suggest.");
  });
});

describe("describeGain", () => {
  it("never shows a number that was not tested", () => {
    expect(describeGain(null, 0)).toBe("Not tested");
    expect(describeGain(null, 1)).toBe("Tested together with the others");
    expect(describeGain(0.05, 1)).toBe("+5.0 points of the share watched");
  });
});
