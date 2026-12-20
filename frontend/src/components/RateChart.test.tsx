import { render, screen } from "@testing-library/react";
import type { ReactElement } from "react";
import { expect, it, vi } from "vitest";

import { RateChart } from "./RateChart";

// jsdom has no layout, so give the chart a size
vi.mock("recharts", async (original) => {
  const recharts = await original<typeof import("recharts")>();
  const { cloneElement } = await import("react");
  return {
    ...recharts,
    ResponsiveContainer: ({ children }: { children: ReactElement<{ width: number; height: number }> }) =>
      cloneElement(children, { width: 800, height: 200 }),
  };
});

it("draws the raw rate as a ring on the same row as the adjusted one", () => {
  const { container } = render(
    <RateChart
      label="Value chart"
      unit="maps"
      zoom
      rows={[{ key: "a", name: "Good", rate: { wins: 9, total: 12, pct: 52, ci_low: 47, ci_high: 57 }, raw: 75 }]}
    />,
  );
  expect(screen.getAllByText("Good")).toHaveLength(1);
  expect(screen.getByText("52.0% vs 75.0% raw, 12 maps")).toBeInTheDocument();
  const ring = container.querySelector(".raw-mark circle")!;
  // Zoomed to 25-75%, so the raw rate sits at the right edge
  expect(Number(ring.getAttribute("cx"))).toBeCloseTo(780, 0);
});

it("draws each rate's 95% interval as an error bar, with the sample beside it", () => {
  const { container } = render(
    <RateChart
      label="Comps chart"
      unit="maps"
      rows={[
        { key: "a", name: "Good", context: "Ascent", rate: { wins: 9, total: 12, pct: 75, ci_low: 46.8, ci_high: 91.1 } },
        { key: "b", name: "Bad", rate: { wins: 3, total: 12, pct: 25, ci_low: 8.9, ci_high: 53.2 } },
        { key: "c", name: "Never played", rate: { wins: 0, total: 0, pct: null, ci_low: null, ci_high: null } },
      ]}
    />,
  );
  expect(screen.getByText("Ascent · 75.0% of 12 maps")).toBeInTheDocument();
  expect(screen.getByText("25.0% of 12 maps")).toBeInTheDocument();
  expect(screen.queryByText("Never played")).not.toBeInTheDocument();

  const bars = [...container.querySelectorAll(".recharts-errorBar")];
  expect(bars).toHaveLength(2);
  // Each bar's middle line spans its interval on the 0-100% axis (290px of labels, 20px margin)
  const spans = bars.map((bar) => {
    const line = bar.querySelectorAll("line")[1]!;
    return ["x1", "x2"].map((x) => (100 * (Number(line.getAttribute(x)) - 290)) / (800 - 310));
  });
  expect(spans[0]![0]).toBeCloseTo(46.8, 0);
  expect(spans[0]![1]).toBeCloseTo(91.1, 0);
  expect(spans[1]![0]).toBeCloseTo(8.9, 0);
  expect(spans[1]![1]).toBeCloseTo(53.2, 0);
  // Not waiting on an animation to become visible
  expect(container.querySelector(".recharts-errorBar [style*='scaleX(0)']")).toBeNull();
});
