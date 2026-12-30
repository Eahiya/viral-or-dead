import { afterEach, describe, expect, it, vi } from "vitest";

import { fetchHealth, type HealthReport, summarise } from "./health";

const report = (down: string[] = []): HealthReport => ({
  status: down.length ? "degraded" : "ok",
  checked_at: "2026-01-01T00:00:00Z",
  checks: (["database", "queue", "worker", "ffmpeg"] as const).map((name) => ({
    name,
    ok: !down.includes(name),
    detail: "",
    duration_ms: 1,
  })),
});

describe("summarise", () => {
  it("says the lab is running only when every check passed", () => {
    const summary = summarise(report());
    expect(summary.headline).toBe("The lab is running");
    expect(summary.rows).toHaveLength(5);
    expect(summary.rows.every((row) => row.ok)).toBe(true);
  });

  it("names a single failure and points at its container", () => {
    const summary = summarise(report(["database"]));
    expect(summary.headline).toBe("Database down");
    expect(summary.command).toBe("docker compose logs db");
  });

  it("counts several failures", () => {
    const summary = summarise(report(["queue", "worker"]));
    expect(summary.headline).toBe("2 services down");
    expect(summary.command).toBe("docker compose logs redis worker");
  });

  it("claims nothing about other services when the API is silent", () => {
    expect(summarise(null).rows).toEqual([{ label: "API", ok: false, detail: "No response" }]);
  });
});

describe("fetchHealth", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("reads the report from a 503", async () => {
    vi.stubGlobal("fetch", async () => Response.json(report(["worker"]), { status: 503 }));
    expect((await fetchHealth())?.status).toBe("degraded");
  });

  it("returns null for other errors and network failures", async () => {
    vi.stubGlobal("fetch", async () => new Response("", { status: 500 }));
    expect(await fetchHealth()).toBeNull();
    vi.stubGlobal("fetch", () => Promise.reject(new TypeError("offline")));
    expect(await fetchHealth()).toBeNull();
  });
});
