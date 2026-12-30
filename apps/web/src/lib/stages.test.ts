import { describe, expect, it } from "vitest";

import type { Progress, Stage } from "./api";
import { CUT_ORDER, stageRows } from "./stages";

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

describe("the stages of a new cut", () => {
  it("start with rendering and leave out what has no audio", () => {
    const rows = stageRows(
      { status: "running", stage: "rendering", progress: 0.42, error: null },
      false,
      CUT_ORDER,
    );
    expect(rows[0]).toMatchObject({ label: "Rendering the new cut", state: "42%" });
    expect(rows.find((r) => r.stage === "speech")!.phase).toBe("skipped");
    expect(rows.some((r) => r.stage === "prediction")).toBe(false);
  });
});
