"use client";

import { motion, useMotionValueEvent, useTransform } from "motion/react";
import {
  type KeyboardEvent,
  type PointerEvent,
  type ReactNode,
  useEffect,
  useRef,
  useState,
} from "react";

import { formatShare, formatTime, type Scale, timeTicks } from "@/lib/chart";
import type { Playback } from "@/lib/playback";

export const HEIGHT = 300;
export const PAD = { top: 44, right: 20, bottom: 28, left: 62 };

type Props = {
  duration: number;
  playback: Playback;
  label: string;
  /** What a screen reader says about this second. */
  describe: (second: number) => string;
  children: (scale: Scale, width: number) => ReactNode;
};

/** A chart area with a time axis that moves the playhead by hovering, dragging or arrow keys. */
export function Scrubber({ duration, playback, label, describe, children }: Props) {
  const frame = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  const [second, setSecond] = useState(0);

  useEffect(() => {
    if (!frame.current) return;
    const observer = new ResizeObserver(([entry]) => setWidth(entry!.contentRect.width));
    observer.observe(frame.current);
    return () => observer.disconnect();
  }, []);
  useMotionValueEvent(playback.time, "change", (time) => setSecond(Math.floor(time)));

  const plotWidth = Math.max(1, width - PAD.left - PAD.right);
  const scale = {
    x: (time: number) => PAD.left + (time / duration) * plotWidth,
    y: (share: number) => PAD.top + (1 - share) * (HEIGHT - PAD.top - PAD.bottom),
  };
  const playheadX = useTransform(() => scale.x(playback.time.get()));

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

  return (
    <div
      ref={frame}
      role="slider"
      tabIndex={0}
      aria-label={`${label} Space plays and pauses.`}
      aria-valuemin={0}
      aria-valuemax={Math.floor(duration)}
      aria-valuenow={second}
      aria-valuetext={describe(second)}
      onPointerDown={press}
      onPointerMove={move}
      onPointerLeave={() => {
        if (!playback.playing) playback.unpeek();
      }}
      onKeyDown={pressKey}
      className="relative cursor-col-resize touch-pan-y bg-panel pb-3 select-none"
    >
      {width === 0 ? (
        <div style={{ height: HEIGHT }} />
      ) : (
        <>
          {children(scale, width)}
          <motion.div
            aria-hidden
            className="pointer-events-none absolute left-0 w-px bg-ink"
            style={{ x: playheadX, top: PAD.top, bottom: 12 }}
          />
        </>
      )}
    </div>
  );
}

/** The grid lines and the labels on both axes. */
export function Axes({
  duration,
  scale,
  width,
}: {
  duration: number;
  scale: Scale;
  width: number;
}) {
  return (
    <>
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
      {timeTicks(duration, width - PAD.left - PAD.right).map((time) => (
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
    </>
  );
}
