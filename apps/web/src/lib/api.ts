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
/** What three parts of the rules are multiplied by, learned from real reels. */
export type Calibration = {
  version: number;
  reels: number;
  base: number;
  opening: number;
  signals: number;
};
export type Prediction = {
  source: string;
  config_version: string;
  /** Null for the rules as they were written. */
  calibration: Calibration | null;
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

/** Shares run from 0 to 1. */
export type Insights = {
  average_watch?: number | null;
  skip_rate?: number | null;
  skip_second?: number;
  retention?: { time: number; share: number }[] | null;
};
export type Reel = {
  id: string;
  created_at: string;
  filename: string;
  duration: number;
  status: Status;
  source: string | null;
  score: number | null;
  verdict: Prediction["verdict"] | null;
  locked_at: string | null;
  insights: Insights | null;
};
export type Lock = { locked_at: string | null; has_results: boolean };
export type Entry = {
  id: string;
  title: string;
  locked_at: string;
  video_deleted: boolean;
  prediction: Prediction;
  insights: Insights | null;
  results_at: string | null;
  outcome: { predicted_skip: number | null; inside: boolean; judged_by: string } | null;
};
export type Method = "calibrated" | "heuristic" | "average_curve" | "duration_only";
export type MethodScore = {
  method: Method;
  mismatch: number;
  retention_error: number | null;
  watch_error: number | null;
  drops_found: number;
};
export type CalibrationRun = {
  created_at: string;
  calibration: Calibration;
  evaluation: {
    reels: number;
    with_graph: number;
    with_watch: number;
    with_drop: number;
    scores: MethodScore[];
  };
  in_use: boolean;
};
export type Scoreboard = {
  entries: Entry[];
  reels_with_results: number;
  min_reels: number;
  latest: CalibrationRun | null;
};

/** Whether this copy asks for a password, and whether this browser has given it. */
export type Session = { login: boolean; logged_in: boolean };

export const isActive = ({ status }: { status: Status }) =>
  status === "queued" || status === "running";

export const OFFLINE = "The API isn’t answering. Check that every service is running.";

/** Opens the login, which comes back to this page afterwards. */
function goToLogin(): Promise<never> {
  const here = window.location.pathname + window.location.hash;
  window.location.assign(`/login?next=${encodeURIComponent(here)}`);
  return new Promise(() => {}); // The page is on its way out, so nothing is shown in between.
}

/** Every request goes through here, so that an ended login never looks like a broken app. */
export async function request(url: string, options?: RequestInit): Promise<Response> {
  const response = await fetch(url, options);
  return response.status === 401 ? goToLogin() : response;
}

export type Loaded =
  | { kind: "analysis"; analysis: Analysis }
  | { kind: "missing" }
  | { kind: "offline" };

export async function fetchAnalysis(id: string): Promise<Loaded> {
  try {
    const response = await request(`${API_URL}/analyses/${encodeURIComponent(id)}`, {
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
    const response = await request(`${API_URL}/analyses/${id}/content`, { cache: "no-store" });
    return response.ok ? ((await response.json()) as Content) : null;
  } catch {
    return null;
  }
}

export const fetchReels = () => fetchRun<Reel[]>(`${API_URL}/reels`) as Promise<Reel[] | "offline">;
export const fetchScoreboard = () =>
  fetchRun<Scoreboard>(`${API_URL}/scoreboard`) as Promise<Scoreboard | "offline">;
export const fetchLock = (id: string) =>
  fetchRun<Lock>(`${API_URL}/analyses/${id}/lock`) as Promise<Lock | "offline">;

/** Sends something and returns what is wrong, one line for each problem. Empty when it worked. */
async function send(url: string, options: RequestInit): Promise<string[]> {
  try {
    const response = await request(url, options);
    if (response.ok) return [];
    const detail: unknown = ((await response.json()) as { detail?: unknown }).detail;
    if (typeof detail === "string") return [detail];
    if (Array.isArray(detail) && detail.every((d) => typeof d === "string")) return detail;
    return ["This was not accepted. Check what you entered."];
  } catch {
    return [OFFLINE];
  }
}

export const saveInsights = (id: string, insights: Insights) =>
  send(`${API_URL}/analyses/${id}/insights`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(insights),
  });
export const logIn = (password: string) =>
  send(`${API_URL}/session`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ password }),
  });
export const logOut = () => send(`${API_URL}/session`, { method: "DELETE" });
export const fetchSession = () =>
  fetchRun<Session>(`${API_URL}/session`) as Promise<Session | "offline">;
export const lockPrediction = (id: string) =>
  send(`${API_URL}/analyses/${id}/lock`, { method: "POST" });
export const calibrate = () => send(`${API_URL}/calibrations`, { method: "POST" });
export const importCsv = (file: File) =>
  send(`${API_URL}/reels/import`, {
    method: "POST",
    headers: { "Content-Type": "text/csv" },
    body: file,
  });
export const CSV_URL = `${API_URL}/reels.csv`;

/** Null when nobody has started one yet. */
export const fetchFixes = (id: string) => fetchRun<FixRun>(`${API_URL}/analyses/${id}/fixes`);
export const fetchCut = (id: string) => fetchRun<CutRun>(`${API_URL}/analyses/${id}/cut`);

async function fetchRun<Run>(url: string): Promise<Run | null | "offline"> {
  try {
    const response = await request(url, {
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
    const response = await request(url, { method: "POST" });
    // 409 means that it is already running, for example in another tab.
    return response.ok || alsoFine.includes(response.status);
  } catch {
    return false;
  }
}

export async function retryAnalysis(id: string): Promise<boolean> {
  try {
    const response = await request(`${API_URL}/analyses/${id}/retry`, { method: "POST" });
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
    const response = await request(`${API_URL}/analyses/${id}`, { method: "DELETE" });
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
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_URL}/analyses?filename=${encodeURIComponent(file.name)}`);
    xhr.setRequestHeader("Content-Type", "application/octet-stream");
    xhr.responseType = "json";
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress(event.loaded / event.total);
    };
    xhr.onerror = () => reject(new Error(OFFLINE));
    xhr.onload = () => {
      if (xhr.status === 401) return void goToLogin();
      if (xhr.status === 201) return resolve(xhr.response as Analysis);
      const detail: unknown = xhr.response?.detail;
      reject(
        new Error(typeof detail === "string" ? detail : "The upload failed. Try the video again."),
      );
    };
    xhr.send(file);
  });
}
