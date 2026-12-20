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

import type { CalibrationBin } from "../api";
import { rangeText, stat } from "../format";

const tick = { fill: "var(--muted)", fontSize: 12 };

/** How often favourites won, by how likely the model made them. On the line is right. */
export function CalibrationChart({ bins }: { bins: CalibrationBin[] }) {
  const data = bins.flatMap((b) => {
    const { pct, ci_low: low, ci_high: high } = b.actual;
    if (pct == null || low == null || high == null) return [];
    return [{ ...b, pct, low, high, range: [pct - low, high - pct] as [number, number] }];
  });
  if (data.length === 0) return null;

  // The same scale both ways, in tens, so the line is a true diagonal
  const from = Math.floor(Math.min(50, ...data.map((b) => b.low)) / 10) * 10;
  const to = Math.ceil(Math.max(...data.flatMap((b) => [b.high, b.predicted])) / 10) * 10;
  const ticks = Array.from({ length: (to - from) / 10 + 1 }, (_, i) => from + 10 * i);
  const axis = {
    type: "number" as const,
    domain: [from, to],
    ticks,
    tick,
    tickFormatter: (v: number) => `${v}%`,
    stroke: "var(--border)",
  };

  return (
    <figure className="calibration" aria-label="Calibration chart">
      <figcaption className="note">
        <b>When the model says 60%, does it happen 60% of the time?</b>
        <div className="muted">
          Favourites’ actual win rate (up) by predicted chance (across), for Elo and comps. Dots on
          the dashed line are exactly right; bars are 95% ranges.
        </div>
      </figcaption>
      <ResponsiveContainer width="100%" height={300}>
        <ScatterChart margin={{ top: 8, right: 20, bottom: 0, left: 0 }}>
          <CartesianGrid stroke="var(--border)" />
          <XAxis dataKey="predicted" {...axis} />
          <YAxis dataKey="pct" width={45} {...axis} />
          <ReferenceLine
            segment={[
              { x: from, y: from },
              { x: to, y: to },
            ]}
            stroke="var(--muted)"
            strokeDasharray="6 4"
          />
          <Tooltip
            cursor={false}
            isAnimationActive={false}
            content={({ active, payload }) => {
              const bin = active ? (payload?.[0]?.payload as CalibrationBin | undefined) : undefined;
              if (!bin) return null;
              return (
                <div className="panel chart-tip">
                  <b>{stat(bin.actual.pct, 1, "%")}</b> won ({rangeText(bin.actual)})
                  <div className="muted">{stat(bin.predicted, 1, "%")} predicted</div>
                  <div className="muted">{bin.actual.total} maps</div>
                </div>
              );
            }}
          />
          <Scatter
            data={data}
            isAnimationActive={false}
            shape={({ cx, cy }: { cx?: number; cy?: number }) => (
              <g>
                <circle cx={cx} cy={cy} r={14} fill="transparent" />
                <circle cx={cx} cy={cy} r={5} fill="var(--mark)" />
              </g>
            )}
          >
            <ErrorBar
              dataKey="range"
              direction="y"
              width={5}
              stroke="var(--mark)"
              strokeWidth={2}
              isAnimationActive={false}
            />
          </Scatter>
        </ScatterChart>
      </ResponsiveContainer>
      <details className="note">
        <summary>As a table</summary>
        <table className="stats" aria-label="Calibration">
          <thead>
            <tr>
              <th>Predicted</th>
              <th>Won</th>
              <th>95% range</th>
              <th>Maps</th>
            </tr>
          </thead>
          <tbody>
            {data.map((b) => (
              <tr key={b.predicted}>
                <td>{stat(b.predicted, 1, "%")}</td>
                <td>{stat(b.pct, 1, "%")}</td>
                <td>{rangeText(b.actual)}</td>
                <td>{b.actual.total}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}
