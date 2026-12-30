import { describe, expect, it } from "vitest";

import { MAX_UPLOAD_BYTES, precheck } from "./api";
import {
  bandPath,
  formatTime,
  heartbeatPath,
  linePath,
  readAt,
  spreadMarkers,
  timeTicks,
} from "./chart";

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

describe("readAt", () => {
  it("reads between seconds and stays inside the video", () => {
    expect(readAt(points, 0.5)).toEqual({ time: 0.5, retention: 0.75, low: 0.7, high: 0.8 });
    expect(readAt(points, -1)).toBe(points[0]);
    expect(readAt(points, 9)).toBe(points[1]);
  });
});

describe("heartbeatPath", () => {
  const wide = { x: (t: number) => t * 50, y: (r: number) => 100 - r * 100 };
  const steady = Array.from({ length: 11 }, (_, time) => {
    const retention = 1 - time * 0.05;
    return { time, retention, low: retention, high: retention };
  });
  const vertices = (path: string) =>
    path
      .slice(1)
      .split("L")
      .map((pair) => pair.split(" ").map(Number) as [number, number]);
  /** How far each vertex stands above the true curve. */
  const heights = (path: string) => vertices(path).map(([x, y]) => x / 10 - y);

  it("goes through the true value wherever there is no beat", () => {
    const path = vertices(heartbeatPath(steady, [], wide, 30));
    expect(path[0]).toEqual([0, 0]);
    expect(path.at(-1)).toEqual([500, 50]);
  });

  it("beats more weakly as viewers leave", () => {
    const peaks = heights(heartbeatPath(steady, [], wide, 30)).filter((h) => h > 10);
    expect(peaks.length).toBeGreaterThan(5);
    expect(peaks).toEqual(peaks.toSorted((a, b) => b - a));
  });

  it("is flat at a predicted drop", () => {
    const path = heartbeatPath(steady, [4], wide, 30);
    const inside = vertices(path).filter(([x]) => x >= 200 && x <= 250);
    expect(inside).toEqual([
      [200, 20],
      [250, 25],
    ]);
  });
});

describe("spreadMarkers", () => {
  it("separates markers without leaving the plot or changing their order", () => {
    expect(spreadMarkers([50, 10, 90], 20, 0, 100)).toEqual([50, 10, 90]);
    expect(spreadMarkers([98, 95, 99], 20, 0, 100)).toEqual([80, 60, 100]);
    expect(spreadMarkers([1, 0], 20, 0, 100)).toEqual([20, 0]);
  });
});

describe("precheck", () => {
  it("rejects empty and oversized files only", () => {
    expect(precheck({ size: 0 })).toMatch(/empty/);
    expect(precheck({ size: MAX_UPLOAD_BYTES + 1 })).toMatch(/200 MB/);
    expect(precheck({ size: MAX_UPLOAD_BYTES })).toBeNull();
  });
});
