import type { CurvePoint } from "./api";

export type Scale = { x: (time: number) => number; y: (share: number) => number };

export function formatTime(seconds: number): string {
  const whole = Math.floor(seconds);
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

export const formatShare = (share: number): string => `${Math.round(share * 100)}%`;

/** Whole-second ticks, as many as fit without the labels touching. */
export function timeTicks(duration: number, width: number): number[] {
  const steps = [1, 2, 5, 10, 15, 30];
  const step = steps.find((s) => (s / duration) * width >= 48) ?? 60;
  return Array.from({ length: Math.floor(duration / step) + 1 }, (_, i) => i * step);
}

const at = (scale: Scale, time: number, share: number) =>
  `${scale.x(time).toFixed(1)} ${scale.y(share).toFixed(1)}`;

export function linePath(points: CurvePoint[], scale: Scale): string {
  return `M${points.map((p) => at(scale, p.time, p.retention)).join("L")}`;
}

export function bandPath(points: CurvePoint[], scale: Scale): string {
  const top = points.map((p) => at(scale, p.time, p.high));
  const bottom = points.toReversed().map((p) => at(scale, p.time, p.low));
  return `M${[...top, ...bottom].join("L")}Z`;
}

/** The curve between whole seconds, for a playhead that can stop anywhere. */
export function readAt(points: CurvePoint[], time: number): CurvePoint {
  const next = points.findIndex((p) => p.time >= time);
  if (next === 0) return points[0]!;
  if (next === -1) return points.at(-1)!;
  const a = points[next - 1]!;
  const b = points[next]!;
  const share = (time - a.time) / (b.time - a.time);
  const mix = (from: number, to: number) => from + (to - from) * share;
  return {
    time,
    retention: mix(a.retention, b.retention),
    low: mix(a.low, b.low),
    high: mix(a.high, b.high),
  };
}

const BEAT_WIDTH = 24;
const BEAT_GAP = 46;
// Across and up, as shares of the width and the height of one beat.
const BEAT_SHAPE = [
  [-0.5, 0],
  [-0.3, 0.14],
  [-0.18, 0],
  [-0.1, -0.12],
  [0, 1],
  [0.12, -0.42],
  [0.22, 0],
  [0.5, 0],
] as const;

/**
 * The curve as a heartbeat. Between beats the line follows the true values. A beat is as tall as the
 * share of viewers still watching, and there is none at a predicted drop: the line goes flat.
 */
export function heartbeatPath(
  points: CurvePoint[],
  dropSeconds: number[],
  scale: Scale,
  beatHeight: number,
): string {
  const start = scale.x(0);
  const end = scale.x(points.at(-1)!.time);
  const flat = dropSeconds.map((s) => [scale.x(s), scale.x(points[s + 1]?.time ?? s + 1)] as const);
  const timeAt = (x: number) => ((x - start) / (end - start)) * points.at(-1)!.time;

  const vertices = points.map((p) => [scale.x(p.time), scale.y(p.retention)] as const);
  const beats: (readonly [number, number])[][] = [];
  for (let centre = start + BEAT_GAP / 2; centre + BEAT_WIDTH / 2 <= end; centre += BEAT_GAP) {
    const [from, to] = [centre - BEAT_WIDTH / 2, centre + BEAT_WIDTH / 2];
    if (flat.some(([a, b]) => from < b && to > a)) continue;
    const height = beatHeight * readAt(points, timeAt(centre)).retention;
    beats.push(
      BEAT_SHAPE.map(([across, up]) => {
        const x = centre + across * BEAT_WIDTH;
        return [x, scale.y(readAt(points, timeAt(x)).retention) - up * height] as const;
      }),
    );
  }
  const outside = vertices.filter(
    ([x]) => !beats.some((beat) => x > beat[0]![0] && x < beat.at(-1)![0]),
  );
  const path = [...outside, ...beats.flat()].toSorted((a, b) => a[0] - b[0]);
  return `M${path.map(([x, y]) => `${x.toFixed(1)} ${y.toFixed(1)}`).join("L")}`;
}

/** Moves markers sideways, as little as needed, so none overlap. Keeps the order they came in. */
export function spreadMarkers(xs: number[], gap: number, min: number, max: number): number[] {
  const order = xs.map((_, i) => i).toSorted((a, b) => xs[a]! - xs[b]!);
  const placed = [...xs];
  let edge = min;
  for (const i of order) edge = (placed[i] = Math.max(placed[i]!, edge)) + gap;
  edge = max;
  for (const i of order.toReversed()) edge = (placed[i] = Math.min(placed[i]!, edge)) - gap;
  return placed;
}
