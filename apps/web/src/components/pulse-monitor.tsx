export const MONITOR_SLOTS = 8;

export const BEAT = "M0 60 H34 L40 50 L46 60 H50 L56 10 L64 108 L70 60 H78 L85 46 L92 60 H100";
export const FLAT = "M0 60 H100";

export type Beat = { id: number; ok: boolean };

/**
 * Sweeps like a bedside monitor: each check is written into the next slot and
 * overwrites the oldest one. A failed check draws a flat line.
 */
export function PulseMonitor({ beats }: { beats: Beat[] }) {
  const latest = beats.at(-1);
  return (
    <div
      aria-hidden
      className="grid h-24 border-y border-rule bg-panel sm:h-52"
      style={{ gridTemplateColumns: `repeat(${MONITOR_SLOTS}, 1fr)` }}
    >
      {Array.from({ length: MONITOR_SLOTS }, (_, slot) => {
        const beat = beats.find((b) => b.id % MONITOR_SLOTS === slot);
        // The gap ahead of the pen shows where the newest reading is.
        const isGap =
          latest !== undefined &&
          beats.length === MONITOR_SLOTS &&
          (latest.id + 1) % MONITOR_SLOTS === slot;
        if (!beat || isGap) return <span key={slot} />;
        return (
          <svg
            key={beat.id}
            viewBox="0 0 100 120"
            preserveAspectRatio="none"
            className={`h-full w-full overflow-visible ${beat.ok ? "text-alive" : "text-dead"} ${
              beat === latest ? "animate-trace" : ""
            }`}
          >
            <path
              d={beat.ok ? BEAT : FLAT}
              fill="none"
              stroke="currentColor"
              strokeWidth="2.5"
              strokeLinejoin="round"
              vectorEffect="non-scaling-stroke"
            />
          </svg>
        );
      })}
    </div>
  );
}
