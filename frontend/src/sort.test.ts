import { describe, expect, it } from "vitest";

import { formatSort, parseSort, sortRows } from "./sort";

const rows = [
  { id: "small", win: 50, maps: 2 },
  { id: "none", win: null, maps: 9 },
  { id: "big", win: 50, maps: 20 },
  { id: "top", win: 80, maps: 5 },
];
const ids = (desc: boolean) =>
  sortRows(rows, (r) => r.win, desc, (r) => r.maps).map((r) => r.id);

describe("sortRows", () => {
  it("keeps missing values last and bigger samples first among equals, both ways", () => {
    expect(ids(true)).toEqual(["top", "big", "small", "none"]);
    expect(ids(false)).toEqual(["big", "small", "top", "none"]);
  });
});

describe("parseSort", () => {
  const fallback = { key: "win", desc: true };

  it("reads what formatSort writes", () => {
    for (const desc of [true, false]) {
      const sort = { key: "maps", desc };
      expect(parseSort(formatSort(sort), fallback, ["win", "maps"])).toEqual(sort);
    }
  });

  it("falls back when missing or not a column", () => {
    expect(parseSort(null, fallback, ["win"])).toBe(fallback);
    expect(parseSort("-nope", fallback, ["win"])).toBe(fallback);
  });
});
