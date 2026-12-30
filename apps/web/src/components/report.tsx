"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { RetentionChart } from "@/components/retention-chart";
import {
  type Analysis,
  type Content,
  deleteAnalysis,
  type Features,
  fetchAnalysis,
  fetchContent,
  followProgress,
  type Loaded,
  OFFLINE,
  type Prediction,
  retryAnalysis,
  videoUrl,
} from "@/lib/api";
import { formatShare, formatTime } from "@/lib/chart";
import { textMoments } from "@/lib/content";
import { stageRows } from "@/lib/stages";

const RECONNECT_MS = 2_000;

export function Report({ id }: { id: string }) {
  const [loaded, setLoaded] = useState<Loaded>();
  const [run, setRun] = useState(0);

  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    let stopFollowing = () => {};

    async function load() {
      const next = await fetchAnalysis(id);
      if (stopped) return;
      setLoaded(next);
      if (next.kind === "offline") {
        timer = setTimeout(load, RECONNECT_MS);
      } else if (next.kind === "analysis" && ["queued", "running"].includes(next.analysis.status)) {
        let finished = false;
        stopFollowing = followProgress(
          id,
          (progress) => {
            finished = progress.status === "done" || progress.status === "failed";
            // The finished report is loaded whole below, so do not show it half ready.
            if (!finished) {
              setLoaded({ kind: "analysis", analysis: { ...next.analysis, ...progress } });
            }
          },
          () => {
            if (!stopped) timer = setTimeout(load, finished ? 0 : RECONNECT_MS);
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
  }, [id, run]);

  if (!loaded) return <Message title="Opening the report" />;
  if (loaded.kind === "offline") return <Message title="Can’t load the report" text={OFFLINE} />;
  if (loaded.kind === "missing") {
    return (
      <Message
        title="No report here"
        text="It may have been deleted, or the address is wrong."
        action="Analyse a video"
      />
    );
  }

  const { analysis } = loaded;
  if (analysis.status === "failed") {
    return (
      <>
        <Message
          title="The analysis failed"
          text={analysis.error ?? undefined}
          action="Try another video"
        />
        <div className="px-5 sm:px-10">
          <RetryButton id={id} onRestart={() => setRun((n) => n + 1)} />
        </div>
        <div className="px-5 sm:px-10">
          <DeleteButton id={id} />
        </div>
      </>
    );
  }
  if (!analysis.prediction || !analysis.features) return <Scan analysis={analysis} />;
  return (
    <Finished
      analysis={analysis}
      prediction={analysis.prediction}
      features={analysis.features}
    />
  );
}

function Message({ title, text, action }: { title: string; text?: string; action?: string }) {
  return (
    <div role="status" className="px-5 pt-6 pb-10 sm:px-10 sm:pt-12">
      <h1 className="font-display text-title font-extrabold text-balance">{title}</h1>
      {text && <p className="mt-6 max-w-[60ch] text-lg text-muted">{text}</p>}
      {action && (
        <Link href="/" className="mt-8 inline-block border border-ink px-5 py-3 font-semibold">
          {action}
        </Link>
      )}
    </div>
  );
}

function Scan({ analysis }: { analysis: Analysis }) {
  return (
    <div className="px-5 pt-6 pb-10 sm:px-10 sm:pt-12">
      <h1 role="status" className="font-display text-title font-extrabold text-balance">
        {analysis.status === "queued" ? "Waiting for the worker" : "Analysing your reel"}
      </h1>
      <ol className="mt-10 max-w-2xl">
        {stageRows(analysis, analysis.video.has_audio).map((row) => (
          <li
            key={row.stage}
            className={`relative flex justify-between gap-6 border-t border-rule py-3 ${
              row.stage === analysis.stage || row.share === 1 ? "" : "text-muted"
            }`}
          >
            <span>{row.label}</span>
            <span className="shrink-0 tabular-nums">{row.state}</span>
            <span
              aria-hidden
              className="absolute inset-x-0 -top-px h-px origin-left bg-ink transition-transform duration-(--duration-micro)"
              style={{ transform: `scaleX(${row.share})` }}
            />
          </li>
        ))}
      </ol>
    </div>
  );
}

function Finished({
  analysis,
  prediction,
  features,
}: {
  analysis: Analysis;
  prediction: Prediction;
  features: Features;
}) {
  const { video } = analysis;
  const [worst] = prediction.drops;
  return (
    <div className="px-5 pt-4 pb-16 sm:px-10">
      <h1 className="max-w-[20ch] font-display text-4xl leading-none font-extrabold text-balance sm:text-6xl">
        {worst
          ? `Weakest moment predicted at ${formatTime(worst.second)}`
          : "No weak moment stands out"}
      </h1>
      <p className="mt-4 break-words text-muted">{analysis.filename}</p>
      {!video.is_vertical && (
        <p className="mt-4 max-w-[60ch] border-l-2 border-ink pl-4">
          This video is not vertical. Reels are shown upright, so it will appear small on a phone.
        </p>
      )}

      <div className="mt-10 grid gap-10 lg:grid-cols-[minmax(0,18rem)_minmax(0,1fr)] lg:gap-14">
        <video
          src={videoUrl(analysis.id)}
          controls
          playsInline
          preload="metadata"
          aria-label={`Your video, ${analysis.filename}`}
          className="max-h-[70vh] w-full bg-panel object-contain"
          style={{ aspectRatio: `${video.width} / ${video.height}` }}
        />

        <section aria-labelledby="curve" className="min-w-0">
          <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2">
            <h2 id="curve" className="text-lg font-semibold">
              Predicted viewers still watching
            </h2>
            <p className="border border-rule px-2 py-0.5 text-sm">{prediction.source}</p>
          </div>
          <RetentionChart points={prediction.points} drops={prediction.drops} />
          <p className="mt-4 max-w-[65ch] text-sm text-muted">
            The shaded band shows how far the curve moves if the rules are too harsh or too kind. It
            is not a statistical confidence interval. The rules are hand-set and untested against
            real viewers.
          </p>
          <p className="mt-6 text-lg">
            Average watch time:{" "}
            <span className="font-mono">{prediction.average_watch.toFixed(1)} s</span> of{" "}
            <span className="font-mono">{video.duration.toFixed(1)} s</span>
            <span className="text-muted">
              {" "}
              (between {prediction.average_watch_low.toFixed(1)} and{" "}
              {prediction.average_watch_high.toFixed(1)} s)
            </span>
          </p>
        </section>
      </div>

      <section aria-labelledby="moments" className="mt-14 max-w-4xl">
        <h2 id="moments" className="text-2xl font-semibold">
          Weak moments
        </h2>
        <p className="mt-2 max-w-[65ch] text-muted">
          {worst
            ? "Where the measured signals are estimated to cost the most viewers, beyond the usual loss for that second."
            : "Everything measured stayed within the range the rules treat as normal."}
        </p>
        <ol className="mt-6">
          {prediction.drops.map((drop, index) => (
            <li
              key={drop.second}
              className="grid grid-cols-[2rem_4rem_1fr] gap-x-3 gap-y-1 border-t border-rule py-4 sm:grid-cols-[2rem_5rem_1fr_auto]"
            >
              <span className="font-semibold text-dead">{index + 1}</span>
              <time className="font-semibold">{formatTime(drop.second)}</time>
              <ul>
                {drop.evidence.map((e) => (
                  <li key={e.signal}>{e.measured}</li>
                ))}
              </ul>
              <span className="col-start-3 text-muted sm:col-start-4">
                estimated loss {(drop.lost * 100).toFixed(1)}% of viewers
              </span>
            </li>
          ))}
        </ol>
        {!video.has_audio && (
          <p className="mt-4 text-muted">
            This video has no audio track, so sound and speech were not judged.
          </p>
        )}
      </section>

      <FoundContent id={analysis.id} features={features} />
      <Measurements prediction={prediction} features={features} />
      <DeleteButton id={analysis.id} />
    </div>
  );
}

function FoundContent({ id, features }: { id: string; features: Features }) {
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

  if (content === undefined) return null;
  if (content === null) {
    return <p className="mt-14 text-muted">The words in this video could not be loaded.</p>;
  }
  const words = content.speech?.words ?? [];
  const moments = textMoments(content.text?.samples ?? []);
  return (
    <div className="mt-14 grid max-w-4xl gap-10 sm:grid-cols-2">
      <section aria-labelledby="said">
        <h2 id="said" className="text-lg font-semibold">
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
        <h2 id="written" className="text-lg font-semibold">
          What was on screen
        </h2>
        {moments.length === 0 && <p className="mt-3">No text was found.</p>}
        <ol className="mt-3 max-h-80 overflow-y-auto">
          {moments.map((moment) => (
            <li key={moment.time} className="grid grid-cols-[3.5rem_1fr] py-1">
              <time className="text-muted">{formatTime(moment.time)}</time>
              <span className="min-w-0 break-words">{moment.text}</span>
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

const COLUMNS = [
  "Time",
  "Still watching",
  "Cuts",
  "Since last cut",
  "Motion",
  "Face",
  "Text characters",
  "Words said",
  "Loudness",
];

function Measurements({
  prediction,
  features,
}: {
  prediction: Prediction;
  features: Features;
}) {
  return (
    <details className="mt-14 max-w-4xl">
      <summary className="cursor-pointer text-lg font-semibold">
        Every second, as measured
      </summary>
      <div tabIndex={0} role="region" aria-label="Measurements" className="mt-4 overflow-x-auto">
        <table className="w-full min-w-4xl text-left text-sm">
          <thead className="text-muted">
            <tr>
              {COLUMNS.map(
                (heading) => (
                  <th key={heading} scope="col" className="py-2 pr-4 font-normal">
                    {heading}
                  </th>
                ),
              )}
            </tr>
          </thead>
          <tbody className="font-mono tabular-nums">
            {features.seconds.map((row, index) => (
              <tr key={row.second} className="border-t border-rule">
                <th scope="row" className="py-2 pr-4 font-normal">
                  {formatTime(row.second)}
                </th>
                <td>{formatShare(prediction.points[index + 1]?.retention ?? 0)}</td>
                <td>{row.cuts}</td>
                <td>{row.since_cut.toFixed(1)} s</td>
                <td>{(row.motion * 100).toFixed(1)}%</td>
                <td>{row.face_present ? "Yes" : "No"}</td>
                <td>{row.text_characters}</td>
                <td>{row.words ?? "No audio"}</td>
                <td>{row.loudness_db === null ? "No audio" : `${row.loudness_db.toFixed(0)} dB`}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-4 text-sm text-muted">Rules version: {prediction.config_version}</p>
    </details>
  );
}

function RetryButton({ id, onRestart }: { id: string; onRestart: () => void }) {
  const [state, setState] = useState<"idle" | "starting" | "failed">("idle");

  async function retry() {
    setState("starting");
    if (await retryAnalysis(id)) onRestart();
    else setState("failed");
  }

  return (
    <div>
      <button
        type="button"
        onClick={retry}
        disabled={state === "starting"}
        className="cursor-pointer bg-ink px-5 py-3 font-semibold text-ground"
      >
        {state === "starting" ? "Starting" : "Run the analysis again"}
      </button>
      <p role="alert" className="mt-2">
        {state === "failed" && "It could not be started. Check System status, then try again."}
      </p>
    </div>
  );
}

function DeleteButton({ id }: { id: string }) {
  const router = useRouter();
  const [state, setState] = useState<"idle" | "deleting" | "failed">("idle");

  async function remove() {
    if (!window.confirm("Delete this video and its report? This cannot be undone.")) return;
    setState("deleting");
    if (await deleteAnalysis(id)) router.push("/");
    else setState("failed");
  }

  return (
    <div className="mt-14">
      <button
        type="button"
        onClick={remove}
        disabled={state === "deleting"}
        className="cursor-pointer border border-rule px-4 py-2 hover:border-ink"
      >
        {state === "deleting" ? "Deleting" : "Delete video and report"}
      </button>
      <p role="alert" className="mt-2">
        {state === "failed" && "Nothing was deleted, because the API did not answer. Try again."}
      </p>
    </div>
  );
}
