import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { useEffect } from "react";
import { MemoryRouter, useLocation } from "react-router-dom";
import { vi } from "vitest";

import App from "../App";

/** Stub fetch with canned JSON per API path (query string included). */
export function mockApi(routes: Record<string, unknown>) {
  const calls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: string) => {
      const path = input.replace(/^\/api/, "");
      calls.push(path);
      if (!(path in routes)) {
        return new Response(JSON.stringify({ detail: "Not found" }), { status: 404 });
      }
      return new Response(JSON.stringify(routes[path]), { status: 200 });
    }),
  );
  return calls;
}

function LocationSpy({ onChange }: { onChange: (url: string) => void }) {
  const loc = useLocation();
  useEffect(() => {
    onChange(loc.pathname + loc.search);
  }, [onChange, loc]);
  return null;
}

/** The whole app at a URL; currentUrl() reads where it navigated to. */
export function renderApp(url: string) {
  let current = url;
  const track = (next: string) => {
    current = next;
  };
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[url]}>
        <App />
        <LocationSpy onChange={track} />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return { currentUrl: () => current };
}
