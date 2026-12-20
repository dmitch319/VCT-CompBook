import { Fragment, type ReactNode, useState } from "react";
import { useSearchParams } from "react-router-dom";

import { type ChartRow, RateChart } from "./RateChart";
import { formatSort, parseSort, type Sort, sortRows, type SortValue } from "../sort";

export interface Column<T> {
  key: string;
  label: ReactNode;
  title?: string;
  /** What the column sorts by. `desc` lets a range sort by a different end each way. */
  value: (row: T, desc: boolean) => SortValue;
  render: (row: T) => ReactNode;
  className?: string;
  /** Text columns read A-Z on the first click; numbers highest first. */
  text?: boolean;
}

const FIRST_ROWS = 50;
const CHART_ROWS = 15;

/** A table sorted by any column, both ways. The sort lives in the URL under `param`. */
export function DataTable<T>({
  rows,
  columns,
  rowKey,
  size,
  defaultSort,
  param = "sort",
  label,
  detail,
  openKey,
  footer,
  chart,
}: {
  rows: T[];
  columns: Column<T>[];
  rowKey: (row: T) => string;
  /** Sample size, to break ties */
  size: (row: T) => number;
  defaultSort: Sort;
  param?: string;
  label: string;
  /** Shown under the row whose key is `openKey` */
  detail?: (row: T) => ReactNode;
  openKey?: string | null;
  footer?: ReactNode;
  /** Draws the top rows as a chart above the table, in the same order */
  chart?: { row: (row: T) => ChartRow; unit: string; zoom?: boolean; legend?: ReactNode };
}) {
  const [params, setParams] = useSearchParams();
  const [showAll, setShowAll] = useState(false);
  const sort = parseSort(
    params.get(param),
    defaultSort,
    columns.map((c) => c.key),
  );
  const by = columns.find((c) => c.key === sort.key);
  const sorted = sortRows(rows, (r) => by?.value(r, sort.desc) ?? null, sort.desc, size);
  // An opened row from a shared link is shown even if it is past the first rows
  const openAt = openKey == null ? -1 : sorted.findIndex((r) => rowKey(r) === openKey);
  const shown = showAll ? sorted : sorted.slice(0, Math.max(FIRST_ROWS, openAt + 1));

  function sortBy(c: Column<T>) {
    const desc = c.key === sort.key ? !sort.desc : !c.text;
    const next = new URLSearchParams(params);
    next.set(param, formatSort({ key: c.key, desc }));
    setParams(next, { replace: true });
  }

  return (
    <>
      {chart && (
        <>
          <RateChart
            rows={sorted.slice(0, CHART_ROWS).map(chart.row)}
            label={`${label} chart`}
            unit={chart.unit}
            zoom={chart.zoom}
          />
          <p className="note muted">
            {chart.legend ?? "Dots are the rate, bars its 95% range."}
            {sorted.length > CHART_ROWS &&
              ` The first ${CHART_ROWS} of ${sorted.length}, in the table’s order.`}
          </p>
        </>
      )}
      <div className="table-scroll">
        <table className="stats data-table" aria-label={label}>
          <thead>
            <tr>
              {columns.map((c) => {
                const active = c.key === sort.key;
                return (
                  <th
                    key={c.key}
                    className={c.className}
                    title={c.title}
                    aria-sort={active ? (sort.desc ? "descending" : "ascending") : undefined}
                  >
                    <button type="button" onClick={() => sortBy(c)}>
                      {c.label}
                      <span className="sort-arrow" aria-hidden="true">
                        {active ? (sort.desc ? "▼" : "▲") : ""}
                      </span>
                    </button>
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody>
            {shown.map((row) => {
              const key = rowKey(row);
              return (
                <Fragment key={key}>
                  <tr>
                    {columns.map((c) => (
                      <td key={c.key} className={c.className}>
                        {c.render(row)}
                      </td>
                    ))}
                  </tr>
                  {detail && key === openKey && (
                    <tr className="detail-row">
                      <td colSpan={columns.length}>{detail(row)}</td>
                    </tr>
                  )}
                </Fragment>
              );
            })}
          </tbody>
          {footer && <tfoot>{footer}</tfoot>}
        </table>
      </div>
      {shown.length < sorted.length && (
        <button type="button" className="show-all" onClick={() => setShowAll(true)}>
          Show all {sorted.length}
        </button>
      )}
    </>
  );
}
