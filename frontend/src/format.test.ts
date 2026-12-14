import { describe, expect, it } from "vitest";

import { diff, formatDuration, positiveInt, stat, timeAgo } from "./format";

describe("timeAgo", () => {
  const now = new Date("2026-12-14T12:00:00Z");

  it.each([
    ["2026-12-14T11:59:30Z", "just now"],
    ["2026-12-14T11:55:00Z", "5 minutes ago"],
    ["2026-12-14T09:00:00Z", "3 hours ago"],
    ["2026-12-13T12:00:00Z", "yesterday"],
    ["2026-12-01T12:00:00Z", "2 weeks ago"],
  ])("%s -> %s", (iso, expected) => {
    expect(timeAgo(iso, now)).toBe(expected);
  });
});

describe("formatting", () => {
  it("formats durations", () => {
    expect(formatDuration(41 * 60 + 7)).toBe("41:07");
    expect(formatDuration(3600 + 5 * 60 + 9)).toBe("1:05:09");
    expect(formatDuration(null)).toBe("");
  });

  it("formats stats and differences", () => {
    expect(stat(1.1, 2)).toBe("1.10");
    expect(stat(74, 0, "%")).toBe("74%");
    expect(stat(null)).toBe("–");
    expect(diff(18, 15)).toBe("+3");
    expect(diff(12, 14)).toBe("-2");
    expect(diff(5, 5)).toBe("0");
    expect(diff(null, 5)).toBe("–");
  });

  it("reads positive integers from the URL", () => {
    expect(positiveInt("2766")).toBe(2766);
    for (const bad of [null, "", "0", "-1", "1.5", "abc", "99999999999999999999"]) {
      expect(positiveInt(bad)).toBeNull();
    }
  });
});
