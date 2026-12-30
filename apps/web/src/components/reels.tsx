"use client";

import Link from "next/link";
import { type FormEvent, useEffect, useRef, useState } from "react";

import { Message } from "@/components/message";
import {
  CSV_URL,
  fetchReels,
  importCsv,
  isActive,
  OFFLINE,
  type Reel,
  saveInsights,
} from "@/lib/api";
import { formatShare, formatTime } from "@/lib/chart";
import { formatDay } from "@/lib/dates";
import { describeInsights, type Draft, readDraft, toDraft } from "@/lib/insights";
import { useLoad } from "@/lib/load";

export function Reels() {
  const [reels, reload] = useLoad(fetchReels);
  if (reels === "offline") {
    return <Message title="Can’t load your reels" text={`${OFFLINE} Trying again.`} loading />;
  }
  if (!reels) return <Message title="Opening your reels" loading />;
  if (reels.length === 0) {
    return (
      <Message
        title="No reels yet"
        text="Every video you analyse is listed here, with a place for its real results."
        action="Analyse a video"
      />
    );
  }
  const known = reels.filter((r) => r.insights).length;
  return (
    <div className="px-5 pt-6 pb-16 sm:px-10 sm:pt-12">
      <h1 className="font-display text-title font-extrabold text-balance">My reels</h1>
      <p className="mt-6 max-w-[65ch] text-lg">
        After you post a reel, copy its numbers from Instagram. {known} of {reels.length} have real
        results. The rules can be adjusted to them on the{" "}
        <Link href="/scoreboard" className="underline underline-offset-4">
          scoreboard
        </Link>
        .
      </p>
      <ul className="mt-10 border-b border-rule">
        {reels.map((reel) => (
          <Row key={reel.id} reel={reel} onSaved={reload} />
        ))}
      </ul>
      <CsvImport onImported={reload} />
    </div>
  );
}

const VERDICTS = { viral: "Viral", survives: "Survives", dead: "Dead" };

function Row({ reel, onSaved }: { reel: Reel; onSaved: () => void }) {
  // Opened from a report, the address names the reel whose results are wanted.
  const [wanted] = useState(() => window.location.hash === `#${reel.id}`);
  const [open, setOpen] = useState(wanted);
  const row = useRef<HTMLLIElement>(null);
  useEffect(() => {
    // The browser looked for it before the list was loaded.
    if (wanted) row.current?.scrollIntoView();
  }, [wanted]);
  const analysed = reel.score !== null && reel.verdict !== null;
  return (
    <li ref={row} id={reel.id} className="border-t border-rule py-5">
      <div className="grid items-start gap-x-8 gap-y-3 md:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)_minmax(0,1.3fr)_11rem]">
        <div className="min-w-0">
          <Link
            href={`/a/${reel.id}`}
            className="font-semibold break-words underline-offset-4 hover:underline"
          >
            {reel.filename}
          </Link>
          <p className="text-sm text-muted">
            {formatDay(reel.created_at)}, <time>{formatTime(reel.duration)}</time> long
          </p>
        </div>
        <div>
          {analysed ? (
            <>
              <p>
                {formatShare(reel.score!)} predicted watched, “{VERDICTS[reel.verdict!]}”
              </p>
              <p className="text-sm text-muted">{reel.source}</p>
            </>
          ) : (
            <p>{isActive(reel) ? "Being analysed" : "The analysis failed"}</p>
          )}
        </div>
        <div>
          <p className={reel.insights ? "" : "text-muted"}>
            {reel.insights ? `Real: ${describeInsights(reel.insights)}` : "No real results yet"}
          </p>
          {reel.locked_at && (
            <p className="text-sm text-muted">Prediction locked on {formatDay(reel.locked_at)}</p>
          )}
        </div>
        {analysed && (
          <button
            type="button"
            aria-expanded={open}
            aria-label={`${reel.insights ? "Correct" : "Enter"} results for ${reel.filename}`}
            onClick={() => setOpen((o) => !o)}
            className="cursor-pointer justify-self-start border border-rule px-4 py-2 hover:border-ink md:justify-self-end"
          >
            {open ? "Close" : reel.insights ? "Correct results" : "Enter results"}
          </button>
        )}
      </div>
      {analysed && open && (
        <ResultsForm
          reel={reel}
          onSaved={() => {
            setOpen(false);
            onSaved();
          }}
        />
      )}
    </li>
  );
}

const FIELD =
  "mt-2 w-full border border-muted bg-panel px-3 py-2 font-mono tabular-nums placeholder:text-muted";

function ResultsForm({ reel, onSaved }: { reel: Reel; onSaved: () => void }) {
  const [draft, setDraft] = useState<Draft>(() => toDraft(reel.insights));
  const [saving, setSaving] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const change = (field: keyof Draft) => (event: { target: { value: string } }) => {
    setProblem(null);
    setDraft((d) => ({ ...d, [field]: event.target.value }));
  };

  async function save(event: FormEvent) {
    event.preventDefault();
    const read = readDraft(draft);
    if ("problem" in read) return setProblem(read.problem);
    setSaving(true);
    const [refused] = await saveInsights(reel.id, read.insights);
    setSaving(false);
    setProblem(refused ?? null);
    if (!refused) onSaved();
  }

  return (
    <form onSubmit={save} noValidate className="mt-6 max-w-3xl">
      <p className="max-w-[65ch] text-muted">
        Fill in what you have. One number is enough. Use the numbers of exactly this video, not of
        another cut.
      </p>
      <div className="mt-5 grid gap-6 sm:grid-cols-2">
        <div className="grid content-start gap-6">
          <label>
            Average watch time, in seconds
            <input
              inputMode="decimal"
              value={draft.watch}
              onChange={change("watch")}
              placeholder="8.5"
              className={FIELD}
            />
          </label>
          <div className="grid grid-cols-2 gap-4">
            <label>
              Skip rate, in %
              <input
                inputMode="decimal"
                value={draft.skip}
                onChange={change("skip")}
                placeholder="42"
                className={FIELD}
              />
            </label>
            <label>
              Skipped by second
              <input
                inputMode="decimal"
                value={draft.skipSecond}
                onChange={change("skipSecond")}
                className={FIELD}
              />
            </label>
          </div>
        </div>
        <label>
          Retention graph: a second and a percentage on each line
          <textarea
            rows={6}
            value={draft.graph}
            onChange={change("graph")}
            placeholder={"0 100\n3 62\n10 40"}
            className={FIELD}
          />
        </label>
      </div>
      <div className="mt-5 flex flex-wrap items-center gap-4">
        <button
          type="submit"
          disabled={saving}
          className="cursor-pointer border border-ink bg-ink px-5 py-3 font-semibold text-ground"
        >
          {saving ? "Saving" : "Save results"}
        </button>
        <p role="alert" className="min-w-0 flex-1">
          {problem}
        </p>
      </div>
      {!reel.locked_at && !reel.insights && (
        <p className="mt-3 max-w-[65ch] text-sm text-muted">
          Once results are saved, this prediction can no longer be locked for the scoreboard. They
          still help to adjust the rules.
        </p>
      )}
    </form>
  );
}

function CsvImport({ onImported }: { onImported: () => void }) {
  const [state, setState] = useState<"idle" | "sending" | "done">("idle");
  const [problems, setProblems] = useState<string[]>([]);

  async function send(file: File | undefined) {
    if (!file) return;
    setState("sending");
    const found = await importCsv(file);
    setProblems(found);
    setState(found.length > 0 ? "idle" : "done");
    if (found.length === 0) onImported();
  }

  return (
    <section aria-labelledby="csv" className="mt-14 max-w-[65ch]">
      <h2 id="csv" className="text-2xl font-semibold">
        Many reels at once
      </h2>
      <p className="mt-3 text-muted">
        Download the list, fill in the empty columns in a spreadsheet, then import it. Write a graph in
        one cell, as <code>0:100 3:62 10:40</code>.
      </p>
      <div className="mt-5 flex flex-wrap gap-4">
        <a href={CSV_URL} className="border border-rule px-5 py-3 hover:border-ink">
          Download the list
        </a>
        <label className="cursor-pointer border border-rule px-5 py-3 hover:border-ink has-focus-visible:outline-2 has-focus-visible:outline-offset-4 has-focus-visible:outline-ink">
          {state === "sending" ? "Importing" : "Import a CSV file"}
          <input
            type="file"
            accept=".csv,text/csv"
            disabled={state === "sending"}
            className="sr-only"
            onChange={(event) => {
              void send(event.target.files?.[0]);
              event.target.value = ""; // Choosing the corrected file again must work.
            }}
          />
        </label>
      </div>
      <div role="status" className="mt-4">
        {state === "done" && <p>The results are imported.</p>}
        {problems.length > 0 && (
          <>
            <p className="font-semibold">Nothing was imported. Correct this first:</p>
            <ul className="mt-2 grid gap-1">
              {problems.map((problem) => (
                <li key={problem} className="break-words">
                  {problem}
                </li>
              ))}
            </ul>
          </>
        )}
      </div>
    </section>
  );
}
