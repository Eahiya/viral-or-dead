import { describe, expect, it } from "vitest";

import { MAX_UPLOAD_BYTES, precheck } from "./api";
import { bandPath, formatTime, linePath, timeTicks } from "./chart";

const scale = { x: (t: number) => t * 10, y: (r: number) => 100 - r * 100 };
const points = [
  { time: 0, retention: 1, low: 1, high: 1 },
  { time: 1, retention: 0.5, low: 0.4, high: 0.6 },
];

describe("chart", () => {
  it("formats timecodes", () => {
    expect([0, 9.9, 60, 89.5].map(formatTime)).toEqual(["0:00", "0:09", "1:00", "1:29"]);
  });

  it("keeps ticks inside the video and at least 48 px apart", () => {
    for (const [duration, width] of [
      [3, 280],
      [30, 280],
      [90, 280],
      [90, 900],
    ] as const) {
      const ticks = timeTicks(duration, width);
      expect(ticks.at(-1)).toBeLessThanOrEqual(duration);
      expect(((ticks[1]! - ticks[0]!) / duration) * width).toBeGreaterThanOrEqual(48);
    }
  });

  it("draws the curve and a closed band around it", () => {
    expect(linePath(points, scale)).toBe("M0.0 0.0L10.0 50.0");
    expect(bandPath(points, scale)).toBe("M0.0 0.0L10.0 40.0L10.0 60.0L0.0 0.0Z");
  });
});

describe("precheck", () => {
  it("rejects empty and oversized files only", () => {
    expect(precheck({ size: 0 })).toMatch(/empty/);
    expect(precheck({ size: MAX_UPLOAD_BYTES + 1 })).toMatch(/200 MB/);
    expect(precheck({ size: MAX_UPLOAD_BYTES })).toBeNull();
  });
});
