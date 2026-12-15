import { useEffect, useState } from "react";

const MAX = 50;
const SETTLE_MS = 200;

/** Minimum sample size. Follows the drag, and applies once it settles. */
export function MinMapsSlider({
  value,
  onChange,
}: {
  value: number;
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
      <span>Min. maps</span>
      <input
        type="range"
        min={1}
        max={Math.max(MAX, value)} // a shared link may ask for more
        value={shown}
        onChange={(e) => setDragged(Number(e.target.value))}
      />
      <output className="nums">{shown}</output>
    </label>
  );
}
