import { Link, useSearchParams } from "react-router-dom";

import { type PlayerRow, useEvents, usePlayers } from "../api";
import { Empty, FilterSelect, HiddenNote, Result } from "../components/AnalysisControls";
import { type Column, DataTable } from "../components/DataTable";
import { EventPicker } from "../components/EventPicker";
import { MinSlider } from "../components/MinSlider";
import { positiveInt, positiveInts, stat } from "../format";

const DEFAULT_MIN_ROUNDS = 100;
const TOP_AGENTS = 3;

type StatKey = "rating" | "acs" | "kd" | "kast" | "adr" | "hs_pct" | "kpr" | "apr" | "fkpr" | "fdpr";

function statColumn(
  key: StatKey,
  label: string,
  title: string,
  decimals: number,
  suffix = "",
): Column<PlayerRow> {
  return {
    key,
    label,
    title,
    value: (p) => p[key],
    render: (p) => stat(p[key], decimals, suffix),
  };
}

const COLUMNS: Column<PlayerRow>[] = [
  {
    key: "player",
    label: "Player",
    value: (p) => p.handle,
    render: (p) => (
      <>
        <b>{p.handle}</b> <small title={p.team}>{p.team_tag ?? p.team}</small>
      </>
    ),
    className: "what",
    text: true,
  },
  {
    key: "agents",
    label: "Top agents",
    title: "Most-played agents at the events chosen, with the maps on each",
    value: (p) => p.agents[0]?.agent ?? null,
    render: (p) => (
      <span
        className="agent-pool"
        title={p.agents.map((a) => `${a.agent}: ${a.maps}`).join("\n")}
      >
        {p.agents.slice(0, TOP_AGENTS).map((a) => (
          <span key={a.agent} className="agent">
            {a.agent} <small>{a.maps}</small>
          </span>
        ))}
        {p.agents.length > TOP_AGENTS && <small>+{p.agents.length - TOP_AGENTS}</small>}
      </span>
    ),
    className: "text",
    text: true,
  },
  {
    key: "rounds",
    label: "Rounds",
    title: "Sample size: rounds in the maps counted",
    value: (p) => p.rounds,
    render: (p) => p.rounds,
  },
  { key: "maps", label: "Maps", value: (p) => p.maps, render: (p) => p.maps },
  statColumn("rating", "Rating", "vlr.gg's rating", 2),
  statColumn("acs", "ACS", "Average combat score", 0),
  {
    ...statColumn("kd", "K/D", "Kills per death", 2),
    render: (p) => (
      <span title={`${stat(p.kills)} kills, ${stat(p.deaths)} deaths, ${stat(p.assists)} assists`}>
        {stat(p.kd, 2)}
      </span>
    ),
  },
  statColumn("kast", "KAST", "Rounds with a kill, assist, survival or trade", 0, "%"),
  statColumn("adr", "ADR", "Average damage per round", 0),
  statColumn("hs_pct", "HS%", "Headshot percentage", 0, "%"),
  statColumn("kpr", "KPR", "Kills per round", 2),
  statColumn("apr", "APR", "Assists per round", 2),
  statColumn("fkpr", "FKPR", "First kills per round", 2),
  statColumn("fdpr", "FDPR", "First deaths per round", 2),
];

/** Who plays each agent best. Every filter and the sort live in the URL. */
export default function PlayersPage() {
  const [params, setParams] = useSearchParams();
  const event = positiveInts(params.get("event"));
  const agent = params.get("agent") || null;
  const minRounds = positiveInt(params.get("min")) ?? DEFAULT_MIN_ROUNDS;

  const events = useEvents();
  const players = usePlayers(event, agent, minRounds);

  function filterUrl(key: string, value: string): URLSearchParams {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    return next;
  }
  const setFilter = (key: string, value: string) => setParams(filterUrl(key, value));

  return (
    <>
      <div className="page-title">
        <h1>Players</h1>
      </div>
      <div className="filters">
        <EventPicker
          events={events.data ?? []}
          selected={event}
          onChange={(ids) => setFilter("event", ids.join(","))}
        />
        <FilterSelect
          label="Agent"
          all="All agents"
          value={agent}
          options={players.data?.agents.map((a) => [a.agent, `${a.agent} (${a.maps})`])}
          onChange={(v) => setFilter("agent", v)}
        />
        <MinSlider
          label="Min. rounds"
          value={minRounds}
          max={1000}
          step={10}
          onChange={(n) => setFilter("min", n === DEFAULT_MIN_ROUNDS ? "" : String(n))}
        />
      </div>
      <Result query={players}>
        {({ items, hidden, min_rounds: min }) => {
          const rated = items.some((p) => p.rating != null);
          const gaps = items.some((p) => COLUMNS.some((c) => c.value(p, true) == null));
          return (
            <section className="panel analysis players-table">
              <header>
                <h2>{agent ? `Players on ${agent}` : "Players on every agent"}</h2>
              </header>
              {items.length > 0 ? (
                <>
                  <p className="note muted">
                    {agent && `Stats count only maps on ${agent}. `}
                    {gaps &&
                      `vlr.gg leaves some stats out of some events, mostly Chinese ones. “–” means it lists the stat for fewer than ${min} of the player’s rounds. `}
                    {!rated && "Nobody here has a rating, so ACS ranks them instead."}
                    <HiddenNote hidden={hidden} min={min} unit="rounds" />
                  </p>
                  <DataTable
                    label="Players"
                    rows={items}
                    columns={COLUMNS}
                    rowKey={(p) => String(p.player_id)}
                    size={(p) => p.rounds}
                    defaultSort={{ key: rated ? "rating" : "acs", desc: true }}
                  />
                </>
              ) : hidden > 0 ? (
                <p className="message">
                  Nobody here has played {min} rounds{agent && ` on ${agent}`}.{" "}
                  <Link to={`?${filterUrl("min", "1")}`}>Show all {hidden}, however few</Link>
                </p>
              ) : (
                <Empty />
              )}
            </section>
          );
        }}
      </Result>
    </>
  );
}
