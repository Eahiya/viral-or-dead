import type { Progress, Stage } from "./api";

const LABELS: Record<Stage, string> = {
  visuals: "Finding cuts and movement",
  audio: "Measuring loudness and beats",
  faces: "Looking for faces",
  text: "Reading on-screen text",
  speech: "Listening for speech",
  prediction: "Estimating the retention curve",
};
const ORDER: Stage[] = ["visuals", "audio", "faces", "text", "speech", "prediction"];
const NEEDS_AUDIO: Stage[] = ["audio", "speech"];

export type StageRow = { stage: Stage; label: string; state: string; share: number };

export function stageRows(progress: Progress, hasAudio: boolean): StageRow[] {
  const current = progress.stage ? ORDER.indexOf(progress.stage) : -1;
  return ORDER.map((stage, index) => {
    const row = { stage, label: LABELS[stage] };
    if (!hasAudio && NEEDS_AUDIO.includes(stage)) {
      return { ...row, state: "No audio track", share: 0 };
    }
    if (index < current) return { ...row, state: "Done", share: 1 };
    if (index > current) return { ...row, state: "Waiting", share: 0 };
    const percent = Math.round(progress.progress * 100);
    return { ...row, state: percent > 0 ? `${percent}%` : "Running", share: progress.progress };
  });
}
