import { describe, expect, it } from "vitest";

import { safeNext } from "./session";

const next = (value: string | null) => safeNext(value, "https://lab.example");

describe("safeNext", () => {
  it("goes back to the page that asked for the login", () => {
    expect(next("/a/123/fix")).toBe("/a/123/fix");
    expect(next("/reels#123")).toBe("/reels#123");
  });

  it("never leaves this site", () => {
    for (const bad of [null, "", "https://evil.example", "//evil.example", "/\\evil.example", "javascript:alert(1)"]) {
      expect(next(bad)).toBe("/");
    }
  });
});
