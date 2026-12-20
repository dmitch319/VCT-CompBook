import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";

import type {
  AdjustedCompList,
  AgentList,
  AnalysisOptions,
  ArchetypeList,
  CompList,
  CompRecord,
  CompRow,
  Rate,
  SideList,
  TeamList,
} from "../api";
import { mockApi, renderApp } from "../test/render";

function rate(wins: number, total: number): Rate {
  if (total === 0) return { wins, total, pct: null, ci_low: null, ci_high: null };
  const pct = (100 * wins) / total;
  return { wins, total, pct, ci_low: pct / 2, ci_high: (pct + 100) / 2 };
}

function record(wins: number, total: number): CompRecord {
  return {
    maps: rate(wins, total),
    vs_others: rate(wins, total),
    attack: rate(60, 120),
    defense: rate(66, 120),
  };
}

function comp(map_name: string, agents: string, wins: number, total: number): CompRow {
  return {
    map_name,
    agents: agents.split(","),
    archetype: "1D-2I-1C-1S",
    teams: 3,
    ...record(wins, total),
  };
}

const GOOD = "Fade,Jett,Killjoy,Omen,Sova";
const BAD = "Breach,Cypher,Omen,Raze,Viper";

const comps: CompList = {
  team_maps: 60,
  min_maps: 10,
  hidden: 7,
  items: [comp("Ascent", GOOD, 9, 12), comp("Lotus", BAD, 3, 12)],
};
const options: AnalysisOptions = {
  maps: [
    { name: "Ascent", maps: 20 },
    { name: "Lotus", maps: 10 },
  ],
  patches: [{ patch: "12.04", maps: 8 }],
  maps_without_patch: 4,
};
const base = {
  "/events": [],
  "/meta/last-sync": { finished_at: null, status: null, mode: null, matches_fetched: null },
  "/analysis/options": options,
};

/** Text of each body row's first cell, in order. */
function names(table: HTMLElement): string[] {
  return within(table)
    .getAllByRole("row")
    .slice(1)
    .map((r) => r.querySelector("td")?.textContent ?? "");
}

// The page is loaded lazily; have it ready so the first test does not wait for it
beforeAll(async () => {
  await import("./AnalysisPage");
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("comps", () => {
  it("ranks best first with sample and range, and flips to worst first in the URL", async () => {
    mockApi({ ...base, "/analysis/comps?min_maps=10": comps });
    const { currentUrl } = renderApp("/analysis");

    const table = await screen.findByRole("table", { name: "Comps" });
    expect(names(table)[0]).toContain("FadeJett");
    const best = within(table).getAllByRole("row")[1]!;
    expect(within(best).getByText("75.0%", { selector: "b" })).toBeInTheDocument();
    expect(within(best).getByText("9–3")).toBeInTheDocument();
    expect(within(best).getByText("38–88%")).toBeInTheDocument();
    expect(screen.getByText(/7 with fewer than 10 maps are hidden/)).toBeInTheDocument();
    // Every other rate in the row has its range and sample too
    expect(within(best).getByText("38–88% · n=12")).toBeInTheDocument(); // no mirrors
    expect(within(best).getByText("25–75% · n=120")).toBeInTheDocument(); // attack
    expect(within(best).getByText("28–78% · n=120")).toBeInTheDocument(); // defense
    expect(screen.getByRole("figure", { name: "Comps chart" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Worst first" }));
    expect(currentUrl()).toBe("/analysis?sort=win");
    expect(names(table)[0]).toContain("BreachCypher");
    expect(screen.getByRole("button", { name: "Worst first" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });

  it("sorts by any column, both ways", async () => {
    mockApi({ ...base, "/analysis/comps?min_maps=10": comps });
    const { currentUrl } = renderApp("/analysis");
    const table = await screen.findByRole("table", { name: "Comps" });

    const map = within(table).getByRole("button", { name: "Map" });
    fireEvent.click(map);
    expect(currentUrl()).toBe("/analysis?sort=map"); // text starts A-Z
    fireEvent.click(map);
    expect(currentUrl()).toBe("/analysis?sort=-map");
    expect(names(table)[0]).toContain("BreachCypher");
    expect(within(table).getByRole("columnheader", { name: "Map" })).toHaveAttribute(
      "aria-sort",
      "descending",
    );
  });

  it("asks the API for the URL's filters and keeps them when the view changes", async () => {
    const calls = mockApi({
      ...base,
      "/analysis/comps?map=Ascent&event=2001&patch=12.04&min_maps=3": comps,
    });
    renderApp("/analysis?map=Ascent&event=2001&patch=12.04&min=3&sort=win");

    await screen.findByRole("table", { name: "Comps" });
    expect(calls).toContain("/analysis/comps?map=Ascent&event=2001&patch=12.04&min_maps=3");
    await waitFor(() => expect(screen.getByLabelText("Map")).toHaveValue("Ascent"));
    // Not in the event list, but still shown
    expect(screen.getByRole("button", { name: "Event: Event 2001" })).toBeInTheDocument();
    expect(screen.getByText(/no patch for 4 maps/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Agents" })).toHaveAttribute(
      "href",
      "/analysis?map=Ascent&event=2001&patch=12.04&min=3&view=agents",
    );
  });

  it("pools the events ticked in the event list", async () => {
    const event = (id: number, name: string) => ({
      id, name, region: null, status: null, start_date: null, end_date: null, matches: 60, last_played_at: null,
    });
    const calls = mockApi({
      ...base,
      "/events": [event(2977, "Americas Stage 2"), event(2976, "EMEA Stage 2"), event(2765, "London")],
      "/analysis/comps?min_maps=10": comps,
      "/analysis/comps?event=2977&min_maps=10": comps,
      "/analysis/comps?event=2977&event=2976&min_maps=10": comps,
    });
    const { currentUrl } = renderApp("/analysis");
    const params = () => new URL(currentUrl(), "http://x").searchParams;

    fireEvent.click(screen.getByRole("button", { name: "Event: All events" }));
    fireEvent.click(await screen.findByRole("checkbox", { name: /Americas Stage 2/ }));
    expect(screen.getByRole("button", { name: "Event: Americas Stage 2" })).toBeInTheDocument();
    // The list stays open for the next one
    fireEvent.click(screen.getByRole("checkbox", { name: /EMEA Stage 2/ }));
    expect(params().get("event")).toBe("2977,2976");
    expect(screen.getByRole("button", { name: "Event: 2 events" })).toBeInTheDocument();
    await waitFor(() =>
      expect(calls).toContain("/analysis/comps?event=2977&event=2976&min_maps=10"),
    );

    fireEvent.click(screen.getByRole("checkbox", { name: /Americas Stage 2/ }));
    expect(params().get("event")).toBe("2976");
    fireEvent.click(screen.getByRole("button", { name: "Clear" }));
    expect(currentUrl()).toBe("/analysis");

    fireEvent.keyDown(screen.getByRole("checkbox", { name: /London/ }), { key: "Escape" });
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
  });

  it("sets the minimum with a slider that starts at 10", async () => {
    const calls = mockApi({
      ...base,
      "/analysis/comps?min_maps=10": comps,
      "/analysis/comps?min_maps=4": { ...comps, min_maps: 4 },
    });
    const { currentUrl } = renderApp("/analysis");
    const slider = await screen.findByRole("slider", { name: /Min. maps/ });
    expect(slider).toHaveValue("10");

    for (const value of ["8", "6", "4"]) fireEvent.change(slider, { target: { value } });
    await waitFor(() => expect(currentUrl()).toBe("/analysis?min=4"));
    await waitFor(() => expect(calls).toContain("/analysis/comps?min_maps=4"));
    expect(calls).not.toContain("/analysis/comps?min_maps=8"); // only where it settles
  });

  it("can choose the maps with no patch listed", async () => {
    const calls = mockApi({
      ...base,
      "/analysis/comps?min_maps=10": comps,
      "/analysis/comps?patch=none&min_maps=10": comps,
    });
    renderApp("/analysis");
    await screen.findByRole("option", { name: "No patch listed (4)" });
    fireEvent.change(screen.getByLabelText("Patch"), { target: { value: "none" } });
    await waitFor(() => expect(calls).toContain("/analysis/comps?patch=none&min_maps=10"));
    expect(screen.queryByText(/no patch for 4 maps/)).not.toBeInTheDocument();
  });

  it("offers the rare comps when the minimum hides all of them", async () => {
    mockApi({
      ...base,
      "/analysis/comps?min_maps=10": { ...comps, items: [], hidden: 9 },
      "/analysis/comps?min_maps=1": { ...comps, min_maps: 1, hidden: 0 },
    });
    const { currentUrl } = renderApp("/analysis");
    fireEvent.click(await screen.findByRole("link", { name: "Show all 9, however rare" }));
    expect(currentUrl()).toBe("/analysis?min=1");
    expect(await screen.findByRole("table", { name: "Comps" })).toBeInTheDocument();
  });

  it("opens a comp to its teams on that map", async () => {
    const teams: TeamList = {
      items: [
        { team_id: 1, name: "One And Done", tag: null, ...record(1, 1) },
        { team_id: 2, name: "Proven", tag: null, ...record(8, 11) },
      ],
    };
    teams.items[0]!.maps.ci_low = 21;
    mockApi({
      ...base,
      "/analysis/comps?min_maps=10": comps,
      [`/analysis/teams?comp=${encodeURIComponent(GOOD)}&map=Ascent`]: teams,
    });
    const { currentUrl } = renderApp("/analysis");

    const row = await screen.findByRole("button", { name: /Teams on Fade.*on Ascent/ });
    fireEvent.click(row);
    expect(row).toHaveAttribute("aria-expanded", "true");
    expect(new URL(currentUrl(), "http://x").searchParams.get("open")).toBe(`Ascent:${GOOD}`);
    // 8-3 is better proven than 1-0
    expect(names(await screen.findByRole("table", { name: "Teams" }))).toEqual([
      "Proven",
      "One And Done",
    ]);

    fireEvent.click(row);
    expect(currentUrl()).toBe("/analysis");
  });
});

describe("comp value", () => {
  const data: AdjustedCompList = {
    trained_at: "2026-12-19T14:00:00Z",
    team_maps: 60,
    min_maps: 10,
    hidden: 7,
    items: [
      { map_name: "Ascent", agents: GOOD.split(","), archetype: "1D-2I-1C-1S", teams: 3, maps: rate(9, 12), expected: 66.1, adjusted: 52.3, adjusted_low: 47.6, adjusted_high: 57 },
      { map_name: "Lotus", agents: BAD.split(","), archetype: "1D-1I-2C-1S", teams: 3, maps: rate(8, 10), expected: 70.2, adjusted: 47.5, adjusted_low: 42, adjusted_high: 53.1 },
    ],
    evaluation: {
      events: 17,
      maps: 1655,
      since: "2026-01-15",
      verdict: "unproven",
      models: [
        { model: "elo", log_loss: 0.6809, brier: 0.2439, vs_elo: null },
        { model: "comps", log_loss: 0.6799, brier: 0.2435, vs_elo: { mean: -0.001, ci_low: -0.0027, ci_high: 0.0008 } },
      ],
      calibration: [{ predicted: 55, actual: rate(110, 200) }],
    },
  };
  const strength = {
    items: [
      { team_id: 1, name: "Strong", tag: null, elo: 1700, maps: 90, last_played_at: "2026-10-18T06:00:00Z" },
    ],
  };
  const routes = { ...base, "/analysis/strength": strength };

  it("ranks by the adjusted rate, next to the raw one, and says if comps beat Elo", async () => {
    mockApi({ ...routes, "/analysis/adjusted?min_maps=10": data });
    renderApp("/analysis?view=adjusted&event=2001&patch=12.04");

    const table = await screen.findByRole("table", { name: "Comp value" });
    expect(names(table)[0]).toContain("FadeJett"); // though the other won more
    const best = within(table).getAllByRole("row")[1]!;
    for (const text of ["52.3%", "48–57%", "75.0%", "66.1%"]) {
      expect(within(best).getByText(text)).toBeInTheDocument();
    }
    expect(screen.getByRole("figure", { name: "Comp value chart" })).toBeInTheDocument();

    expect(
      screen.getByRole("heading", { name: "Comps add little beyond team strength" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/1,655 maps from 17 events/)).toBeInTheDocument();
    const models = screen.getByRole("table", { name: "Model scores" });
    expect(within(models).getByText("−0.0027 to +0.0008")).toBeInTheDocument();
    expect(screen.getByRole("figure", { name: "Calibration chart" })).toBeInTheDocument();
    expect(names(await screen.findByRole("table", { name: "Team strength" }))).toEqual(["Strong"]);

    // The model covers every event and patch, so those filters aren't offered
    expect(screen.queryByLabelText("Patch")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Event:/ })).not.toBeInTheDocument();
  });

  it("only claims comps matter when the scores say so", async () => {
    const better = { ...data, evaluation: { ...data.evaluation!, verdict: "better" as const } };
    mockApi({ ...routes, "/analysis/adjusted?map=Ascent&min_maps=10": better });
    renderApp("/analysis?view=adjusted&map=Ascent");
    expect(await screen.findByRole("heading", { name: /Comps matter/ })).toBeInTheDocument();
  });

  it("says so when no model has been trained", async () => {
    const untrained = { ...data, trained_at: null, items: [], evaluation: null };
    mockApi({ ...routes, "/analysis/adjusted?min_maps=10": untrained });
    renderApp("/analysis?view=adjusted");
    expect(await screen.findByText(/hasn’t been trained yet/)).toBeInTheDocument();
  });
});

describe("other views", () => {
  it("compares single and double controller, leaving mirrors out of their own column", async () => {
    const data: ArchetypeList = {
      team_maps: 100,
      role_counts: [
        { role: "Duelist", count: 1, teams: 9, ...record(50, 100), vs_others: rate(0, 0) },
        { role: "Controller", count: 1, teams: 9, ...record(27, 60), vs_others: rate(4, 14) },
        { role: "Controller", count: 2, teams: 8, ...record(23, 40), vs_others: rate(10, 14) },
      ],
      archetypes: [{ archetype: "1D-2I-1C-1S", teams: 9, ...record(27, 60) }],
    };
    mockApi({ ...base, "/analysis/archetypes": data });
    const { currentUrl } = renderApp("/analysis?view=archetypes");

    const table = await screen.findByRole("table", { name: "Role counts" });
    expect(names(table)).toEqual(["▸Double controller", "▸Single duelist", "▸Single controller"]);
    expect(screen.getByRole("table", { name: "Archetypes" })).toHaveTextContent("1D-2I-1C-1S");

    fireEvent.click(screen.getByRole("button", { name: "Controllers" }));
    expect(currentUrl()).toBe("/analysis?view=archetypes&role=Controller");
    expect(names(table)).toEqual(["▸Double controller", "▸Single controller"]);
  });

  it("shows agent pick rates per map and can sort by one map", async () => {
    const data: AgentList = {
      team_maps: 60,
      breakdown: "map",
      columns: [
        { key: "Ascent", team_maps: 40 },
        { key: "Lotus", team_maps: 20 },
      ],
      items: [
        { agent: "Omen", role: "Controller", picked: rate(40, 60), maps: rate(20, 40), vs_others: rate(5, 10), cells: [rate(36, 40), rate(4, 20)] },
        { agent: "Viper", role: "Controller", picked: rate(30, 60), maps: rate(18, 30), vs_others: rate(9, 12), cells: [rate(14, 40), rate(16, 20)] },
      ],
    };
    mockApi({ ...base, "/analysis/agents?breakdown=map": data });
    renderApp("/analysis?view=agents");

    const picks = await screen.findByRole("table", { name: "Pick rates" });
    expect(names(picks)).toEqual(["Omen", "Viper"]);
    // Pick rates have a range in the cell and the sample in the heading or beside it
    expect(within(picks).getByText("33–83% · n=60")).toBeInTheDocument();
    expect(within(picks).getByText("45–95%")).toBeInTheDocument();
    expect(within(picks).getByText("n=40")).toBeInTheDocument();
    fireEvent.click(within(picks).getByRole("button", { name: /Lotus/ }));
    expect(names(picks)).toEqual(["Viper", "Omen"]);
    expect(names(screen.getByRole("table", { name: "Agent win rates" }))).toEqual(["Viper", "Omen"]);
  });

  it("shows the round balance with an overall row", async () => {
    const data: SideList = {
      overall: { map_name: "All maps", maps: 30, attack: rate(300, 600) },
      items: [
        { map_name: "Split", maps: 10, attack: rate(120, 200) },
        { map_name: "Ascent", maps: 20, attack: rate(180, 400) },
      ],
    };
    mockApi({ ...base, "/analysis/sides": data });
    renderApp("/analysis?view=sides");

    const table = await screen.findByRole("table", { name: "Round balance" });
    expect(names(table)).toEqual(["Split", "Ascent", "All maps"]);
    expect(screen.queryByRole("slider")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Defense-sided first" }));
    expect(names(table)).toEqual(["Ascent", "Split", "All maps"]);
  });
});
