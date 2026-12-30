"use client";

import { motion, useMotionValueEvent, useReducedMotion } from "motion/react";
import { Tabs } from "radix-ui";
import { type RefObject, useEffect, useState, ViewTransition } from "react";

import { Challenge } from "@/components/challenge";
import { Fixes } from "@/components/fixes";
import { DRAW_SECONDS, Instrument, MARKER_STAGGER } from "@/components/instrument";
import { Measurements } from "@/components/measurements";
import { DeleteButton } from "@/components/report-actions";
import {
  type Analysis,
  type Content,
  type Drop,
  type Features,
  fetchContent,
  type Prediction,
  videoUrl,
} from "@/lib/api";
import { formatShare, formatTime } from "@/lib/chart";
import { textSpans } from "@/lib/content";
import { received } from "@/lib/handoff";
import { type Playback, usePlayback } from "@/lib/playback";

type Props = { analysis: Analysis; prediction: Prediction; features: Features };

export function Autopsy({ analysis, prediction, features }: Props) {
  const { drops, points } = prediction;
  const [video, playback] = usePlayback(points.at(-1)!.time);
  const [selected, setSelected] = useState(0);
  const content = useContent(analysis.id);

  function select(index: number) {
    setSelected(index);
    playback.seek(drops[index]!.second);
  }

  return (
    <div className="px-5 pt-2 pb-16 sm:px-10">
      <Verdict prediction={prediction} />
      <div className="mt-10 grid gap-x-8 gap-y-6 md:grid-cols-[minmax(0,14rem)_minmax(0,1fr)] xl:grid-cols-[minmax(0,19rem)_minmax(0,1fr)]">
        <Player analysis={analysis} video={video} playback={playback} />
        <section aria-labelledby="curve" className="min-w-0">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-x-6 gap-y-2">
            <h2 id="curve" className="text-lg font-semibold">
              Predicted viewers still watching
            </h2>
            <p className="border border-muted px-2 py-0.5 text-sm">{prediction.source}</p>
          </div>
          <Instrument
            points={points}
            drops={drops}
            selected={selected}
            onSelect={select}
            features={features}
            content={content}
            playback={playback}
          />
          <p className="mt-3 max-w-[75ch] text-sm text-muted">
            Beats shrink as viewers leave and stop at a predicted drop. The shaded band shows how far
            the curve moves if the rules are too harsh or too kind. It is not a statistical
            confidence interval.{" "}
            {prediction.calibration
              ? `The rules were adjusted to the real results of ${prediction.calibration.reels} reels.`
              : "The rules are hand-set and were not adjusted to real viewers."}
          </p>
          <WeakMoments drops={drops} selected={selected} onSelect={select} />
          {!analysis.video.has_audio && (
            <p className="mt-6 text-muted">
              This video has no audio track, so sound and speech were not judged.
            </p>
          )}
        </section>
      </div>
      <div className="mt-16 grid gap-14">
        <Fixes
          id={analysis.id}
          duration={analysis.video.duration}
          weakMoments={drops.length}
          onSeek={playback.seek}
        />
        <Challenge id={analysis.id} />
        <FoundContent content={content} features={features} duration={points.at(-1)!.time} />
        <Measurements prediction={prediction} features={features} />
        <div>
          <DeleteButton id={analysis.id} />
        </div>
      </div>
    </div>
  );
}

function useContent(id: string): Content | null | undefined {
  const [content, setContent] = useState<Content | null>();
  useEffect(() => {
    let stopped = false;
    void fetchContent(id).then((found) => {
      if (!stopped) setContent(found);
    });
    return () => {
      stopped = true;
    };
  }, [id]);
  return content;
}

// The word gets narrower the worse the news is, like the name in the header.
const VERDICTS = {
  viral: { word: "Viral", style: "text-alive [font-stretch:150%]" },
  survives: { word: "Survives", style: "text-ink [font-stretch:80%]" },
  dead: { word: "Dead", style: "text-dead tracking-normal [font-stretch:50%]" },
};

function Verdict({ prediction }: { prediction: Prediction }) {
  const { drops, score, average_watch, average_watch_low, average_watch_high } = prediction;
  const still = useReducedMotion();
  const { word, style } = VERDICTS[prediction.verdict];
  const [worst] = drops;
  return (
    <header className="flex flex-col gap-x-14 gap-y-5 lg:flex-row lg:items-center">
      <motion.p
        aria-hidden
        initial={still ? false : { opacity: 0, scale: 1.5 }}
        animate={{ opacity: 1, scale: 1 }}
        transition={{
          delay: DRAW_SECONDS + drops.length * MARKER_STAGGER,
          duration: 0.22,
          ease: [0.7, 0, 1, 0.6],
        }}
        className={`origin-left shrink-0 py-3 font-display text-verdict font-black uppercase ${style}`}
      >
        {word}
      </motion.p>
      <div>
        <h1 className="text-2xl font-semibold text-balance sm:text-3xl">
          {worst
            ? `Biggest drop predicted at ${formatTime(worst.second)}. ${worst.evidence[0]?.measured ?? ""}.`
            : "No weak moment stands out."}
        </h1>
        <p className="mt-3 max-w-[65ch] text-muted">
          An average viewer is predicted to watch{" "}
          <strong className="text-ink">{formatShare(score)}</strong> of this video:{" "}
          {average_watch.toFixed(1)} s, somewhere from {average_watch_low.toFixed(1)} to{" "}
          {average_watch_high.toFixed(1)} s. “{word}” is a playful label for that score. It does not
          predict views.
        </p>
      </div>
    </header>
  );
}

function Player({
  analysis,
  video,
  playback,
}: {
  analysis: Analysis;
  video: RefObject<HTMLVideoElement | null>;
  playback: Playback;
}) {
  const [muted, setMuted] = useState(false);
  const [unplayable, setUnplayable] = useState(false);
  const button = "cursor-pointer border border-rule px-3 py-2 hover:border-ink";
  return (
    <div className="grid grid-cols-[8.5rem_1fr] items-end gap-4 self-start md:sticky md:top-6 md:grid-cols-1">
      <ViewTransition name="reel" share="reel" default="none">
        <div className="relative aspect-9/16 overflow-hidden bg-panel">
          <video
            ref={video}
            src={videoUrl(analysis.id)}
            poster={received(analysis.id)?.poster}
            muted={muted}
            playsInline
            preload="auto"
            aria-label={`Your reel, ${analysis.filename}`}
            onClick={playback.toggle}
            onError={() => setUnplayable(true)}
            {...playback.events}
            className="size-full cursor-pointer object-contain"
          />
          {unplayable && (
            <p className="absolute inset-0 grid place-items-center bg-panel p-4 text-center text-sm text-muted">
              This browser can’t play the video. The report still works.
            </p>
          )}
        </div>
      </ViewTransition>
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-3">
          {!unplayable && (
            <button type="button" onClick={playback.toggle} className={`${button} min-w-18`}>
              {playback.playing ? "Pause" : "Play"}
            </button>
          )}
          {!unplayable && analysis.video.has_audio && (
            <button
              type="button"
              aria-pressed={muted}
              onClick={() => setMuted((m) => !m)}
              className={`${button} aria-pressed:border-ink aria-pressed:bg-ink aria-pressed:text-ground`}
            >
              Mute
            </button>
          )}
          <Clock playback={playback} duration={analysis.video.duration} />
        </div>
        <p className="mt-3 truncate text-sm text-muted">{analysis.filename}</p>
      </div>
    </div>
  );
}

export function Clock({ playback, duration }: { playback: Playback; duration: number }) {
  const [second, setSecond] = useState(0);
  useMotionValueEvent(playback.time, "change", (time) => setSecond(Math.floor(time)));
  return (
    <span className="font-mono text-sm tabular-nums">
      {formatTime(second)} / {formatTime(duration)}
    </span>
  );
}

export function WeakMoments({
  drops,
  selected,
  onSelect,
}: {
  drops: Drop[];
  selected: number;
  onSelect: (index: number) => void;
}) {
  if (drops.length === 0) {
    return (
      <p className="mt-8 text-lg">
        Everything measured stayed within the range the rules treat as normal.
      </p>
    );
  }
  return (
    <Tabs.Root
      value={String(selected)}
      onValueChange={(value) => onSelect(Number(value))}
      className="mt-10"
    >
      <h2 className="text-2xl font-semibold">Weak moments</h2>
      <Tabs.List aria-label="Weak moments, worst first" className="mt-4 flex border-b border-rule">
        {drops.map((drop, index) => (
          <Tabs.Trigger
            key={drop.second}
            value={String(index)}
            className="-mb-px flex cursor-pointer items-baseline gap-2 border-b-2 border-transparent px-4 py-3 text-muted transition-colors duration-(--duration-micro) hover:text-ink data-[state=active]:border-dead data-[state=active]:text-ink"
          >
            <span className="font-semibold">{index + 1}</span>
            <time>{formatTime(drop.second)}</time>
          </Tabs.Trigger>
        ))}
      </Tabs.List>
      {drops.map((drop, index) => (
        <Tabs.Content key={drop.second} value={String(index)} className="pt-5">
          <ul className="grid gap-2 text-lg">
            {drop.evidence.map((e) => (
              <li key={e.signal}>{e.measured}</li>
            ))}
          </ul>
          <p className="mt-4 max-w-[65ch] text-muted">
            Measured at <time>{formatTime(drop.second)}</time>. Together these are estimated to cost{" "}
            {(drop.lost * 100).toFixed(1)}% of all viewers, beyond the usual loss for that second.
          </p>
        </Tabs.Content>
      ))}
    </Tabs.Root>
  );
}

function FoundContent({
  content,
  features,
  duration,
}: {
  content: Content | null | undefined;
  features: Features;
  duration: number;
}) {
  if (content === undefined) return null;
  if (content === null) {
    return <p className="text-muted">The words and cuts in this video could not be loaded.</p>;
  }
  const words = content.speech?.words ?? [];
  const texts = textSpans(content.text?.samples ?? [], duration);
  return (
    <div className="grid max-w-4xl gap-10 sm:grid-cols-2">
      <section aria-labelledby="said">
        <h2 id="said" className="text-2xl font-semibold">
          What was said
        </h2>
        {features.first_word_at !== null && (
          <p className="mt-2 text-sm text-muted">
            First word at <time>{formatTime(features.first_word_at)}</time>
          </p>
        )}
        <p className="mt-3 max-h-80 overflow-y-auto break-words">
          {words.length > 0
            ? words.map((word) => word.text).join(" ")
            : content.speech
              ? "No speech was heard."
              : "There is no audio track."}
        </p>
      </section>
      <section aria-labelledby="written">
        <h2 id="written" className="text-2xl font-semibold">
          What was on screen
        </h2>
        {texts.length === 0 && <p className="mt-3">No text was found.</p>}
        <ol className="mt-3 max-h-80 overflow-y-auto">
          {texts.map((span) => (
            <li key={span.start} className="grid grid-cols-[3.5rem_1fr] py-1">
              <time className="text-muted">{formatTime(span.start)}</time>
              <span className="min-w-0 break-words">{span.text}</span>
            </li>
          ))}
        </ol>
        <p className="mt-3 text-sm text-muted">
          Reading and listening are automatic and can be wrong.
        </p>
      </section>
    </div>
  );
}
