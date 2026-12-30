"use client";

import { useReducedMotion } from "motion/react";
import { useEffect, useState } from "react";

import {
  type Fix,
  type FixReport,
  type FixRun,
  fetchFixes,
  followFixes,
  isActive,
  startFixes,
  type Step,
} from "@/lib/api";
import { formatTime } from "@/lib/chart";
import { describeGain, summarise } from "@/lib/fixes";

const RECONNECT_MS = 2_000;
const REPLAY_MS = 1_400;

type Seek = (time: number) => void;

export function Fixes({
  id,
  duration,
  weakMoments,
  onSeek,
}: {
  id: string;
  duration: number;
  weakMoments: number;
  onSeek: Seek;
}) {
  const [run, restart] = useFixes(id);
  if (run === undefined) return null;
  const report = run !== "offline" && run?.status === "done" ? run.report : null;
  const steps = run === "offline" || run === null ? [] : run.steps;

  return (
    <section aria-labelledby="fixes">
      <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
        <h2 id="fixes" className="text-3xl font-semibold">
          Fixes
        </h2>
        {report && <p className="border border-muted px-2 py-0.5 text-sm">{report.source}</p>}
      </div>
      <div className="mt-6 grid gap-x-14 gap-y-12 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div>
          <div role="status">
            {report ? (
              <Outcome report={report} duration={duration} weakMoments={weakMoments} />
            ) : (
              <Waiting run={run} />
            )}
          </div>
          {report && report.fixes.length > 0 && <FixList fixes={report.fixes} onSeek={onSeek} />}
          {(run === null || (run !== "offline" && !isActive(run))) && (
            <StartButton id={id} label={run ? "Look again" : "Find fixes"} onStart={restart} />
          )}
        </div>
        {steps.length > 0 && (
          <Trace
            steps={steps}
            ended={run !== "offline" && run !== null && !isActive(run)}
            onSeek={onSeek}
          />
        )}
      </div>
    </section>
  );
}

function useFixes(id: string): [FixRun | null | "offline" | undefined, () => void] {
  const [run, setRun] = useState<FixRun | null | "offline">();
  const [round, setRound] = useState(0);

  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    let stopFollowing = () => {};

    async function load() {
      const next = await fetchFixes(id);
      if (stopped) return;
      setRun(next);
      if (next === "offline") {
        timer = setTimeout(load, RECONNECT_MS);
      } else if (next && isActive(next)) {
        let finished = false;
        stopFollowing = followFixes(
          id,
          (state) => {
            finished = !isActive(state);
            setRun(state);
          },
          () => {
            if (!stopped && !finished) timer = setTimeout(load, RECONNECT_MS);
          },
        );
      }
    }

    void load();
    return () => {
      stopped = true;
      clearTimeout(timer);
      stopFollowing();
    };
  }, [id, round]);

  return [run, () => setRound((n) => n + 1)];
}

function Waiting({ run }: { run: FixRun | null | "offline" }) {
  const [title, text] =
    run === "offline"
      ? ["The fixes can’t be loaded.", "The API isn’t answering. Trying again."]
      : run === null
        ? ["No one has looked for fixes yet.", "Edits are tested on a copy. Your video is not changed."]
        : run.status === "failed"
          ? ["The search for fixes stopped.", run.error]
          : ["Looking for fixes.", "Each edit is made on a copy, measured and predicted again."];
  return (
    <>
      <p className="text-xl font-semibold">{title}</p>
      <p className="mt-2 max-w-[65ch] text-muted">{text}</p>
    </>
  );
}

function Outcome({
  report,
  duration,
  weakMoments,
}: {
  report: FixReport;
  duration: number;
  weakMoments: number;
}) {
  const { title, detail } = summarise(report, duration, weakMoments);
  return (
    <>
      <p className="max-w-[45ch] text-xl font-semibold text-balance">{title}</p>
      <p className="mt-2 max-w-[65ch]">{detail}</p>
      {report.fixes.length > 0 && (
        <p className="mt-2 max-w-[65ch] text-muted">{report.caveat}</p>
      )}
      {report.note && <p className="mt-2 max-w-[65ch] text-muted">{report.note}</p>}
    </>
  );
}

function FixList({ fixes, onSeek }: { fixes: Fix[]; onSeek: Seek }) {
  return (
    <ol className="mt-8 border-b border-rule">
      {fixes.map((fix, index) => (
        <li
          key={index}
          className="grid grid-cols-[2rem_minmax(0,1fr)] border-t border-rule py-6"
        >
          <span className="text-xl font-semibold text-muted">{index + 1}</span>
          <div>
            <h3 className="text-xl font-semibold break-words text-balance">{fix.change}</h3>
            <p className="mt-1 max-w-[60ch] break-words">{fix.cause}</p>
            <dl className="mt-4 grid grid-cols-[5.5rem_minmax(0,1fr)] gap-y-2">
              <dt className="text-muted">Measured</dt>
              <dd className="flex gap-x-3">
                <TimeButton time={fix.second} onSeek={onSeek} />
                <span className="min-w-0">{fix.evidence.map((e) => `${e.measured}.`).join(" ")}</span>
              </dd>
              <dt className="text-muted">Predicted</dt>
              <dd className={fix.gain === null ? "text-muted" : undefined}>
                {describeGain(fix.gain, fix.operations.length)}
              </dd>
            </dl>
          </div>
        </li>
      ))}
    </ol>
  );
}

function TimeButton({ time, onSeek }: { time: number; onSeek: Seek }) {
  return (
    <button
      type="button"
      onClick={() => onSeek(time)}
      aria-label={`Show ${formatTime(time)} in the video`}
      className="cursor-pointer self-start justify-self-start underline decoration-muted underline-offset-4 hover:decoration-ink"
    >
      <time>{formatTime(time)}</time>
    </button>
  );
}

/** Every tool call and what it found. The replay shows them one by one and moves the video along. */
function Trace({
  steps,
  ended,
  onSeek,
}: {
  steps: Step[];
  ended: boolean;
  onSeek: Seek;
}) {
  const still = useReducedMotion();
  // The number of steps shown so far, or null when no replay is running.
  const [shown, setShown] = useState<number | null>(null);

  function show(count: number) {
    setShown(count);
    const time = steps[count - 1]?.time;
    if (time !== null && time !== undefined) onSeek(time);
  }

  useEffect(() => {
    if (shown === null) return;
    const timer = setTimeout(
      () => (shown < steps.length ? show(shown + 1) : setShown(null)),
      REPLAY_MS,
    );
    return () => clearTimeout(timer);
  });

  return (
    <section aria-labelledby="trace">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h3 id="trace" className="text-xl font-semibold">
          Step by step
        </h3>
        {ended && !still && (
          <button
            type="button"
            onClick={() => (shown === null ? show(1) : setShown(null))}
            className="cursor-pointer border border-rule px-3 py-2 hover:border-ink"
          >
            {shown === null ? "Replay" : "Show all"}
          </button>
        )}
      </div>
      <ol className="mt-4">
        {steps.map((step, index) => (
          <li
            key={index}
            className={`grid grid-cols-[3.5rem_minmax(0,1fr)] border-t border-rule py-3 transition-opacity duration-(--duration-micro) ${
              shown !== null && index >= shown ? "opacity-15" : ""
            }`}
          >
            {step.time === null ? <span /> : <TimeButton time={step.time} onSeek={onSeek} />}
            <div className="min-w-0 break-words">
              <p>{step.action}</p>
              <p className="mt-1 text-sm text-muted">
                {!step.ok && "Did not work. "}
                {step.finding ?? (ended ? "Stopped" : "Working on it")}
              </p>
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}

function StartButton({
  id,
  label,
  onStart,
}: {
  id: string;
  label: string;
  onStart: () => void;
}) {
  const [state, setState] = useState<"idle" | "starting" | "failed">("idle");

  async function start() {
    setState("starting");
    if (await startFixes(id)) {
      setState("idle");
      onStart();
    } else setState("failed");
  }

  return (
    <div className="mt-6">
      <button
        type="button"
        onClick={start}
        disabled={state === "starting"}
        className="cursor-pointer border border-rule px-5 py-3 hover:border-ink"
      >
        {state === "starting" ? "Starting" : label}
      </button>
      <p role="alert">
        {state === "failed" && "It could not be started. Check System status, then try again."}
      </p>
    </div>
  );
}
