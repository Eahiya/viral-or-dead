"use client";

import { startTransition, useEffect, useState } from "react";

import { Autopsy } from "@/components/autopsy";
import { HomeLink, Message } from "@/components/message";
import { DeleteButton, RetryButton } from "@/components/report-actions";
import { Scan } from "@/components/scan";
import { fetchAnalysis, followProgress, type Loaded, OFFLINE } from "@/lib/api";
import { received } from "@/lib/handoff";

const RECONNECT_MS = 2_000;

export function Report({ id }: { id: string }) {
  const [loaded, setLoaded] = useState<Loaded | undefined>(() => {
    const analysis = received(id)?.analysis;
    return analysis && { kind: "analysis", analysis };
  });
  const [run, setRun] = useState(0);

  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    let stopFollowing = () => {};

    async function load() {
      const next = await fetchAnalysis(id);
      if (stopped) return;
      // A transition, so that the reel moves from the scan into the report.
      startTransition(() => setLoaded(next));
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

  if (!loaded) return <Message title="Opening the report" loading />;
  if (loaded.kind === "offline") {
    return <Message title="Can’t load the report" text={`${OFFLINE} Trying again.`} loading />;
  }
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
      <Message
        title="The analysis stopped"
        text={analysis.error ?? undefined}
      >
        <RetryButton id={id} onRestart={() => setRun((n) => n + 1)} />
        <HomeLink>Try another video</HomeLink>
        <DeleteButton id={id} />
      </Message>
    );
  }
  if (!analysis.prediction || !analysis.features) return <Scan analysis={analysis} />;
  return (
    <Autopsy
      analysis={analysis}
      prediction={analysis.prediction}
      features={analysis.features}
    />
  );
}
