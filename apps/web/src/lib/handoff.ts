import type { Analysis } from "./api";

type Handoff = { analysis: Analysis; poster?: string };

/**
 * What the upload page already knows, kept so that the scan page can show the reel in its first
 * frame. That is what lets the thumbnail grow into place instead of blinking. It lives in memory
 * only and is empty after a reload.
 */
const handoffs = new Map<string, Handoff>();

export const handOver = (handoff: Handoff) => handoffs.set(handoff.analysis.id, handoff);
export const received = (id: string) => handoffs.get(id);

/** The frame a video is showing, as a small picture. */
export function capture(video: HTMLVideoElement | null): string | undefined {
  if (!video?.videoWidth) return undefined;
  const canvas = document.createElement("canvas");
  canvas.width = Math.min(480, video.videoWidth);
  canvas.height = (canvas.width / video.videoWidth) * video.videoHeight;
  canvas.getContext("2d")?.drawImage(video, 0, 0, canvas.width, canvas.height);
  return canvas.toDataURL("image/jpeg", 0.8);
}
