"use client";

import { type KeyboardEvent, type PointerEvent, useEffect, useRef, useState } from "react";

import type { CurvePoint, Drop } from "@/lib/api";
import { bandPath, formatShare, formatTime, linePath, timeTicks } from "@/lib/chart";

const HEIGHT = 320;
const PAD = { top: 20, right: 24, bottom: 30, left: 44 };

export function RetentionChart({ points, drops }: { points: CurvePoint[]; drops: Drop[] }) {
  const frame = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  const [reading, setReading] = useState<number | null>(null);

  useEffect(() => {
    if (!frame.current) return;
    const observer = new ResizeObserver(([entry]) => setWidth(entry!.contentRect.width));
    observer.observe(frame.current);
    return () => observer.disconnect();
  }, []);

  const duration = points.at(-1)!.time;
  const plotWidth = Math.max(0, width - PAD.left - PAD.right);
  const scale = {
    x: (time: number) => PAD.left + (time / duration) * plotWidth,
    y: (share: number) => PAD.top + (1 - share) * (HEIGHT - PAD.top - PAD.bottom),
  };
  const last = points.length - 1;
  const point = points[reading ?? 0]!;
  const describe = (p: CurvePoint) =>
    `${formatTime(p.time)}, ${formatShare(p.retention)} still watching, between ${formatShare(p.low)} and ${formatShare(p.high)}`;

  function follow(event: PointerEvent) {
    const left = event.currentTarget.getBoundingClientRect().left;
    const time = ((event.clientX - left - PAD.left) / plotWidth) * duration;
    setReading(Math.min(last, Math.max(0, Math.round(time))));
  }

  function step(event: KeyboardEvent) {
    const now = reading ?? 0;
    const next = { ArrowRight: now + 1, ArrowLeft: now - 1, Home: 0, End: last }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    setReading(Math.min(last, Math.max(0, next)));
  }

  return (
    <div
      ref={frame}
      role="slider"
      tabIndex={0}
      aria-label="Read the predicted retention curve second by second"
      aria-valuemin={0}
      aria-valuemax={last}
      aria-valuenow={reading ?? 0}
      aria-valuetext={describe(point)}
      onPointerMove={follow}
      onPointerDown={follow}
      onPointerLeave={() => setReading(null)}
      onKeyDown={step}
      onFocus={() => setReading((r) => r ?? 0)}
      onBlur={() => setReading(null)}
      className="relative mt-4 touch-pan-y bg-panel"
      style={{ height: HEIGHT }}
    >
      {width > 0 && (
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
              y={HEIGHT - 10}
              textAnchor="middle"
              className="fill-muted font-mono text-xs"
            >
              {formatTime(time)}
            </text>
          ))}

          <path d={bandPath(points, scale)} className="fill-ink/15" />
          <path
            d={linePath(points, scale)}
            fill="none"
            strokeWidth="2"
            strokeLinejoin="round"
            className="stroke-ink"
          />

          {drops.map((drop, index) => {
            const from = points[drop.second]!;
            const to = points[drop.second + 1]!;
            const x = scale.x((from.time + to.time) / 2);
            const y = scale.y((from.retention + to.retention) / 2);
            return (
              <g key={drop.second}>
                <path d={linePath([from, to], scale)} strokeWidth="4" className="stroke-dead" />
                <line x1={x} x2={x} y1={y + 4} y2={y + 26} className="stroke-dead" />
                <circle cx={x} cy={y + 36} r="11" className="fill-panel stroke-dead" />
                <text
                  x={x}
                  y={y + 40}
                  textAnchor="middle"
                  className="fill-ink text-xs font-semibold"
                >
                  {index + 1}
                </text>
              </g>
            );
          })}

          {reading !== null && (
            <g>
              <line
                x1={scale.x(point.time)}
                x2={scale.x(point.time)}
                y1={PAD.top}
                y2={HEIGHT - PAD.bottom}
                className="stroke-muted"
              />
              <circle
                cx={scale.x(point.time)}
                cy={scale.y(point.retention)}
                r="4"
                strokeWidth="2"
                className="fill-ink stroke-panel"
              />
            </g>
          )}
        </svg>
      )}
      {reading !== null && (
        <div
          aria-hidden
          className="pointer-events-none absolute top-2 border border-rule bg-ground px-3 py-2 text-sm whitespace-nowrap"
          style={
            scale.x(point.time) > width / 2
              ? { right: width - scale.x(point.time) + 10 }
              : { left: scale.x(point.time) + 10 }
          }
        >
          <p className="font-mono">
            {formatTime(point.time)} <span className="font-semibold">{formatShare(point.retention)}</span>
          </p>
          <p className="text-muted">
            {formatShare(point.low)} to {formatShare(point.high)}
          </p>
        </div>
      )}
    </div>
  );
}
