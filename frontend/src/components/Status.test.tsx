import { act, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { Loading, SLOW_AFTER_MS } from "./Status";

afterEach(() => {
  vi.useRealTimers();
});

it("explains a slow first load once it has taken a while", () => {
  vi.useFakeTimers();
  render(<Loading />);
  expect(screen.getByRole("status")).toHaveTextContent("Loading…");
  expect(screen.queryByText(/server sleeps/)).not.toBeInTheDocument();

  act(() => {
    vi.advanceTimersByTime(SLOW_AFTER_MS);
  });
  expect(screen.getByText(/server sleeps/)).toBeInTheDocument();
});
