export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
export const MAX_UPLOAD_BYTES = 200 * 1024 * 1024;

export type Stage = "rendering" | "visuals" | "audio" | "faces" | "text" | "speech" | "prediction";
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
  face_present: boolean;
  text_characters: number;
  words: number | null;
  loudness_db: number | null;
};
export type Features = {
  first_word_at: number | null;
  first_text_at: number | null;
  seconds: SecondFeatures[];
};
export type Prediction = {
  source: string;
  config_version: string;
  points: CurvePoint[];
  average_watch: number;
  average_watch_low: number;
  average_watch_high: number;
  score: number;
  verdict: "viral" | "survives" | "dead";
  drops: Drop[];
};
export type Status = "queued" | "running" | "done" | "failed";
export type Progress = {
  status: Status;
  stage: Stage | null;
  progress: number;
  error: string | null;
};
export type Step = {
  tool: string;
  action: string;
  time: number | null;
  /** Null while the step is still running. */
  finding: string | null;
  ok: boolean;
};
export type Simulation = { duration: number; score: number; from_length: number; gain: number };
export type Fix = {
  second: number;
  cause: string;
  change: string;
  operations: unknown[];
  evidence: { signal: string; measured: string }[];
  /** Null if the fix was not tested on its own. */
  gain: number | null;
};
export type FixReport = {
  source: string;
  note: string | null;
  fixes: Fix[];
  before: number;
  combined: Simulation | null;
  caveat: string;
};
export type FixRun = {
  status: Status;
  error: string | null;
  steps: Step[];
  report: FixReport | null;
};
export type CutRun = Progress & {
  prediction: Prediction | null;
  comparison: Simulation | null;
};
export type Word = { start: number; end: number; text: string };
export type TextSample = { time: number; lines: { text: string }[] };
export type Content = {
  cuts: number[];
  speech: { words: Word[] } | null;
  text: { samples: TextSample[] } | null;
};
export type Analysis = Progress & {
  id: string;
  filename: string;
  video: {
    duration: number;
    width: number;
    height: number;
    has_audio: boolean;
    is_vertical: boolean;
  };
  features: Features | null;
  prediction: Prediction | null;
};

export const isActive = ({ status }: { status: Status }) =>
  status === "queued" || status === "running";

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

export async function fetchContent(id: string): Promise<Content | null> {
  try {
    const response = await fetch(`${API_URL}/analyses/${id}/content`, { cache: "no-store" });
    return response.ok ? ((await response.json()) as Content) : null;
  } catch {
    return null;
  }
}

/** Null when nobody has started one yet. */
export const fetchFixes = (id: string) => fetchRun<FixRun>(`${API_URL}/analyses/${id}/fixes`);
export const fetchCut = (id: string) => fetchRun<CutRun>(`${API_URL}/analyses/${id}/cut`);

async function fetchRun<Run>(url: string): Promise<Run | null | "offline"> {
  try {
    const response = await fetch(url, {
      cache: "no-store",
      signal: AbortSignal.timeout(10_000),
    });
    return response.ok ? ((await response.json()) as Run | null) : "offline";
  } catch {
    return "offline";
  }
}

export const startFixes = (id: string) => start(`${API_URL}/analyses/${id}/fixes`, [409]);
export const makeCut = (id: string) => start(`${API_URL}/analyses/${id}/cut`);

async function start(url: string, alsoFine: number[] = []): Promise<boolean> {
  try {
    const response = await fetch(url, { method: "POST" });
    // 409 means that it is already running, for example in another tab.
    return response.ok || alsoFine.includes(response.status);
  } catch {
    return false;
  }
}

export async function retryAnalysis(id: string): Promise<boolean> {
  try {
    const response = await fetch(`${API_URL}/analyses/${id}/retry`, { method: "POST" });
    return response.ok;
  } catch {
    return false;
  }
}

/** Listens to real job events. Returns a function that stops listening. */
export const followProgress = (
  id: string,
  onProgress: (progress: Progress) => void,
  onEnd: () => void,
) => follow(`${API_URL}/analyses/${id}/events`, onProgress, onEnd);

export const followFixes = (id: string, onStep: (run: FixRun) => void, onEnd: () => void) =>
  follow(`${API_URL}/analyses/${id}/fixes/events`, onStep, onEnd);

export const followCut = (id: string, onState: (run: CutRun) => void, onEnd: () => void) =>
  follow(`${API_URL}/analyses/${id}/cut/events`, onState, onEnd);

function follow<State extends { status: Status }>(
  url: string,
  onState: (state: State) => void,
  onEnd: () => void,
): () => void {
  const source = new EventSource(url);
  source.onmessage = (event) => {
    const state = JSON.parse(event.data as string) as State;
    onState(state);
    if (!isActive(state)) {
      source.close();
      onEnd();
    }
  };
  source.onerror = () => {
    source.close();
    onEnd();
  };
  return () => source.close();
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
export const cutUrl = (id: string) => `${API_URL}/analyses/${id}/cut/video`;
/** Opens as a download with a readable name. */
export const cutDownloadUrl = (id: string) => `${cutUrl(id)}?save=true`;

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
