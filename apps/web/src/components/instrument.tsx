"use client";

import { motion, useMotionValueEvent, useReducedMotion, useTransform } from "motion/react";
import {
  type KeyboardEvent,
  type PointerEvent,
  type ReactNode,
  useEffect,
  useRef,
  useState,
} from "react";

import type { Content, CurvePoint, Drop, Features } from "@/lib/api";
import {
  bandPath,
  formatShare,
  formatTime,
  heartbeatPath,
  linePath,
  readAt,
  spreadMarkers,
  timeTicks,
} from "@/lib/chart";
import { phrases, type Span, textSpans } from "@/lib/content";
import type { Playback } from "@/lib/playback";

const HEIGHT = 300;
const PAD = { top: 44, right: 20, bottom: 28, left: 62 };
const BEAT_HEIGHT = 34;
const MARKER = { radius: 12, gap: 30, drop: 42 };
/** Seconds until the curve is drawn and the drop points start to appear. */
export const DRAW_SECONDS = 1.2;
export const MARKER_STAGGER = 0.18;

type Props = {
  points: CurvePoint[];
  drops: Drop[];
  selected: number;
  onSelect: (index: number) => void;
  features: Features;
  /** undefined while loading, null when it could not be loaded. */
  content: Content | null | undefined;
  playback: Playback;
};

/** The retention curve and the timeline under it. They share one time axis and one playhead. */
export function Instrument(props: Props) {
  const { points, drops, selected, onSelect, features, content, playback } = props;
  const frame = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  const [second, setSecond] = useState(0);
  const still = useReducedMotion();

  useEffect(() => {
    if (!frame.current) return;
    const observer = new ResizeObserver(([entry]) => setWidth(entry!.contentRect.width));
    observer.observe(frame.current);
    return () => observer.disconnect();
  }, []);
  useMotionValueEvent(playback.time, "change", (time) => setSecond(Math.floor(time)));

  const duration = points.at(-1)!.time;
  const plotWidth = Math.max(1, width - PAD.left - PAD.right);
  const scale = {
    x: (time: number) => PAD.left + (time / duration) * plotWidth,
    y: (share: number) => PAD.top + (1 - share) * (HEIGHT - PAD.top - PAD.bottom),
  };
  const playheadX = useTransform(() => scale.x(playback.time.get()));
  const dotY = useTransform(() => scale.y(readAt(points, playback.time.get()).retention));

  function timeAt(event: PointerEvent) {
    const { left } = event.currentTarget.getBoundingClientRect();
    return ((event.clientX - left - PAD.left) / plotWidth) * duration;
  }

  function press(event: PointerEvent) {
    if (event.button !== 0) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    playback.seek(timeAt(event));
  }

  function move(event: PointerEvent) {
    if (event.buttons === 1) playback.seek(timeAt(event));
    else if (event.pointerType === "mouse" && !playback.playing) playback.peek(timeAt(event));
  }

  function pressKey(event: KeyboardEvent) {
    const now = playback.time.get();
    const to = {
      ArrowRight: now + 1,
      ArrowUp: now + 1,
      ArrowLeft: now - 1,
      ArrowDown: now - 1,
      PageUp: now + 5,
      PageDown: now - 5,
      Home: 0,
      End: duration,
    }[event.key];
    if (to !== undefined) playback.seek(to);
    else if (event.key === " ") playback.toggle();
    else return;
    event.preventDefault();
  }

  const here = readAt(points, second);
  const markerXs = spreadMarkers(
    drops.map((d) => (scale.x(d.second) + scale.x(points[d.second + 1]!.time)) / 2),
    MARKER.gap,
    PAD.left + MARKER.radius,
    width - PAD.right - MARKER.radius,
  );

  return (
    <div
      ref={frame}
      role="slider"
      tabIndex={0}
      aria-label="Playhead on the predicted retention curve. Space plays and pauses."
      aria-valuemin={0}
      aria-valuemax={Math.floor(duration)}
      aria-valuenow={second}
      aria-valuetext={`${formatTime(second)}, ${formatShare(here.retention)} still watching, between ${formatShare(here.low)} and ${formatShare(here.high)}`}
      onPointerDown={press}
      onPointerMove={move}
      onPointerLeave={() => {
        if (!playback.playing) playback.unpeek();
      }}
      onKeyDown={pressKey}
      className="relative cursor-col-resize touch-pan-y bg-panel pb-3 select-none"
    >
      {width > 0 && (
        <>
          <Readout points={points} playback={playback} />
          <svg aria-hidden width={width} height={HEIGHT} className="block">
            {[0, 0.5, 1].map((share) => (
              <g key={share}>
                <line
                  x1={PAD.left}
                  x2={width - PAD.right}
                  y1={scale.y(share)}
                  y2={scale.y(share)}
                  className="stroke-rule"
                />
                <text
                  x={PAD.left - 8}
                  y={scale.y(share) + 4}
                  textAnchor="end"
                  className="fill-muted font-mono text-xs"
                >
                  {formatShare(share)}
                </text>
              </g>
            ))}
            {timeTicks(duration, plotWidth).map((time) => (
              <text
                key={time}
                x={scale.x(time)}
                y={HEIGHT - 8}
                textAnchor="middle"
                className="fill-muted font-mono text-xs"
              >
                {formatTime(time)}
              </text>
            ))}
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
          </svg>

          <Lanes features={features} content={content} duration={duration} />

          <motion.div
            aria-hidden
            className="pointer-events-none absolute left-0 w-px bg-ink"
            style={{ x: playheadX, top: PAD.top, bottom: 12 }}
          />
          <motion.div
            aria-hidden
            className="pointer-events-none absolute top-0 left-0 -mt-1.5 -ml-1.5 size-3 rounded-full border-2 border-panel bg-ink"
            style={{ x: playheadX, y: dotY }}
          />
        </>
      )}
      {width === 0 && <div style={{ height: HEIGHT }} />}
    </div>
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
  features: Features;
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
