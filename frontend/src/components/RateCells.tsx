import type { Rate } from "../api";
import { stat } from "../format";

const range = (r: Rate) => `${stat(r.ci_low)}–${stat(r.ci_high, 0, "%")}`;

function describe(r: Rate): string {
  return r.total ? `${r.wins} of ${r.total} won, 95% range ${range(r)}` : "No maps";
}

/** The win rate as a dot on its confidence range, on a 0-100% axis with 50% marked. */
export function RangeBar({ rate: r }: { rate: Rate }) {
  if (r.pct == null || r.ci_low == null || r.ci_high == null) return <>–</>;
  return (
    <span className="range" title={describe(r)}>
      <span className="range-plot" aria-hidden="true">
        <span
          className="range-ci"
          style={{ left: `${r.ci_low}%`, width: `${r.ci_high - r.ci_low}%` }}
        />
        <span className="range-dot" style={{ left: `${r.pct}%` }} />
      </span>
      <span className="range-text">{range(r)}</span>
    </span>
  );
}

/** A rate with its sample size in brackets. */
export function RateWithSample({ rate: r }: { rate: Rate }) {
  return (
    <span title={describe(r)}>
      {stat(r.pct, 1, "%")} <span className="muted">({r.total})</span>
    </span>
  );
}

/** Rounds won on one side. */
export function SideRate({ rate: r }: { rate: Rate }) {
  return <span title={`${r.wins} of ${r.total} rounds won`}>{stat(r.pct, 0, "%")}</span>;
}
