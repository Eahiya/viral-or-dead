"use client";

import Link from "next/link";
import { type ReactNode, useState } from "react";

import { Message } from "@/components/message";
import {
  calibrate,
  type CalibrationRun,
  type Entry,
  fetchScoreboard,
  type MethodScore,
  OFFLINE,
  type Scoreboard as Board,
} from "@/lib/api";
import { bandPath, formatShare, linePath } from "@/lib/chart";
import { formatDay, formatMoment } from "@/lib/dates";
import { useLoad } from "@/lib/load";
import { useSession } from "@/lib/session";
import { judge, METHOD_NAMES, summariseEntries } from "@/lib/scoreboard";

export function Scoreboard() {
  const [board, reload] = useLoad(fetchScoreboard);
  const owner = useSession().who === "owner";
  if (board === "offline") {
    return <Message title="Can’t load the scoreboard" text={`${OFFLINE} Trying again.`} loading />;
  }
  if (!board) return <Message title="Opening the scoreboard" loading />;
  const { entries } = board;
  return (
    <div className="px-5 pt-6 pb-16 sm:px-10 sm:pt-12">
      <h1 className="font-display text-title font-extrabold text-balance">Predicted, then checked</h1>
      <p className="mt-6 max-w-[65ch] text-lg">
        Each prediction here was locked with the time before its real results were entered. All of them
        are listed, including the misses.
      </p>
      <section aria-labelledby="locked" className="mt-12">
        <h2 id="locked" className="text-2xl font-semibold">
          {entries.length > 0 ? summariseEntries(entries) : "No prediction is locked yet."}
        </h2>
        {entries.length > 0 ? (
          <>
            <Legend />
            <ol className="mt-5 border-b border-rule">
              {entries.map((entry) => (
                <Result key={entry.id} entry={entry} owner={owner} />
              ))}
            </ol>
          </>
        ) : (
          owner && (
          <p className="mt-3 max-w-[65ch] text-muted">
            Open the report of a reel you have not posted yet and lock in its prediction. You can find
            it under{" "}
            <Link href="/reels" className="text-ink underline underline-offset-4">
              My reels
            </Link>
            .
          </p>
          )
        )}
      </section>
      <Model board={board} owner={owner} onChange={reload} />
    </div>
  );
}

function Legend() {
  return (
    <p className="mt-4 flex flex-wrap gap-x-6 gap-y-1 text-sm">
      <span className="flex items-center gap-2">
        <svg aria-hidden width="24" height="12">
          <rect width="24" height="12" className="fill-ink/15" />
          <path d="M0 6H24" strokeWidth="2" strokeDasharray="6 5" className="stroke-muted" />
        </svg>
        Predicted, with its range
      </span>
      <span className="flex items-center gap-2">
        <svg aria-hidden width="24" height="12">
          <path d="M0 6H24" strokeWidth="2.5" className="stroke-ink" />
          <circle cx="12" cy="6" r="4" className="fill-ink" />
        </svg>
        Real
      </span>
    </p>
  );
}

function Result({ entry, owner }: { entry: Entry; owner: boolean }) {
  const { prediction, insights, outcome } = entry;
  const end = prediction.points.at(-1)!.time;
  const last = insights?.retention?.at(-1);
  const predictedLast = last && prediction.points.findLast((p) => p.time <= last.time);
  return (
    <li className="grid gap-x-10 gap-y-4 border-t border-rule py-6 md:grid-cols-[minmax(0,18rem)_minmax(0,1fr)_minmax(0,1.4fr)]">
      <Chart entry={entry} />
      <div className="min-w-0">
        <h3 className="text-lg font-semibold break-words">
          {entry.video_deleted || !owner ? (
            entry.title
          ) : (
            <Link href={`/a/${entry.id}`} className="underline-offset-4 hover:underline">
              {entry.title}
            </Link>
          )}
        </h3>
        <p className="mt-1 text-sm text-muted">
          Locked on <time dateTime={entry.locked_at}>{formatMoment(entry.locked_at)}</time>
          {entry.results_at && (
            <>
              . Results entered on{" "}
              <time dateTime={entry.results_at}>{formatMoment(entry.results_at)}</time>
            </>
          )}
          . {prediction.source}.
        </p>
        {entry.video_deleted && (
          <p className="mt-1 text-sm text-muted">
            The video was deleted{insights ? "" : " before any results were entered"}.
          </p>
        )}
      </div>
      <div>
        <p className="text-lg font-semibold">
          {outcome
            ? outcome.inside
              ? "Hit: inside the range"
              : "Miss: outside the range"
            : "Waiting for real results"}
        </p>
        {outcome && <p className="text-sm text-muted">Judged by the {outcome.judged_by}</p>}
        <table className="mt-3 w-full max-w-md text-left text-sm">
          <thead className="text-muted">
            <tr>
              <td />
              <th scope="col" className="py-1 pr-4 font-normal">
                Predicted
              </th>
              <th scope="col" className="py-1 font-normal">
                Real
              </th>
            </tr>
          </thead>
          <tbody>
            <Compared
              name="Watched on average"
              predicted={`${prediction.average_watch.toFixed(1)} s (${prediction.average_watch_low.toFixed(1)} to ${prediction.average_watch_high.toFixed(1)})`}
              real={insights?.average_watch != null && `${insights.average_watch.toFixed(1)} s`}
            />
            {insights?.skip_rate != null && outcome?.predicted_skip != null && (
              <Compared
                name={`Gone by ${insights.skip_second} s`}
                predicted={formatShare(outcome.predicted_skip)}
                real={formatShare(insights.skip_rate)}
              />
            )}
            {last && predictedLast && (
              <Compared
                name={`Still there at ${Math.min(last.time, end).toFixed(0)} s`}
                predicted={formatShare(predictedLast.retention)}
                real={formatShare(last.share)}
              />
            )}
          </tbody>
        </table>
      </div>
    </li>
  );
}

function Compared({
  name,
  predicted,
  real,
}: {
  name: string;
  predicted: string;
  real: string | false;
}) {
  return (
    <tr className="border-t border-rule align-top">
      <th scope="row" className="py-1.5 pr-4 font-normal text-muted">
        {name}
      </th>
      <td className="py-1.5 pr-4 font-mono tabular-nums">{predicted}</td>
      <td className="py-1.5 font-mono font-bold whitespace-nowrap tabular-nums">{real || "Unknown"}</td>
    </tr>
  );
}

const CHART = { width: 288, height: 120, pad: 6 };

/** The numbers beside it say the same, so screen readers skip it. */
function Chart({ entry }: { entry: Entry }) {
  const { points } = entry.prediction;
  const { retention, skip_rate, skip_second } = entry.insights ?? {};
  const end = Math.max(points.at(-1)!.time, retention?.at(-1)?.time ?? 0);
  const { width, height, pad } = CHART;
  const scale = {
    x: (time: number) => pad + (time / end) * (width - 2 * pad),
    y: (share: number) => pad + (1 - share) * (height - 2 * pad),
  };
  const real = retention?.map((p) => ({ time: p.time, retention: p.share, low: 0, high: 0 }));
  return (
    <svg aria-hidden viewBox={`0 0 ${width} ${height}`} className="w-full max-w-72 bg-panel">
      <path d={bandPath(points, scale)} className="fill-ink/15" />
      <path
        d={linePath(points, scale)}
        fill="none"
        strokeWidth="2"
        strokeDasharray="6 5"
        className="stroke-muted"
      />
      {real && (
        <path
          d={linePath(real, scale)}
          fill="none"
          strokeWidth="2.5"
          strokeLinejoin="round"
          className="stroke-ink"
        />
      )}
      {skip_rate != null && (
        <circle
          cx={scale.x(skip_second ?? 3)}
          cy={scale.y(1 - skip_rate)}
          r="4.5"
          strokeWidth="2"
          className="fill-ink stroke-panel"
        />
      )}
    </svg>
  );
}

function Model({
  board,
  owner,
  onChange,
}: {
  board: Board;
  owner: boolean;
  onChange: () => void;
}) {
  const { latest, reels_with_results: ready, min_reels: needed } = board;
  return (
    <section aria-labelledby="model" className="mt-20">
      <h2 id="model" className="text-2xl font-semibold">
        How good is the model?
      </h2>
      {latest ? (
        <Evaluation run={latest} />
      ) : (
        <p className="mt-3 max-w-[65ch] text-muted">
          Unknown. There are no accuracy figures yet, because they need real results for at least{" "}
          {needed} reels. There {ready === 1 ? "is 1" : `are ${ready}`} so far. About 20 make the
          figures more reliable.
        </p>
      )}
      {!owner ? null : ready >= needed ? (
        <CalibrateButton
          reels={ready}
          again={latest !== null}
          onDone={onChange}
        />
      ) : (
        <p className="mt-4">
          <Link href="/reels" className="underline underline-offset-4">
            Enter real results in My reels
          </Link>
        </p>
      )}
    </section>
  );
}

function CalibrateButton({
  reels,
  again,
  onDone,
}: {
  reels: number;
  again: boolean;
  onDone: () => void;
}) {
  const [running, setRunning] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  async function run() {
    setRunning(true);
    const [found] = await calibrate();
    setRunning(false);
    setProblem(found ?? null);
    if (!found) onDone();
  }

  return (
    <div className="mt-6">
      <button
        type="button"
        onClick={run}
        disabled={running}
        className="cursor-pointer border border-ink bg-ink px-5 py-3 font-semibold text-ground"
      >
        {running ? "Checking every reel" : `Adjust the rules to ${reels} reels${again ? " again" : ""}`}
      </button>
      <p className="mt-3 max-w-[65ch] text-sm text-muted">
        The result is used for new predictions only if it does better on reels it has not seen.
        Finished reports and locked predictions do not change.
      </p>
      <p role="alert">{problem}</p>
    </div>
  );
}

function Evaluation({ run }: { run: CalibrationRun }) {
  const { evaluation, calibration, in_use, created_at } = run;
  const { headline, detail } = judge(run);
  const used = in_use ? "calibrated" : "heuristic";
  const times = (factor: number) => `${factor.toFixed(2)} times`;
  const columns: { name: string; value: (s: MethodScore) => ReactNode }[] = [
    { name: "Typical gap", value: (s) => points(s.mismatch) },
    {
      name: `Curve error, ${count(evaluation.with_graph)}`,
      value: (s) => (s.retention_error === null ? "No graphs" : points(s.retention_error)),
    },
    {
      name: `Watch time error, ${count(evaluation.with_watch)}`,
      value: (s) => (s.watch_error === null ? "No data" : `${s.watch_error.toFixed(1)} s`),
    },
    {
      name: "Biggest drop found",
      value: (s) =>
        evaluation.with_drop ? `${s.drops_found} of ${evaluation.with_drop}` : "No data",
    },
  ];
  return (
    <>
      <p className="mt-3 text-xl font-semibold">{headline}</p>
      <p className="mt-2 max-w-[65ch]">{detail}</p>
      <div
        tabIndex={0}
        role="region"
        aria-label="Errors of each method"
        className="mt-6 max-w-5xl overflow-x-auto"
      >
        <table className="w-full min-w-3xl text-left">
          <thead className="align-bottom text-sm text-muted">
            <tr>
              <th scope="col" className="py-2 pr-6 font-normal">
                Method
              </th>
              {columns.map((c) => (
                <th key={c.name} scope="col" className="py-2 pr-6 font-normal">
                  {c.name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {evaluation.scores.map((score) => (
              <tr key={score.method} className="border-t border-rule">
                <th scope="row" className="py-3 pr-6 font-semibold">
                  {METHOD_NAMES[score.method]}
                  {score.method === used && (
                    <span className="ml-3 border border-muted px-2 py-0.5 text-sm font-normal">
                      In use
                    </span>
                  )}
                </th>
                {columns.map((c) => (
                  <td key={c.name} className="py-3 pr-6 font-mono whitespace-nowrap tabular-nums">
                    {c.value(score)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="mt-5 grid max-w-[75ch] gap-3 text-sm text-muted">
        <p>
          Measured on {formatDay(created_at)}. Each of the {evaluation.reels} reels was predicted by
          methods that had not seen its results. Lower is better, except for drops found. The typical
          gap covers everything you entered. With so few reels, small differences can be luck.
        </p>
        <p>
          The biggest drop is looked for after the first 3 seconds, because every video loses most
          viewers at the start. It needs a graph with a point for every second.
        </p>
        <p>
          The adjusted rules count the usual loss {times(calibration.base)}, the opening{" "}
          {times(calibration.opening)} and weak signals {times(calibration.signals)} as strongly as the
          rules as written.
        </p>
      </div>
    </>
  );
}

const count = (reels: number) => `${reels} ${reels === 1 ? "reel" : "reels"}`;
const points = (share: number) => `${(share * 100).toFixed(1)} points`;
