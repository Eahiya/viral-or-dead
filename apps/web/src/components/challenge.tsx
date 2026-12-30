"use client";

import Link from "next/link";
import { useCallback } from "react";

import { Confirm } from "@/components/report-actions";
import { fetchLock, lockPrediction } from "@/lib/api";
import { formatMoment } from "@/lib/dates";
import { useLoad } from "@/lib/load";

/** Lock the prediction before posting, then find out whether it was right. */
export function Challenge({ id }: { id: string }) {
  const [lock, reload] = useLoad(useCallback(() => fetchLock(id), [id]));
  if (lock === undefined || lock === "offline") return null;
  const results = (
    <Link href={`/reels#${id}`} className="underline underline-offset-4">
      {lock.has_results ? "See or correct them in My reels" : "Enter the real results in My reels"}
    </Link>
  );
  return (
    <section aria-labelledby="challenge" className="max-w-[65ch]">
      <h2 id="challenge" className="text-2xl font-semibold">
        Was it right?
      </h2>
      {lock.locked_at ? (
        <p className="mt-3">
          Locked on <time dateTime={lock.locked_at}>{formatMoment(lock.locked_at)}</time>. It is on the{" "}
          <Link href="/scoreboard" className="underline underline-offset-4">
            scoreboard
          </Link>{" "}
          and can no longer change. {!lock.has_results && "Post the reel, wait for its numbers, then:"}{" "}
          {results}.
        </p>
      ) : lock.has_results ? (
        <p className="mt-3">
          The real results are entered, so this prediction can no longer be locked. {results}.
        </p>
      ) : (
        <>
          <p className="mt-3 mb-5">
            Lock this prediction before you post. It goes on the scoreboard with the time, next to what
            really happens. Already posted? {results}.
          </p>
          <Confirm
            action="Lock in the prediction"
            busy="Locking"
            title="Lock in this prediction?"
            text="Nobody can change or remove it afterwards, not even by deleting the video. The scoreboard shows the file name to everyone who can open this site."
            cancel="Not yet"
            run={async () => {
              const [problem] = await lockPrediction(id);
              if (!problem) reload();
              return problem ?? null;
            }}
          />
        </>
      )}
    </section>
  );
}
