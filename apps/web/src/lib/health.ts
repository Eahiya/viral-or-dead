export type ServiceName = "database" | "queue" | "worker" | "ffmpeg";

export type HealthReport = {
  status: "ok" | "degraded";
  checked_at: string;
  checks: { name: ServiceName; ok: boolean; detail: string; duration_ms: number }[];
};

/** null means the API itself did not answer. */
export type HealthResult = HealthReport | null;

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export async function fetchHealth(): Promise<HealthResult> {
  try {
    const response = await fetch(`${API_URL}/health`, {
      cache: "no-store",
      signal: AbortSignal.timeout(10_000),
    });
    // 503 is a real answer: it carries the report that says what is down.
    if (!response.ok && response.status !== 503) return null;
    return (await response.json()) as HealthReport;
  } catch {
    return null;
  }
}

const SERVICES: Record<ServiceName, { label: string; container: string }> = {
  database: { label: "Database", container: "db" },
  queue: { label: "Job queue", container: "redis" },
  worker: { label: "Worker", container: "worker" },
  ffmpeg: { label: "Video tools", container: "api" },
};

export type ServiceRow = { label: string; ok: boolean; detail: string };
export type Summary = { headline: string; advice: string; command?: string; rows: ServiceRow[] };

export function summarise(result: HealthResult): Summary {
  if (result === null) {
    return {
      headline: "The API isn’t answering",
      advice: "Nothing else can be checked until it does. Look at its log:",
      command: "docker compose logs api",
      rows: [{ label: "API", ok: false, detail: "No response" }],
    };
  }

  const rows = [
    { label: "API", ok: true, detail: "Answered this page" },
    ...result.checks.map((c) => ({ label: SERVICES[c.name].label, ok: c.ok, detail: c.detail })),
  ];
  const down = result.checks.filter((c) => !c.ok);
  if (down.length === 0) {
    return {
      headline: "The lab is running",
      advice: "Every service answered. Each beat below is one real check, made every 5 seconds.",
      rows,
    };
  }
  return {
    headline:
      down.length === 1
        ? `${SERVICES[down[0]!.name].label} down`
        : `${down.length} services down`,
    advice: "The API is up but can’t do its job. Look at the log:",
    command: `docker compose logs ${[...new Set(down.map((c) => SERVICES[c.name].container))].join(" ")}`,
    rows,
  };
}
