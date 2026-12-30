import type { Progress, Stage } from "./api";

const LABELS: Record<Stage, string> = {
  rendering: "Rendering the new cut",
  visuals: "Finding cuts and movement",
  audio: "Measuring loudness and beats",
  faces: "Looking for faces",
  text: "Reading on-screen text",
  speech: "Listening for speech",
  prediction: "Estimating the retention curve",
};
const ORDER: Stage[] = ["visuals", "audio", "faces", "text", "speech", "prediction"];
/** The new cut is made first, then measured like any upload. */
export const CUT_ORDER: Stage[] = ["rendering", ...ORDER.slice(0, -1)];
const NEEDS_AUDIO: Stage[] = ["audio", "speech"];

export type StageRow = {
  stage: Stage;
  label: string;
  phase: "done" | "current" | "waiting" | "skipped";
  state: string;
  share: number;
};

export function stageRows(progress: Progress, hasAudio: boolean, order = ORDER): StageRow[] {
  const current = progress.stage ? order.indexOf(progress.stage) : -1;
  return order.map((stage, index) => {
    const row = { stage, label: LABELS[stage] };
    if (!hasAudio && NEEDS_AUDIO.includes(stage)) {
      return { ...row, phase: "skipped", state: "No audio track", share: 0 };
    }
    if (index < current) return { ...row, phase: "done", state: "Done", share: 1 };
    if (index > current) return { ...row, phase: "waiting", state: "Waiting", share: 0 };
    const percent = Math.round(progress.progress * 100);
    return {
      ...row,
      phase: "current",
      state: percent > 0 ? `${percent}%` : "Running",
      share: progress.progress,
    };
  });
}
