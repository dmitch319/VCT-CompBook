import type { CSSProperties } from "react";
import { Link, useSearchParams } from "react-router-dom";

import {
  type AgentRow,
  type AnalysisFilters,
  type ArchetypeRow,
  type CompGroup,
  type CompRow,
  type Role,
  type RoleCountRow,
  type SideRow,
  type TeamRow,
  useAgents,
  useAnalysisOptions,
  useArchetypes,
  useComps,
  useEvents,
  useSides,
  useTeamsOn,
} from "../api";
import {
  Empty,
  EndsToggle,
  FilterSelect,
  HiddenNote,
  OpenRowButton,
  ParamToggle,
  Result,
} from "../components/AnalysisControls";
import { type Column, DataTable } from "../components/DataTable";
import { noMirrorsColumn, sideColumns, winColumns } from "../components/rateColumns";
import { EventPicker } from "../components/EventPicker";
import { positiveInt, positiveInts, stat } from "../format";

const VIEWS = [
  ["comps", "Comps"],
  ["archetypes", "Archetypes"],
  ["agents", "Agents"],
  ["sides", "Attack vs defense"],
] as const;
type View = (typeof VIEWS)[number][0];

const DEFAULT_MIN_MAPS = 10;
const MIN_MAPS = [1, 3, 5, 10, 20, 50];
const ROLES: Role[] = ["Duelist", "Initiator", "Controller", "Sentinel"];
const BEST_FIRST = { key: "win", desc: true };

interface ViewProps {
  filters: AnalysisFilters;
  minMaps: number;
}

/** What wins and what fails. Every filter, sort and opened row lives in the URL. */
export default function AnalysisPage() {
  const [params, setParams] = useSearchParams();
  const view: View = VIEWS.find(([v]) => v === params.get("view"))?.[0] ?? "comps";
  const filters: AnalysisFilters = {
    map: params.get("map") || null,
    event: positiveInts(params.get("event")),
    patch: params.get("patch") || null,
  };
  const minMaps = positiveInt(params.get("min")) ?? DEFAULT_MIN_MAPS;

  const events = useEvents();
  const options = useAnalysisOptions();

  function setFilter(key: string, value: string) {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    next.delete("open"); // the opened row may be gone
    setParams(next);
  }

  /** Another view with the same filters; sorts and opened rows belong to one view. */
  function viewLink(v: View): string {
    const next = new URLSearchParams();
    for (const key of ["map", "event", "patch", "min"]) {
      const value = params.get(key);
      if (value) next.set(key, value);
    }
    if (v !== "comps") next.set("view", v);
    return `?${next}`;
  }

  return (
    <>
      <div className="page-title">
        <h1>Analysis</h1>
      </div>
      <div className="filters">
        <FilterSelect
          label="Map"
          all="All maps"
          value={filters.map}
          options={options.data?.maps.map((m) => [m.name, `${m.name} (${m.maps})`])}
          onChange={(v) => setFilter("map", v)}
        />
        <EventPicker
          events={events.data ?? []}
          selected={filters.event}
          onChange={(ids) => setFilter("event", ids.join(","))}
        />
        <FilterSelect
          label="Patch"
          all="All patches"
          value={filters.patch}
          options={options.data?.patches.map((p) => [p.patch, `${p.patch} (${p.maps})`])}
          onChange={(v) => setFilter("patch", v)}
        />
        {view !== "sides" && (
          <FilterSelect
            label="Min. maps"
            value={minMaps}
            options={MIN_MAPS.map((n) => [String(n), String(n)])}
            onChange={(v) => setFilter("min", v === String(DEFAULT_MIN_MAPS) ? "" : v)}
          />
        )}
      </div>
      {filters.patch && !!options.data?.maps_without_patch && (
        <p className="note muted">
          {options.data.maps_without_patch} maps have no patch listed on vlr.gg, so a patch filter
          leaves them out.
        </p>
      )}
      <nav className="map-tabs" aria-label="Analysis views">
        {VIEWS.map(([v, label]) => (
          <Link
            key={v}
            to={viewLink(v)}
            className={v === view ? "active" : ""}
            aria-current={v === view ? "page" : undefined}
          >
            {label}
          </Link>
        ))}
      </nav>
      {view === "comps" && <Comps filters={filters} minMaps={minMaps} />}
      {view === "archetypes" && <Archetypes filters={filters} minMaps={minMaps} />}
      {view === "agents" && <Agents filters={filters} minMaps={minMaps} />}
      {view === "sides" && <Sides filters={filters} />}
    </>
  );
}

const MIRROR_TITLE =
  "Win rate without the maps where both teams ran it, which always add one win and one loss (maps left)";

const teamsColumn: Column<{ teams: number }> = {
  key: "teams",
  label: "Teams",
  title: "Teams that played it",
  value: (r) => r.teams,
  render: (r) => r.teams,
};

// ------------------------------------------------------------------------------- comps

const compKey = (c: CompRow) => `${c.map_name}:${c.agents.join(",")}`;

const COMP_COLUMNS: Column<CompRow>[] = [
  {
    key: "comp",
    label: "Comp",
    value: (r) => r.agents.join(),
    render: (r) => (
      <OpenRowButton rowKey={compKey(r)} name={`${r.agents.join(", ")} on ${r.map_name}`}>
        <span className="comp-agents">
          {r.agents.map((a) => (
            <span key={a} className="agent">
              {a}
            </span>
          ))}
        </span>
      </OpenRowButton>
    ),
    className: "what",
    text: true,
  },
  {
    key: "map",
    label: "Map",
    value: (r) => r.map_name,
    render: (r) => r.map_name,
    className: "text",
    text: true,
  },
  ...winColumns<CompRow>(),
  noMirrorsColumn<CompRow>(MIRROR_TITLE),
  ...sideColumns<CompRow>(),
  teamsColumn,
];

function Comps({ filters, minMaps }: ViewProps) {
  const comps = useComps(filters, minMaps);
  const [params] = useSearchParams();
  return (
    <Result query={comps}>
      {(data) => (
        <section className="panel analysis">
          <header>
            <h2>Comps by win rate{filters.map ? ` on ${filters.map}` : ", per map"}</h2>
            <EndsToggle />
          </header>
          {data.items.length === 0 ? (
            <Empty hidden={data.hidden} minMaps={data.min_maps} />
          ) : (
            <>
              <p className="note muted">
                Open a comp to see the teams that played it.
                <HiddenNote hidden={data.hidden} minMaps={data.min_maps} />
              </p>
              <DataTable
                label="Comps"
                rows={data.items}
                // With a map chosen, every row would say the same one
                columns={filters.map ? COMP_COLUMNS.filter((c) => c.key !== "map") : COMP_COLUMNS}
                rowKey={compKey}
                size={(r) => r.maps.total}
                defaultSort={BEST_FIRST}
                openKey={params.get("open")}
                detail={(r) => (
                  <Teams
                    group={{ comp: r.agents.join(",") }}
                    filters={{ ...filters, map: r.map_name }}
                  />
                )}
              />
            </>
          )}
        </section>
      )}
    </Result>
  );
}

const TEAM_COLUMNS: Column<TeamRow>[] = [
  {
    key: "team",
    label: "Team",
    value: (r) => r.name,
    render: (r) => r.name,
    className: "text",
    text: true,
  },
  ...winColumns<TeamRow>(),
  noMirrorsColumn<TeamRow>(MIRROR_TITLE),
  ...sideColumns<TeamRow>(),
];

/** Every team's record with one comp, archetype or role count. */
function Teams({ group, filters }: { group: CompGroup; filters: AnalysisFilters }) {
  const teams = useTeamsOn(group, filters);
  return (
    <Result query={teams}>
      {(data) => (
        <DataTable
          label="Teams"
          rows={data.items}
          columns={TEAM_COLUMNS}
          rowKey={(r) => String(r.team_id)}
          size={(r) => r.maps.total}
          // By what is proven, so a 1–0 team doesn't come out best
          defaultSort={{ key: "range", desc: true }}
          param="tsort"
        />
      )}
    </Result>
  );
}

// -------------------------------------------------------------------------- archetypes

const COUNT_WORDS = ["No", "Single", "Double", "Triple", "Quadruple", "Quintuple"];
const countName = (r: RoleCountRow) => `${COUNT_WORDS[r.count]} ${r.role.toLowerCase()}`;
const countKey = (r: RoleCountRow) => `${r.role}:${r.count}`;
const archetypeName = (r: ArchetypeRow) => r.archetype;

function groupColumns<T extends ArchetypeRow | RoleCountRow>(
  label: string,
  title: string,
  key: (r: T) => string,
  name: (r: T) => string,
): Column<T>[] {
  return [
    {
      key: "name",
      label,
      title,
      value: name,
      render: (r) => (
        <OpenRowButton rowKey={key(r)} name={name(r)}>
          <b>{name(r)}</b>
        </OpenRowButton>
      ),
      className: "what",
      text: true,
    },
    ...winColumns<T>(),
    noMirrorsColumn<T>(MIRROR_TITLE),
    ...sideColumns<T>(),
    teamsColumn,
  ];
}

const COUNT_COLUMNS = groupColumns<RoleCountRow>(
  "Setup",
  "How many agents of one role",
  countKey,
  countName,
);
const ARCHETYPE_COLUMNS = groupColumns<ArchetypeRow>(
  "Archetype",
  "Duelists-Initiators-Controllers-Sentinels",
  archetypeName,
  archetypeName,
);

function Archetypes({ filters, minMaps }: ViewProps) {
  const archetypes = useArchetypes(filters);
  const [params] = useSearchParams();
  const role = ROLES.find((r) => r === params.get("role"));
  const open = params.get("open");

  return (
    <Result query={archetypes}>
      {(data) => {
        const inRole = data.role_counts.filter((r) => !role || r.role === role);
        const counts = inRole.filter((r) => r.maps.total >= minMaps);
        const exact = data.archetypes.filter((r) => r.maps.total >= minMaps);
        return (
          <>
            <section className="panel analysis">
              <header>
                <h2>Single vs double</h2>
                <EndsToggle />
              </header>
              <ParamToggle
                param="role"
                label="Role"
                choices={[["", "All roles"], ...ROLES.map((r): [string, string] => [r, `${r}s`])]}
              />
              {counts.length === 0 ? (
                <Empty hidden={inRole.length} minMaps={minMaps} />
              ) : (
                <>
                  <p className="note muted">
                    When both teams run the same setup, one wins and one loses. That pulls common
                    setups towards 50%, so “No mirrors” leaves those maps out.
                    <HiddenNote hidden={inRole.length - counts.length} minMaps={minMaps} />
                  </p>
                  <DataTable
                    label="Role counts"
                    rows={counts}
                    columns={COUNT_COLUMNS}
                    rowKey={countKey}
                    size={(r) => r.maps.total}
                    defaultSort={BEST_FIRST}
                    openKey={open}
                    detail={(r) => (
                      <Teams group={{ role: r.role, count: r.count }} filters={filters} />
                    )}
                  />
                </>
              )}
            </section>
            <section className="panel analysis">
              <header>
                <h2>Exact archetypes</h2>
              </header>
              {exact.length === 0 ? (
                <Empty hidden={data.archetypes.length} minMaps={minMaps} />
              ) : (
                <>
                  <p className="note muted">
                    D duelists, I initiators, C controllers, S sentinels.
                    <HiddenNote hidden={data.archetypes.length - exact.length} minMaps={minMaps} />
                  </p>
                  <DataTable
                    label="Archetypes"
                    rows={exact}
                    columns={ARCHETYPE_COLUMNS}
                    rowKey={archetypeName}
                    size={(r) => r.maps.total}
                    defaultSort={BEST_FIRST}
                    openKey={open}
                    detail={(r) => <Teams group={{ archetype: r.archetype }} filters={filters} />}
                  />
                </>
              )}
            </section>
          </>
        );
      }}
    </Result>
  );
}

// ------------------------------------------------------------------------------ agents

const agentColumn: Column<AgentRow> = {
  key: "agent",
  label: "Agent",
  value: (r) => r.agent,
  render: (r) => <b>{r.agent}</b>,
  className: "what",
  text: true,
};

const pickColumn: Column<AgentRow> = {
  key: "pick",
  label: "Pick rate",
  title: "Teams that picked the agent, out of every team on every map",
  value: (r) => r.pick_rate,
  render: (r) => <b>{stat(r.pick_rate, 1, "%")}</b>,
};

const AGENT_WIN_COLUMNS: Column<AgentRow>[] = [
  agentColumn,
  {
    key: "role",
    label: "Role",
    value: (r) => r.role,
    render: (r) => r.role ?? "–",
    className: "text",
    text: true,
  },
  pickColumn,
  ...winColumns<AgentRow>(),
  noMirrorsColumn<AgentRow>(
    "Win rate without the maps where both teams had the agent (maps left)",
  ),
];

function PickCell({ pct }: { pct: number }) {
  return (
    <span
      className={pct ? "heat" : "heat muted"}
      style={{ "--heat": `${pct * 0.45}%` } as CSSProperties}
    >
      {stat(pct, 0, "%")}
    </span>
  );
}

function Agents({ filters, minMaps }: ViewProps) {
  const [params] = useSearchParams();
  const breakdown = params.get("by") === "patch" ? "patch" : "map";
  const agents = useAgents(filters, breakdown);

  return (
    <Result query={agents}>
      {(data) => {
        const rows = data.items.filter((r) => r.picks >= minMaps);
        if (rows.length === 0) {
          return (
            <section className="panel analysis">
              <Empty hidden={data.items.length} minMaps={minMaps} />
            </section>
          );
        }
        const cells = data.columns.map(
          (c, i): Column<AgentRow> => ({
            key: c.key,
            label: (
              <>
                {c.key} <small>{c.team_maps}</small>
              </>
            ),
            title: `Pick rate on ${c.key}, out of ${c.team_maps}`,
            value: (r) => r.cells[i] ?? null,
            render: (r) => <PickCell pct={r.cells[i] ?? 0} />,
            className: "heat-cell",
          }),
        );
        return (
          <>
            <section className="panel analysis">
              <header>
                <h2>Agent pick rates by {data.breakdown}</h2>
                <ParamToggle
                  param="by"
                  label="Split by"
                  choices={[
                    ["map", "By map"],
                    ["patch", "By patch"],
                  ]}
                />
              </header>
              <p className="note muted">
                The small number is the sample: one per team per map played. Maps from before an
                agent’s release still count in its overall pick rate.
                <HiddenNote hidden={data.items.length - rows.length} minMaps={minMaps} />
              </p>
              <DataTable
                label="Pick rates"
                rows={rows}
                columns={[agentColumn, pickColumn, ...cells]}
                rowKey={(r) => r.agent}
                size={(r) => r.picks}
                defaultSort={{ key: "pick", desc: true }}
                param="psort"
              />
            </section>
            <section className="panel analysis">
              <header>
                <h2>Agent win rates</h2>
                <EndsToggle />
              </header>
              <DataTable
                label="Agent win rates"
                rows={rows}
                columns={AGENT_WIN_COLUMNS}
                rowKey={(r) => r.agent}
                size={(r) => r.picks}
                defaultSort={BEST_FIRST}
              />
            </section>
          </>
        );
      }}
    </Result>
  );
}

// ------------------------------------------------------------------------------- sides

const defensePct = (r: SideRow) => (r.attack.pct == null ? null : 100 - r.attack.pct);

const SIDE_COLUMNS: Column<SideRow>[] = [
  {
    key: "map",
    label: "Map",
    value: (r) => r.map_name,
    render: (r) => <b>{r.map_name}</b>,
    className: "what",
    text: true,
  },
  {
    key: "win",
    label: "Attack",
    title: "Rounds won by the attacking team",
    value: (r) => r.attack.pct,
    render: (r) => stat(r.attack.pct, 1, "%"),
  },
  {
    key: "uneven",
    label: (
      <>
        <span className="key atk-key" /> Attack <span className="key def-key" /> Defense
      </>
    ),
    title: "Share of rounds won by each side. Sorts by how far from even.",
    value: (r) => (r.attack.pct == null ? null : Math.abs(r.attack.pct - 50)),
    render: (r) => (
      <span
        className="split"
        title={`Attack won ${r.attack.wins} of ${r.attack.total} rounds, defense ${r.attack.total - r.attack.wins}`}
      >
        <span className="split-atk" style={{ width: `${r.attack.pct ?? 0}%` }} />
        <span className="split-def" />
      </span>
    ),
    className: "split-cell",
  },
  {
    key: "def",
    label: "Defense",
    title: "Rounds won by the defending team",
    value: defensePct,
    render: (r) => stat(defensePct(r), 1, "%"),
  },
  {
    key: "range",
    label: "Attack 95% range",
    title: "Where the true attack rate plausibly lies",
    value: (r, desc) => (desc ? r.attack.ci_low : r.attack.ci_high),
    render: (r) => `${stat(r.attack.ci_low, 1)}–${stat(r.attack.ci_high, 1, "%")}`,
  },
  {
    key: "rounds",
    label: "Rounds",
    title: "Sample size, overtime included",
    value: (r) => r.attack.total,
    render: (r) => r.attack.total,
  },
  { key: "maps", label: "Maps", value: (r) => r.maps, render: (r) => r.maps },
];

function Sides({ filters }: { filters: AnalysisFilters }) {
  const sides = useSides(filters);
  return (
    <Result query={sides}>
      {({ items, overall }) => (
        <section className="panel analysis">
          <header>
            <h2>Attack vs defense rounds</h2>
            <EndsToggle best="Attack-sided first" worst="Defense-sided first" />
          </header>
          {items.length === 0 ? (
            <Empty />
          ) : (
            <DataTable
              label="Round balance"
              rows={items}
              columns={SIDE_COLUMNS}
              rowKey={(r) => r.map_name}
              size={(r) => r.attack.total}
              defaultSort={BEST_FIRST}
              footer={
                overall &&
                items.length > 1 && (
                  <tr>
                    {SIDE_COLUMNS.map((c) => (
                      <td key={c.key} className={c.className}>
                        {c.render(overall)}
                      </td>
                    ))}
                  </tr>
                )
              }
            />
          )}
        </section>
      )}
    </Result>
  );
}
