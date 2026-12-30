import type { Insights } from "./api";
import { formatShare } from "./chart";

/** The form as typed. Percentages are typed as 42, not 0.42. */
export type Draft = { watch: string; skip: string; skipSecond: string; graph: string };

const percent = (share: number) => String(Math.round(share * 1000) / 10);

export function toDraft(insights: Insights | null): Draft {
  return {
    watch: insights?.average_watch?.toString() ?? "",
    skip: insights?.skip_rate == null ? "" : percent(insights.skip_rate),
    skipSecond: String(insights?.skip_second ?? 3),
    graph: (insights?.retention ?? []).map((p) => `${p.time} ${percent(p.share)}`).join("\n"),
  };
}

function readNumber(text: string): number | null {
  const value = Number(text.trim().replace(/%$/, "").replace(",", "."));
  return text.trim() !== "" && Number.isFinite(value) ? value : null;
}

const inPercent = (value: number | null): value is number =>
  value !== null && value >= 0 && value <= 100;

/** What to send, or what to correct first. */
export function readDraft(draft: Draft): { insights: Insights } | { problem: string } {
  const insights: Insights = {};
  if (draft.watch.trim()) {
    const watch = readNumber(draft.watch);
    if (watch === null || watch <= 0) return { problem: "Average watch time must be in seconds." };
    insights.average_watch = watch;
  }
  if (draft.skip.trim()) {
    const skip = readNumber(draft.skip);
    if (!inPercent(skip)) return { problem: "The skip rate must be from 0 to 100%." };
    const second = readNumber(draft.skipSecond);
    if (second === null || second <= 0) return { problem: "Say which second the skip rate is for." };
    insights.skip_rate = skip / 100;
    insights.skip_second = second;
  }
  const lines = draft.graph.split("\n").filter((line) => line.trim());
  if (lines.length > 0) {
    insights.retention = [];
    for (const line of lines) {
      const [time, share, ...rest] = line.trim().split(/\s+/).map(readNumber);
      if (time == null || time < 0 || !inPercent(share ?? null) || rest.length > 0) {
        return { problem: `“${line.trim()}” is not a second and a percentage, such as 3 62.` };
      }
      insights.retention.push({ time, share: share! / 100 });
    }
  }
  if (Object.keys(insights).length === 0) return { problem: "Enter at least one result." };
  return { insights };
}

/** The results in a few words. */
export function describeInsights(insights: Insights): string {
  const { average_watch, skip_rate, skip_second, retention } = insights;
  return [
    average_watch != null && `${average_watch.toFixed(1)} s watched on average`,
    skip_rate != null && `${formatShare(skip_rate)} skipped by ${skip_second} s`,
    retention && `graph with ${retention.length} ${retention.length === 1 ? "point" : "points"}`,
  ]
    .filter(Boolean)
    .join(", ");
}
