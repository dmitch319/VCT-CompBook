// Display helpers. Pure functions, so they are easy to test.
import type { Rate } from "./api";

const relative = new Intl.RelativeTimeFormat("en", { numeric: "auto" });

const UNITS: [Intl.RelativeTimeFormatUnit, number][] = [
  ["year", 365 * 24 * 3600],
  ["month", 30 * 24 * 3600],
  ["week", 7 * 24 * 3600],
  ["day", 24 * 3600],
  ["hour", 3600],
  ["minute", 60],
];

/** "3 hours ago", "yesterday", "just now". */
export function timeAgo(iso: string, now: Date = new Date()): string {
  const seconds = (new Date(iso).getTime() - now.getTime()) / 1000;
  for (const [unit, size] of UNITS) {
    if (Math.abs(seconds) >= size) return relative.format(Math.round(seconds / size), unit);
  }
  return "just now";
}

const dateFmt = new Intl.DateTimeFormat("en", {
  weekday: "short",
  month: "short",
  day: "numeric",
  year: "numeric",
});
const timeFmt = new Intl.DateTimeFormat("en", { hour: "numeric", minute: "2-digit" });

export function formatDate(iso: string | null): string {
  return iso ? dateFmt.format(new Date(iso)) : "Date unknown";
}

export function formatTime(iso: string | null): string {
  return iso ? timeFmt.format(new Date(iso)) : "";
}

export function formatDuration(seconds: number | null): string {
  if (seconds == null) return "";
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = seconds % 60;
  const mm = h ? String(m).padStart(2, "0") : String(m);
  return `${h ? `${h}:` : ""}${mm}:${String(s).padStart(2, "0")}`;
}

/** A stat cell: "-" when missing, fixed decimals, optional suffix. */
export function stat(value: number | null, decimals = 0, suffix = ""): string {
  return value == null ? "–" : `${value.toFixed(decimals)}${suffix}`;
}

/** A rate's 95% confidence interval: "39–86%". */
export function rangeText(r: Rate, decimals = 0): string {
  return `${stat(r.ci_low, decimals)}–${stat(r.ci_high, decimals, "%")}`;
}

/** "+3", "-2", "0"; "–" when either side is missing. */
export function diff(a: number | null, b: number | null): string {
  if (a == null || b == null) return "–";
  const d = a - b;
  return d > 0 ? `+${d}` : String(d);
}

/** Read a comma-separated list of positive integers, skipping anything invalid or repeated. */
export function positiveInts(value: string | null): number[] {
  const ints = (value ?? "").split(",").map(positiveInt);
  return [...new Set(ints.filter((n) => n != null))];
}

/** Read a positive integer from the query string, or null if absent or invalid. */
export function positiveInt(value: string | null): number | null {
  if (value == null || !/^\d+$/.test(value)) return null;
  const n = Number(value);
  return n >= 1 && Number.isSafeInteger(n) ? n : null;
}
