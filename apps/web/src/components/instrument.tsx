"use client";

import { motion, useMotionValueEvent, useReducedMotion, useTransform } from "motion/react";
import { type ReactNode, useState } from "react";

import { Axes, HEIGHT, PAD, Scrubber } from "@/components/scrubber";
import type { Content, CurvePoint, Drop, Features } from "@/lib/api";
import {
  bandPath,
  formatShare,
  formatTime,
  heartbeatPath,
  linePath,
  readAt,
  type Scale,
  spreadMarkers,
} from "@/lib/chart";
import { phrases, type Span, textSpans } from "@/lib/content";
import type { Playback } from "@/lib/playback";

const BEAT_HEIGHT = 34;
const MARKER = { radius: 12, gap: 30, drop: 42 };
/** Seconds until the curve is drawn and the drop points start to appear. */
export const DRAW_SECONDS = 1.2;
export const MARKER_STAGGER = 0.18;

type Loudness = { seconds: Pick<Features["seconds"][number], "second" | "loudness_db">[] };

type Props = {
  points: CurvePoint[];
  drops: Drop[];
  selected: number;
  onSelect: (index: number) => void;
  features: Loudness;
  /** undefined while loading, null when it could not be loaded. */
  content: Content | null | undefined;
  playback: Playback;
};

/** The retention curve and the timeline under it. They share one time axis and one playhead. */
export function Instrument(props: Props) {
  const { points, features, content, playback } = props;
  const duration = points.at(-1)!.time;
  return (
    <Scrubber
      duration={duration}
      playback={playback}
      label="Playhead on the predicted retention curve."
      describe={(second) => {
        const here = readAt(points, second);
        return `${formatTime(second)}, ${formatShare(here.retention)} still watching, between ${formatShare(here.low)} and ${formatShare(here.high)}`;
      }}
    >
      {(scale, width) => (
        <>
          <Readout points={points} playback={playback} />
          <svg aria-hidden width={width} height={HEIGHT} className="block">
            <Axes duration={duration} scale={scale} width={width} />
            <Curve {...props} scale={scale} width={width} />
          </svg>
          <Lanes features={features} content={content} duration={duration} />
          <PlayheadDot points={points} playback={playback} scale={scale} />
        </>
      )}
    </Scrubber>
  );
}

/** Rides on the curve, at the moment the video shows. */
export function PlayheadDot({
  points,
  playback,
  scale,
}: {
  points: CurvePoint[];
  playback: Playback;
  scale: Scale;
}) {
  const x = useTransform(() => scale.x(Math.min(playback.time.get(), points.at(-1)!.time)));
  const y = useTransform(() => scale.y(readAt(points, playback.time.get()).retention));
  return (
    <motion.div
      aria-hidden
      className="pointer-events-none absolute top-0 left-0 z-1 -mt-1.5 -ml-1.5 size-3 rounded-full border-2 border-panel bg-ink"
      style={{ x, y }}
    />
  );
}

function Curve({
  points,
  drops,
  selected,
  onSelect,
  scale,
  width,
}: Props & { scale: Scale; width: number }) {
  const still = useReducedMotion();
  const markerXs = spreadMarkers(
    drops.map((d) => (scale.x(d.second) + scale.x(points[d.second + 1]!.time)) / 2),
    MARKER.gap,
    PAD.left + MARKER.radius,
    width - PAD.right - MARKER.radius,
  );
  return (
    <>
        <motion.g
          initial={still ? false : { clipPath: "inset(0% 100% 0% 0%)" }}
          animate={{ clipPath: "inset(0% 0% 0% 0%)" }}
          transition={{ duration: DRAW_SECONDS, ease: "linear" }}
        >
          {/* Fills the plot so that the clip is measured against all of it. */}
          <rect width={width} height={HEIGHT} fill="none" />
          <path d={bandPath(points, scale)} className="fill-ink/12" />
          <path
            d={heartbeatPath(
              points,
              drops.map((d) => d.second),
              scale,
              BEAT_HEIGHT,
            )}
            fill="none"
            strokeWidth="2"
            strokeLinejoin="round"
            className="stroke-alive"
          />
          {drops.map((drop) => (
            <path
              key={drop.second}
              d={linePath([points[drop.second]!, points[drop.second + 1]!], scale)}
              strokeWidth="5"
              className="stroke-dead"
            />
          ))}
        </motion.g>
        {drops.map((drop, index) => {
          const middle = (drop.second + points[drop.second + 1]!.time) / 2;
          const y = scale.y(readAt(points, middle).retention);
          const x = markerXs[index]!;
          // Below the line, or above it when there is no room left underneath.
          const below = y + MARKER.drop + MARKER.radius < HEIGHT - PAD.bottom;
          const centre = below ? y + MARKER.drop : y - MARKER.drop;
          const active = index === selected;
          return (
            <motion.g
              key={drop.second}
              initial={still ? false : { opacity: 0 }}
              animate={{ opacity: 1 }}
              transition={{ delay: DRAW_SECONDS + index * MARKER_STAGGER, duration: 0.2 }}
              onPointerDown={(event) => {
                event.stopPropagation();
                onSelect(index);
              }}
              onPointerMove={(event) => event.stopPropagation()}
              className="cursor-pointer"
            >
              <line x1={scale.x(middle)} y1={y} x2={x} y2={centre} className="stroke-dead" />
              <circle
                cx={x}
                cy={centre}
                r={MARKER.radius}
                fill="none"
                className="animate-pulse-out stroke-dead"
              />
              <circle
                cx={x}
                cy={centre}
                r={MARKER.radius}
                className={active ? "fill-dead stroke-dead" : "fill-panel stroke-dead"}
              />
              <text
                x={x}
                y={centre + 4.5}
                textAnchor="middle"
                className={`text-[0.8125rem] font-bold ${active ? "fill-ground" : "fill-ink"}`}
              >
                {index + 1}
              </text>
              <circle cx={x} cy={centre} r="22" fill="transparent" />
            </motion.g>
          );
        })}
    </>
  );
}

/** The exact values under the playhead. It redraws on its own so that the chart does not have to. */
function Readout({ points, playback }: { points: CurvePoint[]; playback: Playback }) {
  const [time, setTime] = useState(0);
  useMotionValueEvent(playback.time, "change", (t) => setTime(Math.round(t * 10) / 10));
  const { retention, low, high } = readAt(points, time);
  return (
    <p
      aria-hidden
      className="absolute top-3 right-4 left-4 flex items-baseline gap-x-3 font-mono text-sm"
    >
      <span>
        {formatTime(time)}.{Math.floor((time * 10) % 10)}
      </span>
      <span className="text-base font-bold">{formatShare(retention)}</span>
      <span className="font-sans text-muted">
        watching
        {high > low && `, from ${formatShare(low)} to ${formatShare(high)}`}
      </span>
    </p>
  );
}

function Lane({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div
      className="grid h-9 items-center border-t border-rule"
      style={{ gridTemplateColumns: `${PAD.left}px 1fr`, paddingRight: PAD.right }}
    >
      <span className="pl-3 text-xs text-muted">{label}</span>
      <div className="relative h-full min-w-0">{children}</div>
    </div>
  );
}

const Note = ({ children }: { children: ReactNode }) => (
  <p className="flex h-full items-center pl-2 text-xs text-muted">{children}</p>
);

// The quietest level drawn in the sound lane. Anything below it looks silent.
const FLOOR_DB = -60;

/** A picture of the same facts the table and the transcript give in words. */
function Lanes({
  features,
  content,
  duration,
}: {
  features: Loudness;
  content: Props["content"];
  duration: number;
}) {
  const share = (time: number) => `${(time / duration) * 100}%`;
  const waiting = content === undefined ? "Loading" : content === null ? "Could not be loaded" : null;
  const blocks = (spans: Span[], empty: string) =>
    spans.length === 0 ? (
      <Note>{empty}</Note>
    ) : (
      spans.map((span) => (
        <span
          key={span.start}
          className="@container absolute inset-y-1.5 border-l border-ink bg-ink/15"
          style={{ left: share(span.start), width: share(span.end - span.start) }}
        >
          {/* A block too narrow for a word shows none, rather than a stray letter. */}
          <span className="hidden truncate px-1 text-xs leading-6 @min-[3rem]:block">
            {span.text}
          </span>
        </span>
      ))
    );
  return (
    <div aria-hidden>
      <Lane label="Cuts">
        {content?.cuts.map((cut) => (
          <span
            key={cut}
            className="absolute inset-y-1.5 w-0.5 bg-ink"
            style={{ left: share(cut) }}
          />
        ))}
        {content?.cuts.length === 0 && <Note>One shot, no cuts</Note>}
        {waiting && <Note>{waiting}</Note>}
      </Lane>
      <Lane label="Speech">
        {waiting ? (
          <Note>{waiting}</Note>
        ) : content!.speech ? (
          blocks(phrases(content!.speech.words), "No speech was heard")
        ) : (
          <Note>No audio track</Note>
        )}
      </Lane>
      <Lane label="Text">
        {waiting ? (
          <Note>{waiting}</Note>
        ) : (
          blocks(textSpans(content!.text?.samples ?? [], duration), "No text was found")
        )}
      </Lane>
      <Lane label="Sound">
        {features.seconds.map(({ second, loudness_db }) =>
          loudness_db === null ? null : (
            <span
              key={second}
              className="absolute bottom-1 bg-muted"
              style={{
                left: `calc(${share(second)} + 1px)`,
                width: `calc(${share(Math.min(1, duration - second))} - 1px)`,
                height: `max(1px, ${Math.max(0, 1 - loudness_db / FLOOR_DB) * 80}%)`,
              }}
            />
          ),
        )}
        {features.seconds[0]?.loudness_db === null && <Note>No audio track</Note>}
      </Lane>
    </div>
  );
}
