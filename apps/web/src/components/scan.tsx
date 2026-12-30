"use client";

import { useReducedMotion } from "motion/react";
import { useState, ViewTransition } from "react";

import { BEAT, FLAT } from "@/components/pulse-monitor";
import { type Analysis, videoUrl } from "@/lib/api";
import { received } from "@/lib/handoff";
import { type StageRow, stageRows } from "@/lib/stages";

export function Scan({ analysis }: { analysis: Analysis }) {
  const still = useReducedMotion();
  const [unplayable, setUnplayable] = useState(false);
  const running = analysis.status === "running";
  const rows = stageRows(analysis, analysis.video.has_audio);

  return (
    <div className="grid gap-x-14 gap-y-8 px-5 pt-2 pb-16 sm:px-10 md:grid-cols-[minmax(0,20rem)_1fr] md:items-center">
      <ViewTransition name="reel" share="reel" default="none">
        <div className="@container-size relative mx-auto aspect-9/16 w-44 overflow-hidden bg-panel md:w-full">
          <video
            src={videoUrl(analysis.id)}
            poster={received(analysis.id)?.poster}
            autoPlay={!still}
            muted
            loop
            playsInline
            preload="auto"
            aria-label={`Your reel, ${analysis.filename}`}
            onError={() => setUnplayable(true)}
            className="size-full object-contain"
          />
          {unplayable && (
            <p className="absolute inset-0 grid place-items-center p-4 text-center text-sm text-muted">
              This browser can’t show the video. The analysis still runs.
            </p>
          )}
          {running && (
            <div aria-hidden className="absolute inset-x-0 top-0 h-px animate-sweep bg-ink">
              <div className="absolute inset-x-0 bottom-0 h-16 bg-linear-to-t from-ink/25 to-transparent" />
            </div>
          )}
        </div>
      </ViewTransition>

      <div className="min-w-0">
        <h1 role="status" className="font-display text-title font-extrabold text-balance">
          {running ? "Examining your reel" : "Waiting to start"}
        </h1>
        <StageList rows={rows} />
      </div>
    </div>
  );
}

/** What a job has finished, is doing and still has to do. */
export function StageList({ rows }: { rows: StageRow[] }) {
  return (
    <>
      <div aria-hidden className="mt-8 grid h-20 auto-cols-fr grid-flow-col grid-rows-[100%] bg-panel sm:h-32">
        {rows.map((row) => (
          <StageBeat key={row.stage} row={row} />
        ))}
      </div>
      <ol className="mt-6 max-w-2xl">
        {rows.map((row) => (
          <li
            key={row.stage}
            aria-current={row.phase === "current" ? "step" : undefined}
            className={`flex justify-between gap-6 border-b border-rule py-3 ${
              row.phase === "waiting" || row.phase === "skipped" ? "text-muted" : ""
            } ${row.phase === "current" ? "font-semibold" : ""}`}
          >
            <span>{row.label}</span>
            <span className="shrink-0 tabular-nums">{row.state}</span>
          </li>
        ))}
      </ol>
    </>
  );
}

/** One beat for each stage. It is drawn as far as the job says it has got. */
function StageBeat({ row }: { row: StageRow }) {
  if (row.phase === "waiting") return <span />;
  const counted = row.phase === "current" && row.share > 0;
  return (
    <svg
      viewBox="0 0 100 120"
      preserveAspectRatio="none"
      className={`h-full w-full overflow-visible ${
        row.phase === "current" && !counted ? "animate-trace-loop" : ""
      }`}
      style={counted ? { clipPath: `inset(0 ${100 - row.share * 100}% 0 0)` } : undefined}
    >
      <path
        d={row.phase === "skipped" ? FLAT : BEAT}
        fill="none"
        strokeWidth="2.5"
        strokeLinejoin="round"
        vectorEffect="non-scaling-stroke"
        className={row.phase === "skipped" ? "stroke-muted" : "stroke-ink"}
      />
    </svg>
  );
}
