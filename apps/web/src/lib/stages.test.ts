import { describe, expect, it } from "vitest";

import type { Progress, Stage } from "./api";
import { textMoments } from "./content";
import { stageRows } from "./stages";

const at = (stage: Stage | null, progress = 0): Progress => ({
  status: stage ? "running" : "queued",
  stage,
  progress,
  error: null,
});
const states = (progress: Progress, hasAudio = true) =>
  stageRows(progress, hasAudio).map((row) => row.state);

describe("stageRows", () => {
  it("shows nothing as finished while the job is queued", () => {
    expect(new Set(states(at(null)))).toEqual(new Set(["Waiting"]));
  });

  it("shows the reported share of the current stage", () => {
    expect(states(at("text", 0.42))).toEqual(["Done", "Done", "Done", "42%", "Waiting", "Waiting"]);
    expect(states(at("visuals"))[0]).toBe("Running");
  });

  it("never claims to have measured sound that is not there", () => {
    const rows = states(at("prediction"), false);
    expect(rows[1]).toBe("No audio track");
    expect(rows[4]).toBe("No audio track");
  });
});

describe("textMoments", () => {
  const sample = (time: number, ...lines: string[]) => ({
    time,
    lines: lines.map((text) => ({ text })),
  });

  it("lists each text once, when it appears", () => {
    expect(
      textMoments([sample(0), sample(0.5, "STOP"), sample(1, "STOP"), sample(2, "GO", "NOW")]),
    ).toEqual([
      { time: 0.5, text: "STOP" },
      { time: 2, text: "GO NOW" },
    ]);
  });

  it("lists text again when it comes back", () => {
    const moments = textMoments([sample(0, "STOP"), sample(1), sample(2, "STOP")]);
    expect(moments.map((m) => m.time)).toEqual([0, 2]);
  });
});
