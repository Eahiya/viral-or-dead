import { describe, expect, it } from "vitest";

import type { CalibrationRun, Entry, Method } from "./api";
import { judge, summariseEntries } from "./scoreboard";

const entry = (inside: boolean | null) =>
  ({ outcome: inside === null ? null : { inside } }) as Entry;

const run = (mismatch: Record<Method, number>, in_use: boolean) =>
  ({
    in_use,
    calibration: { version: 2, reels: 14 },
    evaluation: {
      scores: Object.entries(mismatch).map(([method, m]) => ({ method, mismatch: m })),
    },
  }) as unknown as CalibrationRun;

describe("the scoreboard", () => {
  it("counts misses and predictions without results", () => {
    expect(summariseEntries([entry(true), entry(false), entry(null)])).toBe(
      "1 of 2 landed inside the predicted range. 1 is waiting for real results.",
    );
    expect(summariseEntries([entry(null), entry(null)])).toBe("2 are waiting for real results.");
  });

  it("says when the model does not beat the baselines", () => {
    const poor = { calibrated: 0.2, heuristic: 0.25, average_curve: 0.1, duration_only: 0.2 };
    expect(judge(run(poor, true)).headline).toContain("does not clearly beat");
    expect(judge(run({ ...poor, average_curve: 0.3 }, true)).headline).toContain("only one");
  });

  it("does not call a tiny lead a win", () => {
    const close = { calibrated: 0.116, heuristic: 0.17, average_curve: 0.19, duration_only: 0.118 };
    expect(judge(run(close, true)).headline).toContain("only one");
  });

  it("judges the model that is really in use", () => {
    const scores = { calibrated: 0.1, heuristic: 0.3, average_curve: 0.2, duration_only: 0.25 };
    expect(judge(run(scores, true)).headline).toContain("beats both");
    expect(judge(run(scores, true)).detail).toContain("Trained model v2");
    expect(judge(run(scores, false)).headline).toContain("does not clearly beat");
    expect(judge(run(scores, false)).detail).toContain("as written");
  });
});
