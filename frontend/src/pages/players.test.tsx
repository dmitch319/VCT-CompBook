import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeAll, expect, it, vi } from "vitest";

import type { PlayerList, PlayerRow } from "../api";
import { mockApi, renderApp } from "../test/render";

function player(id: number, handle: string, over: Partial<PlayerRow> = {}): PlayerRow {
  return {
    player_id: id,
    handle,
    team: "Team Alpha",
    team_tag: "ALP",
    agents: [{ agent: "Jett", maps: 20 }],
    rounds: 400,
    maps: 20,
    rating: 1.1,
    acs: 220,
    kills: 300,
    deaths: 250,
    assists: 80,
    kd: 1.2,
    kast: 74,
    adr: 151.3,
    hs_pct: 27,
    kpr: 0.75,
    apr: 0.2,
    fkpr: 0.15,
    fdpr: 0.1,
    ...over,
  };
}

function list(items: PlayerRow[], hidden = 0, min_rounds = 100): PlayerList {
  return { min_rounds, hidden, agents: [{ agent: "Jett", maps: 20 }, { agent: "Sova", maps: 9 }], items };
}

const ACE = player(1, "ace", { rating: 1.3, acs: 210 });
const BEE = player(2, "bee", {
  acs: 250,
  agents: ["Sova", "Fade", "Gekko", "Skye"].map((agent, i) => ({ agent, maps: 9 - i })),
});
const base = {
  "/events": [{ id: 7, name: "Masters", matches: 3 }],
  "/meta/last-sync": { finished_at: null, status: null, mode: null, matches_fetched: null },
};

function handles(): string[] {
  return within(screen.getByRole("table", { name: "Players" }))
    .getAllByRole("row")
    .slice(1)
    .map((r) => r.querySelector("b")?.textContent ?? "");
}

// The page is loaded lazily; have it ready so the first test does not wait for it
beforeAll(async () => {
  await import("./PlayersPage");
});

afterEach(() => {
  vi.unstubAllGlobals();
});

it("ranks by rating, and sorts by any stat in the URL", async () => {
  mockApi({ ...base, "/players?min_rounds=100": list([BEE, ACE], 5) });
  const { currentUrl } = renderApp("/players");

  const table = await screen.findByRole("table", { name: "Players" });
  expect(handles()).toEqual(["ace", "bee"]);
  expect(screen.getByText(/5 with fewer than 100 rounds are hidden/)).toBeInTheDocument();
  const bee = within(table).getAllByRole("row")[2]!;
  expect(within(bee).getByText("Gekko")).toBeInTheDocument();
  expect(within(bee).queryByText("Skye")).not.toBeInTheDocument(); // past the top three
  expect(within(bee).getByText("+1")).toBeInTheDocument();
  expect(screen.queryByText(/leaves some stats out/)).not.toBeInTheDocument();

  fireEvent.click(within(table).getByRole("button", { name: /ACS/ }));
  expect(handles()).toEqual(["bee", "ace"]);
  expect(currentUrl()).toBe("/players?sort=-acs");
});

it("filters by event and agent together", async () => {
  mockApi({
    ...base,
    "/players?min_rounds=100": list([ACE, BEE]),
    "/players?agent=Jett&min_rounds=100": list([ACE]),
    "/players?event=7&agent=Jett&min_rounds=100": list([BEE]),
  });
  const { currentUrl } = renderApp("/players");
  await screen.findByRole("table", { name: "Players" });

  fireEvent.change(screen.getByRole("combobox", { name: "Agent" }), { target: { value: "Jett" } });
  expect(await screen.findByRole("heading", { name: "Players on Jett" })).toBeInTheDocument();
  await waitFor(() => expect(handles()).toEqual(["ace"]));

  fireEvent.click(screen.getByRole("button", { name: /^Event/ }));
  fireEvent.click(await screen.findByRole("checkbox", { name: /Masters/ }));
  await waitFor(() => expect(handles()).toEqual(["bee"]));
  expect(currentUrl()).toBe("/players?agent=Jett&event=7");
});

it("sets the minimum rounds, and offers to drop it when it hides everyone", async () => {
  mockApi({
    ...base,
    "/players?min_rounds=100": list([ACE]),
    "/players?min_rounds=500": list([], 2, 500),
    "/players?min_rounds=1": list([ACE, BEE], 0, 1),
  });
  const { currentUrl } = renderApp("/players");
  await screen.findByRole("table", { name: "Players" });

  fireEvent.change(screen.getByRole("slider", { name: /Min. rounds/ }), { target: { value: "500" } });
  fireEvent.click(await screen.findByRole("link", { name: "Show all 2, however few" }));
  await waitFor(() => expect(handles()).toEqual(["ace", "bee"]));
  expect(currentUrl()).toBe("/players?min=1");
});

it("ranks by ACS where vlr.gg lists no ratings, and explains the gaps", async () => {
  const unrated = [ACE, BEE].map((p) => ({ ...p, rating: null, kast: null }));
  mockApi({ ...base, "/players?min_rounds=100": list(unrated) });
  renderApp("/players");

  await screen.findByRole("table", { name: "Players" });
  expect(handles()).toEqual(["bee", "ace"]);
  expect(screen.getByText(/Nobody here has a rating, so ACS ranks them/)).toBeInTheDocument();
  expect(screen.getByText(/fewer than 100 of the player’s rounds/)).toBeInTheDocument();
});
