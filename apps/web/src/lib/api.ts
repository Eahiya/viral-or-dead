export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
export const MAX_UPLOAD_BYTES = 200 * 1024 * 1024;

export type Stage = "visuals" | "audio" | "prediction";
export type CurvePoint = { time: number; retention: number; low: number; high: number };
export type Drop = {
  second: number;
  lost: number;
  evidence: { signal: string; measured: string }[];
};
export type SecondFeatures = {
  second: number;
  cuts: number;
  since_cut: number;
  motion: number;
  loudness_db: number | null;
};
export type Prediction = {
  source: string;
  config_version: string;
  points: CurvePoint[];
  average_watch: number;
  average_watch_low: number;
  average_watch_high: number;
  drops: Drop[];
};
export type Analysis = {
  id: string;
  filename: string;
  video: {
    duration: number;
    width: number;
    height: number;
    has_audio: boolean;
    is_vertical: boolean;
  };
  status: "queued" | "running" | "done" | "failed";
  stage: Stage | null;
  error: string | null;
  features: SecondFeatures[] | null;
  prediction: Prediction | null;
};

export const OFFLINE = "The API isn’t answering. Check that every service is running.";

export type Loaded =
  | { kind: "analysis"; analysis: Analysis }
  | { kind: "missing" }
  | { kind: "offline" };

export async function fetchAnalysis(id: string): Promise<Loaded> {
  try {
    const response = await fetch(`${API_URL}/analyses/${encodeURIComponent(id)}`, {
      cache: "no-store",
      signal: AbortSignal.timeout(10_000),
    });
    // 422 means the id in the address is not a valid id at all.
    if (response.status === 404 || response.status === 422) return { kind: "missing" };
    if (!response.ok) return { kind: "offline" };
    return { kind: "analysis", analysis: (await response.json()) as Analysis };
  } catch {
    return { kind: "offline" };
  }
}

export async function deleteAnalysis(id: string): Promise<boolean> {
  try {
    const response = await fetch(`${API_URL}/analyses/${id}`, { method: "DELETE" });
    return response.ok || response.status === 404;
  } catch {
    return false;
  }
}

export const videoUrl = (id: string) => `${API_URL}/analyses/${id}/video`;

/** Problems we can see without sending the file. The API checks the content itself. */
export function precheck(file: { size: number }): string | null {
  if (file.size === 0) return "This file is empty. Choose another video.";
  if (file.size > MAX_UPLOAD_BYTES) return "This file is larger than 200 MB. Export a smaller one.";
  return null;
}

/** Uses XMLHttpRequest because fetch cannot report upload progress. */
export function uploadVideo(file: File, onProgress: (share: number) => void): Promise<Analysis> {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.open("POST", `${API_URL}/analyses?filename=${encodeURIComponent(file.name)}`);
    request.setRequestHeader("Content-Type", "application/octet-stream");
    request.responseType = "json";
    request.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress(event.loaded / event.total);
    };
    request.onerror = () => reject(new Error(OFFLINE));
    request.onload = () => {
      if (request.status === 201) return resolve(request.response as Analysis);
      const detail: unknown = request.response?.detail;
      reject(
        new Error(typeof detail === "string" ? detail : "The upload failed. Try the video again."),
      );
    };
    request.send(file);
  });
}
