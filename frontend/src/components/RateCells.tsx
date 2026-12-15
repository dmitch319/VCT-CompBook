import type { Rate } from "../api";
import { rangeText, stat } from "../format";

/** A rate with its 95% range and sample size under it. */
export function RateCell({
  rate: r,
  unit,
  decimals = 0,
}: {
  rate: Rate;
  /** What the sample counts, e.g. "rounds" */
  unit: string;
  decimals?: number;
}) {
  if (r.pct == null) return <span title={`No ${unit}`}>–</span>;
  return (
    <span
      className="rate-cell"
      title={`${r.wins} of ${r.total} ${unit}, 95% range ${rangeText(r, decimals)}`}
    >
      <span>{stat(r.pct, 1, "%")}</span>
      <small>
        {rangeText(r, decimals)} · n={r.total}
      </small>
    </span>
  );
}
