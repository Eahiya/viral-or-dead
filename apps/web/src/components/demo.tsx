"use client";

import { useMotionValueEvent } from "motion/react";
import { useEffect, useRef, useState } from "react";

import { Clock, WeakMoments } from "@/components/autopsy";
import { Instrument } from "@/components/instrument";
import type { Content } from "@/lib/api";
import demo from "@/lib/demo.json";
import { DEMO_HEIGHT, DEMO_WIDTH, drawDemo } from "@/lib/demo-reel";
import { type Playback, useDrawnPlayback } from "@/lib/playback";

const DURATION = demo.points.at(-1)!.time;
const CONTENT: Content = demo.content;
const FEATURES = {
  seconds: demo.loudness.map((loudness_db, second) => ({ second, loudness_db })),
};

/** A finished report on a made-up reel, with the same chart as a real report. */
export function Demo() {
  const playback = useDrawnPlayback(DURATION);
  const [selected, setSelected] = useState(0);
  function select(index: number) {
    setSelected(index);
    playback.seek(demo.drops[index]!.second);
  }
  const label = "border border-muted px-2 py-0.5 text-sm";
  return (
    <section aria-labelledby="curve">
      <div className="mb-5 flex flex-wrap items-center gap-x-4 gap-y-2">
        <h2 id="curve" className="mr-auto text-2xl font-semibold">
          Drag across this one
        </h2>
        <p className={label}>Demo reel, not a real video</p>
        <p className={label}>{demo.source}</p>
      </div>
      <div className="grid gap-x-8 gap-y-6 md:grid-cols-[minmax(0,14rem)_minmax(0,1fr)] xl:grid-cols-[minmax(0,19rem)_minmax(0,1fr)]">
        <div className="grid grid-cols-[8.5rem_1fr] items-end gap-4 self-start md:grid-cols-1">
          <Picture playback={playback} />
          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={playback.toggle}
              className="min-w-18 cursor-pointer border border-rule px-3 py-2 hover:border-ink"
            >
              {playback.playing ? "Pause" : "Play"}
            </button>
            <Clock playback={playback} duration={DURATION} />
          </div>
        </div>
        <div className="min-w-0">
          <Instrument
            points={demo.points}
            drops={demo.drops}
            selected={selected}
            onSelect={select}
            features={FEATURES}
            content={CONTENT}
            playback={playback}
          />
          <WeakMoments drops={demo.drops} selected={selected} onSelect={select} />
          <p className="mt-8 max-w-[65ch]">
            Two edits were tested on this reel: start at 0:03.7, and cut the gap from 0:11.9 to 0:17.1.
            The predicted share watched went from 42% to 72%. Of those 30 points, 4 come only from being
            shorter.
          </p>
        </div>
      </div>
    </section>
  );
}

function Picture({ playback }: { playback: Playback }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  function show() {
    const element = canvas.current;
    const pen = element?.getContext("2d");
    if (pen) drawDemo(pen, playback.time.get(), getComputedStyle(element!).fontFamily);
  }
  useMotionValueEvent(playback.time, "change", show);
  useEffect(show);
  return (
    <canvas
      ref={canvas}
      width={DEMO_WIDTH}
      height={DEMO_HEIGHT}
      role="img"
      aria-label="The demo reel: a drawn figure waits in the dark, then runs into a sunrise."
      onClick={playback.toggle}
      className="aspect-9/16 w-full cursor-pointer bg-panel"
    />
  );
}
