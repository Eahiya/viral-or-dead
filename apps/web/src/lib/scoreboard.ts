import type { CalibrationRun, Entry, Method, MethodScore } from "./api";

export const METHOD_NAMES: Record<Method, string> = {
  calibrated: "Rules adjusted to your reels",
  heuristic: "Rules as written",
  average_curve: "Baseline: average curve",
  duration_only: "Baseline: length only",
};

/** How the locked predictions did, counting the ones nobody has checked yet. */
export function summariseEntries(entries: Entry[]): string {
  const known = entries.filter((e) => e.outcome);
  const waiting = entries.length - known.length;
  const inside = known.filter((e) => e.outcome!.inside).length;
  const parts = [];
  if (known.length > 0) {
    parts.push(`${inside} of ${known.length} landed inside the predicted range.`);
  }
  if (waiting > 0) {
    parts.push(`${waiting} ${waiting === 1 ? "is" : "are"} waiting for real results.`);
  }
  return parts.join(" ");
}

// With a few dozen reels, a lead smaller than this share is more likely luck than skill.
const CLEAR_LEAD = 0.01;

/** Whether the model in use is worth anything, in plain words. */
export function judge({ evaluation, in_use, calibration }: CalibrationRun): {
  headline: string;
  detail: string;
} {
  const of = (method: Method): MethodScore =>
    evaluation.scores.find((s) => s.method === method)!;
  const used = of(in_use ? "calibrated" : "heuristic");
  const beaten = [of("average_curve"), of("duration_only")].filter(
    (baseline) => baseline.mismatch - used.mismatch >= CLEAR_LEAD,
  ).length;
  return {
    headline:
      beaten === 2
        ? "The model beats both simple baselines."
        : beaten === 1
          ? "The model clearly beats only one of the two simple baselines."
          : "The model does not clearly beat the simple baselines.",
    detail: in_use
      ? `New predictions use Trained model v${calibration.version}: the rules, adjusted to ${calibration.reels} reels.`
      : "Adjusting the rules to your reels did not make them better on reels they had not seen, so predictions still use the rules as written.",
  };
}
