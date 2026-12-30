"use client";

import { useEffect, useState } from "react";

import { type Beat, MONITOR_SLOTS, PulseMonitor } from "@/components/pulse-monitor";
import { fetchHealth, type ServiceRow, type Summary, summarise } from "@/lib/health";

const POLL_MS = 5_000;

const CHECKING: Summary = {
  headline: "Checking the lab",
  advice: "Asking each service if it is up.",
  rows: [],
};

export function SystemCheck() {
  const [summary, setSummary] = useState(CHECKING);
  const [beats, setBeats] = useState<Beat[]>([]);
  const [checkedAt, setCheckedAt] = useState<string>();

  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;

    async function check() {
      const result = await fetchHealth();
      if (stopped) return;
      setSummary(summarise(result));
      setBeats((previous) => [
        ...previous.slice(1 - MONITOR_SLOTS),
        { id: (previous.at(-1)?.id ?? -1) + 1, ok: result?.status === "ok" },
      ]);
      setCheckedAt(new Date().toLocaleTimeString("en-GB"));
      timer = setTimeout(check, POLL_MS);
    }

    void check();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, []);

  return (
    <>
      <div role="status" className="px-5 pt-10 pb-10 sm:px-10 sm:pt-20 sm:pb-14">
        <h1 className="font-display text-title font-extrabold text-balance">{summary.headline}</h1>
        <p className="mt-6 max-w-[60ch] text-lg text-balance text-muted">{summary.advice}</p>
        {summary.command && <code className="mt-2 block">{summary.command}</code>}
      </div>

      <PulseMonitor beats={beats} />

      <div className="grid gap-12 px-5 py-10 sm:px-10 lg:grid-cols-[2fr_1fr] lg:gap-20">
        <section aria-labelledby="services">
          <div className="flex items-baseline justify-between gap-4">
            <h2 id="services" className="text-lg font-semibold">
              Services
            </h2>
            {checkedAt && (
              <p className="text-sm text-muted">
                Checked at <time>{checkedAt}</time>
              </p>
            )}
          </div>
          <ul className="mt-4">
            {summary.rows.map((row) => (
              <Service key={row.label} {...row} />
            ))}
          </ul>
        </section>

        <section aria-labelledby="next">
          <h2 id="next" className="text-lg font-semibold">
            No predictions yet
          </h2>
          <p className="mt-4 max-w-[60ch] text-muted">
            This build only proves the parts are connected. Uploading a reel and seeing its
            retention curve comes in Phase 1.
          </p>
        </section>
      </div>
    </>
  );
}

function Service({ label, ok, detail }: ServiceRow) {
  return (
    <li className="grid grid-cols-[1fr_auto] items-center gap-x-6 border-t border-rule py-3 sm:grid-cols-[10rem_1fr_auto]">
      <span>{label}</span>
      <span className="col-start-1 text-sm text-muted sm:col-start-2 sm:text-base">{detail}</span>
      <span
        className={`col-start-2 row-span-2 row-start-1 flex items-center gap-2 sm:col-start-3 sm:row-span-1 ${
          ok ? "text-alive" : "text-dead"
        }`}
      >
        <svg aria-hidden viewBox="0 0 24 12" className="w-6">
          <path
            d={ok ? "M0 6h7l3-5 4 10 3-5h7" : "M0 6h24"}
            fill="none"
            stroke="currentColor"
            strokeWidth="1.5"
          />
        </svg>
        {ok ? "Up" : "Down"}
      </span>
    </li>
  );
}
