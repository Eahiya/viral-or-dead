import { describe, expect, it } from "vitest";

import { phrases, textSpans } from "./content";

const sample = (time: number, ...lines: string[]) => ({
  time,
  lines: lines.map((text) => ({ text })),
});

describe("phrases", () => {
  it("joins words and splits at a pause", () => {
    expect(
      phrases([
        { start: 1, end: 1.4, text: "stop" },
        { start: 1.5, end: 2, text: "waiting" },
        { start: 3, end: 3.5, text: "start" },
      ]),
    ).toEqual([
      { start: 1, end: 2, text: "stop waiting" },
      { start: 3, end: 3.5, text: "start" },
    ]);
  });
});

describe("textSpans", () => {
  it("runs from the first sample with a text to the first without it", () => {
    const samples = [sample(0), sample(0.5, "STOP"), sample(1, "STOP"), sample(2, "GO", "NOW")];
    expect(textSpans(samples, 5)).toEqual([
      { start: 0.5, end: 2, text: "STOP" },
      { start: 2, end: 5, text: "GO NOW" },
    ]);
  });

  it("lists text again when it comes back", () => {
    const spans = textSpans([sample(0, "STOP"), sample(1), sample(2, "STOP")], 3);
    expect(spans.map((s) => [s.start, s.end])).toEqual([
      [0, 1],
      [2, 3],
    ]);
  });
});
