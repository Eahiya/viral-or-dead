import { useEffect, useState } from "react";

const RETRY_MS = 2_000;

/**
 * Loads something when the page opens and keeps trying while the API is down. Also returns a
 * function that loads it again. Pass a function defined outside the component.
 */
export function useLoad<Data>(
  load: () => Promise<Data | "offline">,
): [Data | "offline" | undefined, () => void] {
  const [data, setData] = useState<Data | "offline">();
  const [round, setRound] = useState(0);

  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    async function update() {
      const next = await load();
      if (stopped) return;
      setData(next);
      if (next === "offline") timer = setTimeout(update, RETRY_MS);
    }
    void update();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [load, round]);

  return [data, () => setRound((n) => n + 1)];
}
