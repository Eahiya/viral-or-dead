import { describe, expect, it } from "vitest";

import { describeInsights, readDraft, toDraft } from "./insights";

const EMPTY = { watch: "", skip: "", skipSecond: "3", graph: "" };

describe("entering real results", () => {
  it("turns percentages into shares and leaves out what was not entered", () => {
    expect(readDraft({ ...EMPTY, skip: "42%" })).toEqual({
      insights: { skip_rate: 0.42, skip_second: 3 },
    });
    expect(readDraft({ ...EMPTY, watch: "8,5" })).toEqual({ insights: { average_watch: 8.5 } });
  });

  it("reads one graph point per line", () => {
    expect(readDraft({ ...EMPTY, graph: "0 100\n\n 3   62% \n" })).toEqual({
      insights: {
        retention: [
          { time: 0, share: 1 },
          { time: 3, share: 0.62 },
        ],
      },
    });
  });

  it.each([
    [EMPTY, "at least one"],
    [{ ...EMPTY, watch: "long" }, "seconds"],
    [{ ...EMPTY, watch: "0" }, "seconds"],
    [{ ...EMPTY, skip: "140" }, "0 to 100"],
    [{ ...EMPTY, skip: "40", skipSecond: "" }, "which second"],
    [{ ...EMPTY, graph: "3 62\n5" }, "“5”"],
    [{ ...EMPTY, graph: "3 62 9" }, "“3 62 9”"],
    [{ ...EMPTY, graph: "3 162" }, "“3 162”"],
  ])("says what to correct", (draft, words) => {
    expect(readDraft(draft)).toEqual({ problem: expect.stringContaining(words) as string });
  });

  it("shows saved results the way they were typed", () => {
    const draft = { watch: "8.5", skip: "42.5", skipSecond: "3", graph: "0 100\n3 57.5" };
    const read = readDraft(draft);
    expect("insights" in read && toDraft(read.insights)).toEqual(draft);
    expect("insights" in read && describeInsights(read.insights)).toBe(
      "8.5 s watched on average, 43% skipped by 3 s, graph with 2 points",
    );
  });
});
