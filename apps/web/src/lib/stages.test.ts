import { describe, expect, it } from "vitest";

import type { Progress, Stage } from "./api";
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
