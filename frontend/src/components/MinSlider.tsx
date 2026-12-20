import { useEffect, useState } from "react";

const SETTLE_MS = 200;

/** Minimum sample size. Follows the drag, and applies once it settles. */
export function MinSlider({
  label,
  value,
  max,
  step = 1,
  onChange,
}: {
  label: string;
  value: number;
  max: number;
  step?: number;
  onChange: (value: number) => void;
}) {
  const [dragged, setDragged] = useState<number | null>(null);
  useEffect(() => {
    if (dragged == null) return;
    const t = setTimeout(() => {
      onChange(dragged);
      setDragged(null);
    }, SETTLE_MS);
    return () => clearTimeout(t);
  }, [dragged, onChange]);

  const shown = dragged ?? value;
  return (
    <label className="filter">
      <span>{label}</span>
      <input
        type="range"
        min={step}
        step={step}
        max={Math.max(max, value)} // a shared link may ask for more
        value={shown}
        onChange={(e) => setDragged(Number(e.target.value))}
      />
      <output className="nums">{shown}</output>
    </label>
  );
}
