import { useSyncExternalStore } from "react";
import {
  CartesianGrid,
  ErrorBar,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { Rate } from "../api";
import { rangeText, stat } from "../format";

export interface ChartRow {
  key: string;
  name: string;
  /** For narrow screens, where the full name wouldn't fit */
  shortName?: string;
  /** Goes before the rate and sample on the second line, e.g. the map */
  context?: string;
  rate: Rate;
  /** The rate before an adjustment, drawn as a ring. `rate.pct` is then the adjusted one. */
  raw?: number | null;
}

const ROW_HEIGHT = 36;
const AXIS_HEIGHT = 30;

const narrowQuery = () => window.matchMedia?.("(max-width: 700px)");

function useNarrow(): boolean {
  return useSyncExternalStore(
    (onChange) => {
      const query = narrowQuery();
      query?.addEventListener("change", onChange);
      return () => query?.removeEventListener("change", onChange);
    },
    () => narrowQuery()?.matches ?? false,
  );
}

/** 0-100%, or with `zoom` just wide enough for every range, with 50% in the middle. */
function axis(rows: ChartRow[], zoom: boolean): { domain: [number, number]; ticks: number[] } {
  let reach = 50;
  if (zoom) {
    const furthest = Math.max(
      ...rows.flatMap((r) => [
        50 - (r.rate.ci_low ?? 50),
        (r.rate.ci_high ?? 50) - 50,
        Math.abs((r.raw ?? 50) - 50),
      ]),
    );
    reach = Math.min(50, Math.max(10, Math.ceil(furthest / 5) * 5));
  }
  const half = reach / 2;
  return {
    domain: [50 - reach, 50 + reach],
    ticks: [50 - reach, 50 - half, 50, 50 + half, 50 + reach],
  };
}

/** Each row's rate as a dot, with its 95% Wilson interval as error bars and its sample beside it. */
export function RateChart({
  rows,
  label,
  unit,
  zoom = false,
}: {
  rows: ChartRow[];
  label: string;
  /** What the sample counts, e.g. "maps" */
  unit: string;
  zoom?: boolean;
}) {
  const narrow = useNarrow();
  const data = rows.flatMap((r) => {
    const { pct, ci_low: low, ci_high: high } = r.rate;
    if (pct == null || low == null || high == null) return [];
    return [{ ...r, pct, range: [pct - low, high - pct] as [number, number] }];
  });
  if (data.length === 0) return null;
  const byKey = new Map(data.map((r) => [r.key, r]));
  const { domain, ticks } = axis(data, zoom);
  const raw = data.flatMap((r) => (r.raw == null ? [] : [{ ...r, pct: r.raw }]));

  return (
    <figure className="rate-chart" aria-label={label}>
      <ResponsiveContainer width="100%" height={data.length * ROW_HEIGHT + AXIS_HEIGHT}>
        <ScatterChart margin={{ top: 0, right: 20, bottom: 0, left: 0 }}>
          <CartesianGrid horizontal={false} stroke="var(--border)" />
          <XAxis
            type="number"
            dataKey="pct"
            domain={domain}
            ticks={ticks}
            height={AXIS_HEIGHT}
            tickFormatter={(v: number) => `${v}%`}
            tick={{ fill: "var(--muted)", fontSize: 12 }}
            stroke="var(--border)"
          />
          <YAxis
            type="category"
            dataKey="key"
            allowDuplicatedCategory={false} // a row's ring and dot share its line
            reversed
            interval={0}
            width={narrow ? 165 : 290}
            axisLine={false}
            tickLine={false}
            tick={({ x, y, payload }) => {
              const row = byKey.get(String(payload.value));
              if (!row) return <g />;
              const pct = stat(row.pct, 1, "%");
              let sample = `${pct} of ${row.rate.total} ${unit}`;
              if (row.raw != null) {
                sample = `${pct} vs ${stat(row.raw, 1, "%")} raw`;
                if (!narrow) sample += `, ${row.rate.total} ${unit}`;
              }
              return (
                <text x={x} y={y} textAnchor="end" fontSize={narrow ? 11 : 12}>
                  <tspan x={x} dy="-0.2em" fill="var(--text)">
                    {narrow ? (row.shortName ?? row.name) : row.name}
                  </tspan>
                  <tspan x={x} dy="1.25em" fill="var(--muted)">
                    {row.context ? `${row.context} · ${sample}` : sample}
                  </tspan>
                </text>
              );
            }}
          />
          <ReferenceLine x={50} stroke="var(--muted)" strokeDasharray="6 4" />
          <Tooltip
            cursor={false}
            isAnimationActive={false}
            content={({ active, payload }) => {
              const row = active ? (payload?.[0]?.payload as ChartRow | undefined) : undefined;
              if (!row) return null;
              return (
                <div className="panel chart-tip">
                  <b>{stat(row.rate.pct, 1, "%")}</b> ({rangeText(row.rate)})
                  <div className="muted">
                    {row.rate.wins} of {row.rate.total} {unit} won
                    {row.raw != null && ` (${stat(row.raw, 1, "%")} raw)`}
                  </div>
                  <div className="muted">
                    {row.name}
                    {row.context && `, ${row.context}`}
                  </div>
                </div>
              );
            }}
          />
          {raw.length > 0 && (
            <Scatter
              data={raw}
              isAnimationActive={false}
              shape={({ cx, cy }: { cx?: number; cy?: number }) => (
                <g className="raw-mark">
                  <circle cx={cx} cy={cy} r={14} fill="transparent" />
                  <circle cx={cx} cy={cy} r={4.5} fill="none" stroke="var(--muted)" strokeWidth={2} />
                </g>
              )}
            />
          )}
          <Scatter
            data={data}
            isAnimationActive={false}
            fill="var(--mark)"
            shape={({ cx, cy }: { cx?: number; cy?: number }) => (
              <g>
                {/* Easier to hover than the dot alone */}
                <circle cx={cx} cy={cy} r={14} fill="transparent" />
                <circle cx={cx} cy={cy} r={5} fill="var(--mark)" />
              </g>
            )}
          >
            <ErrorBar
              dataKey="range"
              direction="x"
              width={5}
              stroke="var(--mark)"
              strokeWidth={2}
              isAnimationActive={false}
            />
          </Scatter>
        </ScatterChart>
      </ResponsiveContainer>
    </figure>
  );
}
