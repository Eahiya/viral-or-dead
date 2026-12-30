import { type MotionValue, useAnimationFrame, useMotionValue, useMotionValueEvent } from "motion/react";
import { type RefObject, useEffect, useRef, useState } from "react";

export type Playback = {
  time: MotionValue<number>;
  playing: boolean;
  /** Move the playhead and the video. */
  seek: (time: number) => void;
  /** Show another moment without moving the playhead for good, until `unpeek`. */
  peek: (time: number) => void;
  unpeek: () => void;
  toggle: () => void;
  /** Spread on the video element. */
  events: {
    onPlay: () => void;
    onPause: () => void;
    onSeeked: () => void;
  };
};

/** One clock for the video, the curve and the timeline. Give the ref to the video element. */
export function usePlayback(
  duration: number,
): [RefObject<HTMLVideoElement | null>, Playback] {
  const video = useRef<HTMLVideoElement>(null);
  const time = useMotionValue(0);
  const settled = useRef(0);
  const [playing, setPlaying] = useState(false);

  useAnimationFrame(() => {
    const element = video.current;
    if (!playing || !element || element.seeking) return;
    settled.current = Math.min(element.currentTime, duration);
    time.set(settled.current);
  });

  // Asking for a new frame while the last is still loading makes scrubbing stutter, so wait for it.
  // onSeeked calls this again to catch up.
  function show() {
    const element = video.current;
    if (!element || element.seeking) return;
    if (Math.abs(element.currentTime - time.get()) > 0.02) element.currentTime = time.get();
  }

  function peek(to: number) {
    time.set(Math.min(duration, Math.max(0, to)));
    show();
  }

  function seek(to: number) {
    peek(to);
    settled.current = time.get();
  }

  function toggle() {
    const element = video.current;
    if (!element) return;
    if (!element.paused) {
      element.pause();
      return;
    }
    if (time.get() >= duration - 0.1) seek(0);
    // Playing can be refused, for example for a file this browser cannot read.
    element.play().catch(() => setPlaying(false));
  }

  const playback = {
    time,
    playing,
    seek,
    peek,
    unpeek: () => peek(settled.current),
    toggle,
    events: {
      onPlay: () => setPlaying(true),
      onPause: () => setPlaying(false),
      onSeeked: () => {
        if (video.current?.paused) show();
      },
    },
  };
  return [video, playback];
}

/** The same clock for something that is drawn instead of played from a file. */
export function useDrawnPlayback(duration: number): Playback {
  const time = useMotionValue(0);
  const settled = useRef(0);
  const [playing, setPlaying] = useState(false);

  useAnimationFrame((_, delta) => {
    if (!playing) return;
    // A tab in the background gets no frames. Do not jump ahead when it comes back.
    const next = Math.min(duration, time.get() + Math.min(delta, 100) / 1000);
    settled.current = next;
    time.set(next);
    if (next === duration) setPlaying(false);
  });

  const peek = (to: number) => time.set(Math.min(duration, Math.max(0, to)));
  function seek(to: number) {
    peek(to);
    settled.current = time.get();
  }
  return {
    time,
    playing,
    seek,
    peek,
    unpeek: () => peek(settled.current),
    toggle: () => {
      if (!playing && time.get() >= duration) seek(0);
      setPlaying(!playing);
    },
    events: { onPlay: () => {}, onPause: () => {}, onSeeked: () => {} },
  };
}

// Correcting a smaller gap than this while playing would be more visible than the gap.
const DRIFT_SECONDS = 0.15;

/** Keeps a second video on the same clock. Shorter videos wait on their last frame. */
export function useFollower(
  leader: Playback,
  duration: number,
): [RefObject<HTMLVideoElement | null>, () => void] {
  const video = useRef<HTMLVideoElement>(null);

  function follow() {
    const element = video.current;
    if (!element || element.seeking) return;
    const to = Math.min(leader.time.get(), duration);
    const run = leader.playing && to < duration;
    if (run && element.paused) element.play().catch(() => {});
    if (!run && !element.paused) element.pause();
    const gap = Math.abs(element.currentTime - to);
    if (gap > (run ? DRIFT_SECONDS : 0.02)) element.currentTime = to;
  }

  useMotionValueEvent(leader.time, "change", follow);
  useEffect(follow);
  return [video, follow];
}
