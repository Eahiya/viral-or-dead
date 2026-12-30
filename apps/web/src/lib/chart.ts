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
