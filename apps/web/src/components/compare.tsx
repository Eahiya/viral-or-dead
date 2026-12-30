"use client";

import { useMotionValueEvent } from "motion/react";
import Link from "next/link";
import { type RefObject, useEffect, useState } from "react";

import { Clock } from "@/components/autopsy";
import { PlayheadDot } from "@/components/instrument";
import { Message } from "@/components/message";
import { MakeCutButton } from "@/components/report-actions";
import { StageList } from "@/components/scan";
import { Axes, HEIGHT, Scrubber } from "@/components/scrubber";
import {
  type Analysis,
  cutDownloadUrl,
  cutUrl,
  type CurvePoint,
  fetchAnalysis,
  fetchCut,
  fetchFixes,
  type FixReport,
  followCut,
  isActive,
  type Loaded,
  OFFLINE,
  type Prediction,
  type Simulation,
  videoUrl,
} from "@/lib/api";
import { bandPath, formatShare, formatTime, linePath, readAt } from "@/lib/chart";
import { explainGain } from "@/lib/fixes";
import { type Playback, useFollower, usePlayback } from "@/lib/playback";
import { useRun } from "@/lib/run";
import { CUT_ORDER, stageRows } from "@/lib/stages";

const RETRY_MS = 2_000;

export function Compare({ id }: { id: string }) {
  const [loaded, setLoaded] = useState<Loaded>();
  const [run, restart] = useRun(id, fetchCut, followCut);

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    let stopped = false;
    async function load() {
      const next = await fetchAnalysis(id);
      if (stopped) return;
      setLoaded(next);
      if (next.kind === "offline") timer = setTimeout(load, RETRY_MS);
    }
    void load();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [id]);

  if (loaded?.kind === "missing") {
    return (
      <Message
        title="No report here"
        text="It may have been deleted, or the address is wrong."
        action="Analyse a video"
      />
    );
  }
  if (loaded?.kind === "offline" || run === "offline") {
    return <Message title="Can’t load the new cut" text={`${OFFLINE} Trying again.`} loading />;
  }
  if (!loaded || run === undefined) return <Message title="Opening the new cut" loading />;

  const { analysis } = loaded;
  if (run === null || run.status === "failed") {
    return (
      <Message
        title={run ? "The new cut stopped" : "No new cut yet"}
        text={run?.error ?? "It is made from the edits that were tested in the report."}
      >
        <MakeCutButton id={id} onStart={restart} />
        <BackLink id={id} />
      </Message>
    );
  }
  if (isActive(run) || !run.prediction || !run.comparison || !analysis.prediction) {
    return (
      <div className="px-5 pt-2 pb-16 sm:px-10">
        <h1 role="status" className="font-display text-title font-extrabold text-balance">
          {run.status === "queued" ? "Waiting to start" : "Making the new cut"}
        </h1>
        <StageList rows={stageRows(run, analysis.video.has_audio, CUT_ORDER)} />
        <div className="mt-8">
          <BackLink id={id} />
        </div>
      </div>
    );
  }
  return (
    <Comparison
      analysis={analysis}
      before={analysis.prediction}
      after={run.prediction}
      comparison={run.comparison}
    />
  );
}

function BackLink({ id }: { id: string }) {
  return (
    <Link href={`/a/${id}`} className="inline-block border border-rule px-5 py-3 hover:border-ink">
      Back to the report
    </Link>
  );
}

type Sound = "original" | "new";

function Comparison({
  analysis,
  before,
  after,
  comparison,
}: {
  analysis: Analysis;
  before: Prediction;
  after: Prediction;
  comparison: Simulation;
}) {
  const { id } = analysis;
  const oldEnd = before.points.at(-1)!.time;
  const newEnd = after.points.at(-1)!.time;
  const [original, playback] = usePlayback(oldEnd);
  const [cut, follow] = useFollower(playback, newEnd);
  const [sound, setSound] = useState<Sound>("new");
  const better = after.score > before.score;

  return (
    <div className="px-5 pt-2 pb-16 sm:px-10">
      <h1 className="max-w-[24ch] text-3xl font-semibold text-balance sm:text-5xl">
        {better
          ? `Predicted share watched: ${formatShare(before.score)} before, ${formatShare(after.score)} after.`
          : "The new cut is not predicted to hold viewers better."}
      </h1>
      <p className="mt-4 max-w-[70ch] text-lg">
        An average viewer is predicted to watch {after.average_watch.toFixed(1)} s of the new{" "}
        {newEnd.toFixed(1)} s cut, and {before.average_watch.toFixed(1)} s of the original{" "}
        {oldEnd.toFixed(1)} s. {explainGain(comparison, oldEnd)}
      </p>

      <div className="mt-10 grid gap-x-10 gap-y-10 lg:grid-cols-[minmax(0,34rem)_minmax(0,1fr)]">
        <div>
          <div className="grid grid-cols-2 gap-3 sm:gap-5">
            <Reel
              title="Original"
              src={videoUrl(id)}
              video={original}
              muted={sound !== "original"}
              events={playback.events}
              onToggle={playback.toggle}
            />
            <Reel
              title="New cut"
              src={cutUrl(id)}
              video={cut}
              muted={sound !== "new"}
              events={{ onSeeked: follow, onLoadedData: follow }}
              onToggle={playback.toggle}
            />
          </div>
          <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-3">
            <button
              type="button"
              onClick={playback.toggle}
              className="min-w-18 cursor-pointer border border-ink px-4 py-2 font-semibold"
            >
              {playback.playing ? "Pause" : "Play both"}
            </button>
            <Clock playback={playback} duration={oldEnd} />
            {analysis.video.has_audio && <SoundChoice sound={sound} onChange={setSound} />}
          </div>
        </div>

        <section aria-labelledby="curves" className="min-w-0">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-x-6 gap-y-2">
            <h2 id="curves" className="text-lg font-semibold">
              Predicted viewers still watching
            </h2>
            <p className="border border-muted px-2 py-0.5 text-sm">{after.source}</p>
          </div>
          <Curves before={before.points} after={after.points} playback={playback} />
          <p className="mt-3 max-w-[75ch] text-sm text-muted">
            Both cuts start together, so one moment on the chart is the same waiting time for a viewer,
            not the same scene. The shaded bands show how far each curve moves if the rules are too
            harsh or too kind.
          </p>
          <div className="mt-8 flex flex-wrap gap-4">
            <a
              href={cutDownloadUrl(id)}
              className="border border-ink bg-ink px-5 py-3 font-semibold text-ground"
            >
              Download the new cut
            </a>
            <BackLink id={id} />
          </div>
          <Changes id={id} />
        </section>
      </div>
    </div>
  );
}

function Reel({
  title,
  src,
  video,
  muted,
  events,
  onToggle,
}: {
  title: string;
  src: string;
  video: RefObject<HTMLVideoElement | null>;
  muted: boolean;
  events: Partial<Playback["events"]> & { onLoadedData?: () => void };
  onToggle: () => void;
}) {
  const [unplayable, setUnplayable] = useState(false);
  return (
    <figure>
      <figcaption className="mb-2 font-semibold">{title}</figcaption>
      <div className="relative aspect-9/16 overflow-hidden bg-panel">
        <video
          ref={video}
          src={src}
          muted={muted}
          playsInline
          preload="auto"
          aria-label={title}
          onClick={onToggle}
          onError={() => setUnplayable(true)}
          {...events}
          className="size-full cursor-pointer object-contain"
        />
        {unplayable && (
          <p className="absolute inset-0 grid place-items-center bg-panel p-4 text-center text-sm text-muted">
            This browser can’t play this video.
          </p>
        )}
      </div>
    </figure>
  );
}

function SoundChoice({ sound, onChange }: { sound: Sound; onChange: (sound: Sound) => void }) {
  return (
    <fieldset className="flex flex-wrap items-center gap-x-4 gap-y-1">
      <legend className="sr-only">Sound from</legend>
      <span aria-hidden className="text-muted">
        Sound
      </span>
      {(["original", "new"] as const).map((choice) => (
        <label key={choice} className="flex cursor-pointer items-center gap-2 py-1">
          <input
            type="radio"
            name="sound"
            checked={sound === choice}
            onChange={() => onChange(choice)}
            className="accent-ink"
          />
          {choice === "new" ? "New cut" : "Original"}
        </label>
      ))}
    </fieldset>
  );
}

function Curves({
  before,
  after,
  playback,
}: {
  before: CurvePoint[];
  after: CurvePoint[];
  playback: Playback;
}) {
  const duration = Math.max(before.at(-1)!.time, after.at(-1)!.time);
  const say = (points: CurvePoint[], second: number) => {
    if (second > points.at(-1)!.time) return "ended";
    const { retention, low, high } = readAt(points, second);
    return `${formatShare(retention)}, between ${formatShare(low)} and ${formatShare(high)}`;
  };
  return (
    <Scrubber
      duration={duration}
      playback={playback}
      label="Playhead on both predicted retention curves."
      describe={(second) =>
        `${formatTime(second)}. Still watching: original ${say(before, second)}; new cut ${say(after, second)}`
      }
    >
      {(scale, width) => (
        <>
          <svg aria-hidden width={width} height={HEIGHT} className="block">
            <Axes duration={duration} scale={scale} width={width} />
            <path d={bandPath(before, scale)} className="fill-ink/8" />
            <path d={bandPath(after, scale)} className="fill-alive/12" />
            <path
              d={linePath(before, scale)}
              fill="none"
              strokeWidth="2"
              strokeDasharray="6 5"
              className="stroke-muted"
            />
            <path
              d={linePath(after, scale)}
              fill="none"
              strokeWidth="2.5"
              strokeLinejoin="round"
              className="stroke-alive"
            />
          </svg>
          <PlayheadDot points={before} playback={playback} scale={scale} />
          <PlayheadDot points={after} playback={playback} scale={scale} />
          <Legend before={before} after={after} playback={playback} />
        </>
      )}
    </Scrubber>
  );
}

/** Names the lines and gives their values under the playhead. */
function Legend({
  before,
  after,
  playback,
}: {
  before: CurvePoint[];
  after: CurvePoint[];
  playback: Playback;
}) {
  const [time, setTime] = useState(0);
  useMotionValueEvent(playback.time, "change", (t) => setTime(Math.round(t * 10) / 10));
  const value = (points: CurvePoint[]) =>
    time > points.at(-1)!.time ? "Ended" : formatShare(readAt(points, time).retention);
  return (
    <div aria-hidden className="absolute top-3 right-4 left-4 flex flex-wrap gap-x-6 text-sm">
      {[
        { name: "New cut", points: after, line: "stroke-alive", dash: undefined },
        { name: "Original", points: before, line: "stroke-muted", dash: "6 5" },
      ].map(({ name, points, line, dash }) => (
        <span key={name} className="flex items-center gap-2">
          <svg width="24" height="4">
            <path d="M0 2H24" strokeWidth="2.5" strokeDasharray={dash} className={line} />
          </svg>
          {name}
          <span className="font-mono font-bold tabular-nums">{value(points)}</span>
        </span>
      ))}
    </div>
  );
}

function Changes({ id }: { id: string }) {
  const [report, setReport] = useState<FixReport | null>(null);
  useEffect(() => {
    let stopped = false;
    void fetchFixes(id).then((run) => {
      if (!stopped && run && run !== "offline") setReport(run.report);
    });
    return () => {
      stopped = true;
    };
  }, [id]);
  if (!report) return null;
  return (
    <section aria-labelledby="changes" className="mt-12">
      <h2 id="changes" className="text-2xl font-semibold">
        What changed
      </h2>
      <ul className="mt-4 border-b border-rule">
        {report.fixes
          .filter((fix) => fix.operations.length > 0)
          .map((fix, index) => (
            <li key={index} className="border-t border-rule py-3">
              <p className="font-semibold break-words">{fix.change}</p>
              <p className="text-muted">
                Measured at <time>{formatTime(fix.second)}</time> in the original:{" "}
                {fix.evidence.map((e) => `${e.measured}.`).join(" ")}
              </p>
            </li>
          ))}
      </ul>
      <p className="mt-4 max-w-[65ch] text-muted">{report.caveat}</p>
    </section>
  );
}
