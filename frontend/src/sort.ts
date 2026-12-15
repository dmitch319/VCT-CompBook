// Table sorting, kept in the URL as ?sort=win (lowest first) or ?sort=-win (highest first).

export interface Sort {
  key: string;
  desc: boolean;
}

export function parseSort(value: string | null, fallback: Sort, keys: string[]): Sort {
  if (!value) return fallback;
  const desc = value.startsWith("-");
  const key = desc ? value.slice(1) : value;
  return keys.includes(key) ? { key, desc } : fallback;
}

export function formatSort({ key, desc }: Sort): string {
  return `${desc ? "-" : ""}${key}`;
}

export type SortValue = string | number | null;

/** Sorted copy. Missing values go last both ways, and equal ones keep the bigger sample first. */
export function sortRows<T>(
  rows: T[],
  value: (row: T) => SortValue,
  desc: boolean,
  size: (row: T) => number,
): T[] {
  return [...rows].sort((a, b) => {
    const x = value(a);
    const y = value(b);
    if (x == null || y == null) {
      if (x != null) return -1;
      if (y != null) return 1;
      return size(b) - size(a);
    }
    const order = typeof x === "string" ? x.localeCompare(String(y)) : x - Number(y);
    return (desc ? -order : order) || size(b) - size(a);
  });
}
