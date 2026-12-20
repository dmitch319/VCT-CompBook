import type { ReactNode } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { ErrorMessage, Loading } from "./Status";

export function FilterSelect({
  label,
  all,
  value,
  options = [],
  onChange,
}: {
  label: string;
  /** The "no filter" choice, if there is one */
  all?: string;
  value: string | number | null;
  options?: [value: string, text: string][];
  onChange: (value: string) => void;
}) {
  const current = value == null ? "" : String(value);
  return (
    <label className="filter">
      <span>{label}</span>
      <select value={current} onChange={(e) => onChange(e.target.value)}>
        {all && <option value="">{all}</option>}
        {options.map(([v, text]) => (
          <option key={v} value={v}>
            {text}
          </option>
        ))}
        {/* A value from a shared link that isn't in the list still shows as chosen */}
        {current && !options.some(([v]) => v === current) && (
          <option value={current}>{current}</option>
        )}
      </select>
    </label>
  );
}

/** Buttons that set one URL parameter; the first choice is the default and leaves it out. */
export function ParamToggle({
  param,
  label,
  choices,
}: {
  param: string;
  label: string;
  choices: [value: string, text: string][];
}) {
  const [params, setParams] = useSearchParams();
  // A sort on some other column matches neither end, so nothing is pressed
  const current = params.get(param) ?? choices[0]?.[0];
  return (
    <div className="toggle" role="group" aria-label={label}>
      {choices.map(([v, text], i) => (
        <button
          key={v}
          type="button"
          aria-pressed={v === current}
          onClick={() => {
            const next = new URLSearchParams(params);
            if (i === 0) next.delete(param);
            else next.set(param, v);
            setParams(next, { replace: true });
          }}
        >
          {text}
        </button>
      ))}
    </div>
  );
}

/** The two ends of a ranking, so the worst is as easy to find as the best. */
export function EndsToggle({
  best = "Best first",
  worst = "Worst first",
}: {
  best?: string;
  worst?: string;
}) {
  return (
    <ParamToggle
      param="sort"
      label="Order"
      choices={[
        ["-win", best],
        ["win", worst],
      ]}
    />
  );
}

/** Loading and error states, and dimming while a changed filter loads. */
export function Result<T>({
  query,
  children,
}: {
  query: { data: T | undefined; error: Error | null; isPlaceholderData: boolean };
  children: (data: T) => ReactNode;
}) {
  if (query.error) return <ErrorMessage error={query.error} />;
  if (query.data === undefined) return <Loading />;
  return (
    <div className={query.isPlaceholderData ? "loading-dim" : undefined}>{children(query.data)}</div>
  );
}

/** Nothing to show: either nothing was played, or the minimum hides all of it. */
export function Empty({ hidden = 0, minMaps = 1 }: { hidden?: number; minMaps?: number }) {
  const [params] = useSearchParams();
  if (hidden === 0) return <p className="message">No maps match these filters.</p>;
  const next = new URLSearchParams(params);
  next.set("min", "1");
  return (
    <p className="message">
      Nothing here was played on at least {minMaps} maps.{" "}
      <Link to={`?${next}`}>Show all {hidden}, however rare</Link>
    </p>
  );
}

export function HiddenNote({
  hidden,
  min,
  unit = "maps",
}: {
  hidden: number;
  min: number;
  unit?: string;
}) {
  const [params] = useSearchParams();
  if (hidden === 0) return null;
  const next = new URLSearchParams(params);
  next.set("min", "1");
  return (
    <>
      {" "}
      {hidden} with fewer than {min} {unit} {hidden === 1 ? "is" : "are"} hidden.{" "}
      <Link to={`?${next}`}>Show all</Link>
    </>
  );
}

/** A button that opens or closes one row (?open=), for its teams. */
export function OpenRowButton({
  rowKey,
  name,
  children,
}: {
  rowKey: string;
  name: string;
  children: ReactNode;
}) {
  const [params, setParams] = useSearchParams();
  const open = params.get("open") === rowKey;
  return (
    <button
      type="button"
      className="open-row"
      aria-expanded={open}
      aria-label={`Teams on ${name}`}
      onClick={() => {
        const next = new URLSearchParams(params);
        if (open) next.delete("open");
        else next.set("open", rowKey);
        next.delete("tsort");
        setParams(next, { replace: true });
      }}
    >
      <span className="caret" aria-hidden="true">
        {open ? "▾" : "▸"}
      </span>
      {children}
    </button>
  );
}
