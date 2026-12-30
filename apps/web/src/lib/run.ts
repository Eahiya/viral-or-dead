import { useEffect, useState } from "react";

import { isActive, type Status } from "./api";

const RECONNECT_MS = 2_000;

/** undefined while loading, null when nobody has started one yet. */
export type RunState<Run> = Run | null | "offline" | undefined;

/**
 * Loads a run and follows it until it ends. Also returns a function that loads it again after a
 * restart. Pass functions defined outside the component.
 */
export function useRun<Run extends { status: Status }>(
  id: string,
  load: (id: string) => Promise<Run | null | "offline">,
  follow: (id: string, onState: (run: Run) => void, onEnd: () => void) => () => void,
): [RunState<Run>, () => void] {
  const [run, setRun] = useState<RunState<Run>>();
  const [round, setRound] = useState(0);

  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    let stopFollowing = () => {};

    async function update() {
      const next = await load(id);
      if (stopped) return;
      setRun(next);
      if (next === "offline") {
        timer = setTimeout(update, RECONNECT_MS);
      } else if (next && isActive(next)) {
        let finished = false;
        stopFollowing = follow(
          id,
          (state) => {
            finished = !isActive(state);
            setRun(state);
          },
          () => {
            if (!stopped && !finished) timer = setTimeout(update, RECONNECT_MS);
          },
        );
      }
    }

    void update();
    return () => {
      stopped = true;
      clearTimeout(timer);
      stopFollowing();
    };
  }, [id, round, load, follow]);

  return [run, () => setRound((n) => n + 1)];
}
