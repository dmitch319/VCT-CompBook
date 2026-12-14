import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { EventSummary, LastSync, MatchDetail, MatchList, MatchSummary } from "../api";
import { mockApi, renderApp } from "../test/render";

const ALPHA = { id: 11, name: "Team Alpha", tag: "ALP" };
const BRAVO = { id: 22, name: "Team Bravo", tag: null };

const summary: MatchSummary = {
  id: 1001,
  event: { id: 2001, name: "Masters Santiago" },
  stage: "Playoffs",
  series: "Upper Final",
  played_at: "2026-03-10T18:00:00Z",
  best_of: 3,
  patch: "12.04",
  team1: { ...ALPHA, score: 2 },
  team2: { ...BRAVO, score: 0 },
  winner_team_id: ALPHA.id,
  maps: [{ order: 1, map_name: "Ascent", team1_rounds: 13, team2_rounds: 9, winner_team_id: 11 }],
};

const events: EventSummary[] = [
  {
    id: 2001,
    name: "Masters Santiago",
    region: null,
    status: "completed",
    start_date: null,
    end_date: null,
    matches: 1,
    last_played_at: summary.played_at,
  },
  {
    id: 2002,
    name: "Masters Toronto",
    region: null,
    status: "completed",
    start_date: null,
    end_date: null,
    matches: 30,
    last_played_at: null,
  },
];

const lastSync: LastSync = {
  finished_at: new Date(Date.now() - 3 * 3600_000).toISOString(),
  status: "success",
  mode: "incremental",
  matches_fetched: 2,
};

function list(items: MatchSummary[], total = items.length, offset = 0): MatchList {
  return { total, limit: 20, offset, items };
}

const player = (id: number, handle: string, agent: string) => ({
  player_id: id,
  handle,
  agents: [agent],
  maps_played: 1,
  rating: 1.1,
  acs: 230,
  kills: 18,
  deaths: 15,
  assists: 6,
  kast: 74,
  adr: 151.3,
  hs_pct: 27,
  first_kills: 3,
  first_deaths: 2,
});

function detail(selected: number | null): MatchDetail {
  return {
    ...summary,
    veto: [
      { step: 1, team_id: 11, action: "pick", map_name: "Ascent" },
      { step: 2, team_id: null, action: "pick", map_name: "Lotus" }, // unresolved by the pipeline
      { step: 3, team_id: null, action: "decider", map_name: "Sunset" },
    ],
    maps: ["Ascent", "Lotus"].map((name, i) => ({
      order: i + 1,
      map_name: name,
      team1_rounds: 13,
      team2_rounds: 9 + i * 2,
      winner_team_id: 11,
      patch: "12.04",
      picked_by_team_id: i === 0 ? 11 : 22,
      duration_seconds: 2467,
      teams: [
        {
          team_id: 11,
          won: true,
          agents: ["Fade", "Jett", "Killjoy", "Omen", "Sova"],
          archetype: "1D-2I-1C-1S",
          start_side: "defense",
          rounds_won: 13,
          rounds_won_attack: 6,
          rounds_won_defense: 7,
          rounds_won_ot: 0,
        },
      ],
    })),
    selected_map: selected,
    lineups: [
      { team_id: 11, players: [player(101, "alp_1", "Jett")] },
      { team_id: 22, players: [player(201, "brv_1", "Raze")] },
    ],
    rounds:
      selected == null
        ? null
        : [{ round_number: 1, winner_team_id: 22, winner_side: "attack", win_type: "boom" }],
  };
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("matches list", () => {
  it("shows matches and the last sync time", async () => {
    mockApi({
      "/events": events,
      "/meta/last-sync": lastSync,
      "/matches?limit=20&offset=0": list([summary]),
    });
    renderApp("/");

    const row = await screen.findByRole("link", { name: /Team Alpha/ });
    expect(row).toHaveAttribute("href", "/matches/1001");
    expect(within(row).getByText("Ascent")).toBeInTheDocument();
    expect(await screen.findByText("Data updated 3 hours ago")).toBeInTheDocument();
  });

  it("reads the event and page from the URL and asks the API for them", async () => {
    const calls = mockApi({
      "/events": events,
      "/meta/last-sync": lastSync,
      "/matches?event=2001&limit=20&offset=20": list([summary], 41, 20),
    });
    renderApp("/?event=2001&page=2");

    expect(await screen.findByText("Page 2 of 3")).toBeInTheDocument();
    expect(calls).toContain("/matches?event=2001&limit=20&offset=20");
    await waitFor(() => expect(screen.getByRole("combobox")).toHaveValue("2001"));
  });

  it("puts a new event filter in the URL and goes back to page 1", async () => {
    mockApi({
      "/events": events,
      "/meta/last-sync": lastSync,
      "/matches?event=2001&limit=20&offset=20": list([summary], 41, 20),
      "/matches?event=2002&limit=20&offset=0": list([]),
      "/matches?limit=20&offset=0": list([summary]),
    });
    const { currentUrl } = renderApp("/?event=2001&page=2");
    const select = await screen.findByRole("combobox");
    await screen.findByRole("option", { name: "Masters Toronto (30)" });

    fireEvent.change(select, { target: { value: "2002" } });
    expect(currentUrl()).toBe("/?event=2002");
    expect(await screen.findByText("No matches yet.")).toBeInTheDocument();

    fireEvent.change(select, { target: { value: "" } });
    expect(currentUrl()).toBe("/");
  });
});

describe("match page", () => {
  it("shows every map by default and links to each one", async () => {
    mockApi({ "/meta/last-sync": lastSync, "/matches/1001": detail(null) });
    renderApp("/matches/1001");

    const tabs = await screen.findByRole("navigation", { name: "Maps" });
    expect(within(tabs).getByRole("link", { name: "All maps" })).toHaveClass("active");
    expect(within(tabs).getByRole("link", { name: /Lotus/ })).toHaveAttribute(
      "href",
      "/matches/1001?map=2",
    );
    // Both map cards, the veto with the pick filled in from the map, and both lineups
    expect(screen.getAllByText("1D-2I-1C-1S")).toHaveLength(2);
    expect(screen.getByText("ALP pick Ascent; Team Bravo pick Lotus; Sunset remains")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Team Bravo" })).toBeInTheDocument();
    expect(screen.getByText("alp_1")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Rounds" })).not.toBeInTheDocument();
  });

  it("switches to one map through the URL", async () => {
    const calls = mockApi({
      "/meta/last-sync": lastSync,
      "/matches/1001": detail(null),
      "/matches/1001?map=2": detail(2),
    });
    const { currentUrl } = renderApp("/matches/1001");
    const tabs = await screen.findByRole("navigation", { name: "Maps" });

    fireEvent.click(within(tabs).getByRole("link", { name: /Lotus/ }));
    expect(currentUrl()).toBe("/matches/1001?map=2");
    expect(await screen.findByRole("heading", { name: "Rounds" })).toBeInTheDocument();
    expect(calls).toContain("/matches/1001?map=2");
    expect(screen.getByLabelText("Round 1 won by Team Bravo on attack (boom)")).toBeInTheDocument();
    expect(within(tabs).getByRole("link", { name: /Lotus/ })).toHaveClass("active");
  });

  it("explains a match that doesn't exist", async () => {
    mockApi({ "/meta/last-sync": lastSync });
    renderApp("/matches/999");
    expect(await screen.findByRole("alert")).toHaveTextContent("Not found");
  });
});
