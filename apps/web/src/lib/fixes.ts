import type { FixReport } from "./api";
import { formatShare } from "./chart";

/** A change in the share watched, such as "+2.3 points". */
export function formatPoints(change: number): string {
  const points = (change * 100).toFixed(1);
  if (Number(points) === 0) return "0.0 points";
  return `${change > 0 ? "+" : "−"}${points.replace("-", "")} points`;
}

/** The result in one sentence, and how much of it any shorter video would get. */
export function summarise(
  { before, combined, fixes }: FixReport,
  duration: number,
  weakMoments: number,
): { title: string; detail: string } {
  if (combined) {
    const shorter = duration - combined.duration;
    return {
      title: `With the tested edits, the predicted share watched goes from ${formatShare(before)} to ${formatShare(combined.score)}.`,
      detail:
        shorter > 0.05
          ? `The cut gets ${shorter.toFixed(1)} s shorter. That alone gives ${formatPoints(combined.from_length)}, because shorter videos are watched further. The edits add ${formatPoints(combined.gain)}.`
          : `The length stays the same. The edits add ${formatPoints(combined.gain)}.`,
    };
  }
  if (fixes.length > 0) {
    return {
      title: "No edit to recommend.",
      detail: "These changes need new footage or sound, so their effect could not be tested.",
    };
  }
  return weakMoments > 0
    ? { title: "No fix to suggest.", detail: "Nothing that was tried improved the prediction." }
    : { title: "Nothing to fix.", detail: "No weak moment was found in this video." };
}

export function describeGain(gain: number | null, operations: number): string {
  if (operations === 0) return "Not tested";
  return gain === null ? "Tested together with the others" : `${formatPoints(gain)} of the share watched`;
}
