import { useEffect, useRef, useState } from "react";

import type { EventSummary } from "../api";

/** A checkbox list of events, to pool several. None ticked means all of them. */
export function EventPicker({
  events,
  selected,
  onChange,
}: {
  events: EventSummary[];
  selected: number[];
  onChange: (ids: number[]) => void;
}) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    const closeOutside = (e: PointerEvent) => {
      if (!root.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", closeOutside);
    return () => document.removeEventListener("pointerdown", closeOutside);
  }, [open]);

  const known = new Set(events.map((e) => e.id));
  const options = [
    // Events from a shared link that aren't in the list still show as chosen
    ...selected.filter((id) => !known.has(id)).map((id) => ({ id, name: `Event ${id}`, matches: null })),
    ...events,
  ];
  const summary =
    selected.length === 0
      ? "All events"
      : selected.length === 1
        ? (options.find((e) => e.id === selected[0])?.name ?? "1 event")
        : `${selected.length} events`;

  function toggle(id: number) {
    onChange(selected.includes(id) ? selected.filter((x) => x !== id) : [...selected, id]);
  }

  return (
    <div className="filter">
      <span>Event</span>
      <div
        className="event-picker"
        ref={root}
        onKeyDown={(e) => {
          if (e.key === "Escape" && open) {
            setOpen(false);
            button.current?.focus();
          }
        }}
      >
        <button
          type="button"
          ref={button}
          aria-expanded={open}
          aria-label={`Event: ${summary}`}
          title={selected.map((id) => options.find((e) => e.id === id)?.name).join("\n")}
          onClick={() => setOpen(!open)}
        >
          <span>{summary}</span>
          <span aria-hidden="true">▾</span>
        </button>
        {open && (
          <div className="panel event-menu" role="group" aria-label="Events">
            <div className="event-menu-head">
              <span>{selected.length ? `${selected.length} selected` : "All events"}</span>
              <button type="button" disabled={selected.length === 0} onClick={() => onChange([])}>
                Clear
              </button>
            </div>
            <div className="event-options">
              {options.map((e) => (
                <label key={e.id}>
                  <input
                    type="checkbox"
                    checked={selected.includes(e.id)}
                    onChange={() => toggle(e.id)}
                  />
                  <span>
                    {e.name} {e.matches != null && <span className="muted">({e.matches})</span>}
                  </span>
                </label>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
