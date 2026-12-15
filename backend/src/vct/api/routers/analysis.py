"""GET /analysis/*: what wins. Comps, archetypes, the teams behind them, agent pick rates
and attack/defense balance, each filtered by map, event and patch (none = all time).

The unit is the team-map: one team on one map. Only complete comps count (five agents
whose roles are known), from the same matches the rest of the site shows.
"""

from collections.abc import Hashable
from dataclasses import dataclass
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from vct.api.deps import Cache, Conn
from vct.api.routers.matches import VISIBLE
from vct.api.schemas import (
    AgentColumn,
    AgentList,
    AgentRow,
    AnalysisOptions,
    ArchetypeList,
    ArchetypeRow,
    CompList,
    CompRow,
    MapOption,
    PatchOption,
    Rate,
    Role,
    RoleCountRow,
    SideList,
    SideRow,
    TeamList,
    TeamRow,
)
from vct.api.stats import rate
from vct.db import Connection

router = APIRouter(prefix="/analysis", tags=["analysis"])

# The patch of maps vlr.gg lists no patch for, as a filter value and a column
NO_PATCH = "none"


@dataclass
class Filters:
    map: Annotated[str | None, Query(description="Map name, e.g. Ascent")] = None
    event: Annotated[
        list[int] | None, Query(description="vlr.gg event ID; repeat for several events")
    ] = None
    patch: Annotated[
        str | None,
        Query(description="Game patch, e.g. 12.04, or 'none' for maps with no patch listed"),
    ] = None

    def params(self, **extra: Any) -> dict[str, Any]:
        return {"map": self.map, "event": self.event, "patch": self.patch, **extra}

    def key(self) -> tuple[Hashable, ...]:
        """For the cache: the same for filters that select the same maps."""
        events = None if self.event is None else tuple(sorted(set(self.event)))
        return (self.map and self.map.lower(), events, self.patch)


FilterParams = Annotated[Filters, Depends()]

# For a query with maps as mp, matches as m and events as e
_WHERE = f"""
    {VISIBLE}
    AND (%(map)s::text IS NULL OR lower(mp.map_name) = lower(%(map)s))
    AND (%(event)s::integer[] IS NULL OR m.event_id = ANY (%(event)s))
    AND (%(patch)s::text IS NULL OR coalesce(mp.patch, '{NO_PATCH}') = %(patch)s)
"""

# One row per team-map in scope, next to the opponent's comp. A side's rounds are the ones
# this team won on it plus the ones the opponent won on the other.
_TEAM_MAPS = f"""
WITH tm AS (
    SELECT c.map_id, c.team_id, c.map_name, coalesce(c.patch, '{NO_PATCH}') AS patch, c.won,
           c.comp_key, c.archetype, o.comp_key AS opp_comp_key, o.archetype AS opp_archetype,
           c.rounds_won_attack AS atk_won, c.rounds_won_attack + o.rounds_won_defense AS atk,
           c.rounds_won_defense AS def_won, c.rounds_won_defense + o.rounds_won_attack AS def
    FROM team_map_comps c
    JOIN team_maps o ON o.map_id = c.map_id AND o.team_id <> c.team_id
    JOIN maps mp ON mp.id = c.map_id
    JOIN matches m ON m.id = c.match_id
    JOIN events e ON e.id = c.event_id
    WHERE {_WHERE}
      AND cardinality(string_to_array(c.comp_key, ',')) = 5
      AND c.archetype NOT LIKE '%%?%%'
)
"""

# Needs a boolean `mirror`: whether the opponent was in the same group
_RECORD = """
    count(*) AS maps,
    count(*) FILTER (WHERE won) AS wins,
    count(*) FILTER (WHERE NOT mirror) AS vs_maps,
    count(*) FILTER (WHERE won AND NOT mirror) AS vs_wins,
    sum(atk) AS atk, sum(atk_won) FILTER (WHERE atk IS NOT NULL) AS atk_won,
    sum(def) AS def, sum(def_won) FILTER (WHERE def IS NOT NULL) AS def_won
"""

# '1D-2I-1C-1S' -> the count before the role's letter
_ROLE_COUNT = "substring({column} FROM '([0-9])' || left(role, 1))::integer"


def _record(row: dict[str, Any]) -> dict[str, Rate]:
    return {
        "maps": rate(row["wins"], row["maps"]),
        "vs_others": rate(row["vs_wins"], row["vs_maps"]),
        "attack": rate(row["atk_won"], row["atk"]),
        "defense": rate(row["def_won"], row["def"]),
    }


@router.get("/options", response_model=AnalysisOptions, summary="Maps and patches to filter by")
def options(conn: Conn, cache: Cache) -> AnalysisOptions:
    return cache.get(conn, "options", lambda: _options(conn))


def _options(conn: Connection) -> AnalysisOptions:
    rows = conn.execute(
        f"""
        SELECT mp.map_name, mp.patch, count(*) AS n
        FROM maps mp JOIN matches m ON m.id = mp.match_id JOIN events e ON e.id = m.event_id
        WHERE {VISIBLE}
        GROUP BY mp.map_name, mp.patch
        """
    ).fetchall()
    maps: dict[str, int] = {}
    patches: dict[str | None, int] = {}
    for r in rows:
        maps[r["map_name"]] = maps.get(r["map_name"], 0) + r["n"]
        patches[r["patch"]] = patches.get(r["patch"], 0) + r["n"]
    without_patch = patches.pop(None, 0)
    return AnalysisOptions(
        maps=[MapOption(name=k, maps=n) for k, n in sorted(maps.items())],
        patches=[
            PatchOption(patch=k, maps=patches[k])
            for k in sorted((p for p in patches if p), key=_patch_order, reverse=True)
        ],
        maps_without_patch=without_patch,
    )


def _patch_order(patch: str) -> list[int]:
    """Patches are dotted numbers (pipeline.parse.find_patch); 12.04 comes after 9.11."""
    if patch == NO_PATCH:
        return []  # before every real patch
    return [int(n) for n in patch.split(".")]


@router.get("/comps", response_model=CompList, summary="Win rate of each comp on each map")
def comps(
    conn: Conn,
    cache: Cache,
    filters: FilterParams,
    min_maps: Annotated[int, Query(ge=1, description="Hide comps played less than this")] = 10,
) -> CompList:
    """A comp is ranked per map, so with no `map` the same five agents can have several rows."""
    # Cached before min_maps applies, so moving the slider doesn't query again
    rows = cache.get(conn, ("comps", *filters.key()), lambda: _comp_rows(conn, filters))
    shown = [r for r in rows if r.maps.total >= min_maps]
    return CompList(
        team_maps=sum(r.maps.total for r in rows),
        min_maps=min_maps,
        hidden=len(rows) - len(shown),
        items=shown,
    )


def _comp_rows(conn: Connection, filters: Filters) -> list[CompRow]:
    rows = conn.execute(
        f"""
        {_TEAM_MAPS}
        SELECT map_name, comp_key, min(archetype) AS archetype,
               count(DISTINCT team_id) AS teams, {_RECORD}
        FROM (SELECT *, opp_comp_key IS NOT DISTINCT FROM comp_key AS mirror FROM tm) tm
        GROUP BY map_name, comp_key
        ORDER BY count(*) FILTER (WHERE won)::numeric / count(*) DESC, count(*) DESC,
                 map_name, comp_key
        """,
        filters.params(),
    ).fetchall()
    return [
        CompRow(
            map_name=r["map_name"],
            agents=r["comp_key"].split(","),
            archetype=r["archetype"],
            teams=r["teams"],
            **_record(r),
        )
        for r in rows
    ]


@router.get(
    "/archetypes",
    response_model=ArchetypeList,
    summary="Win rate by archetype, and by number of duelists, controllers and so on",
)
def archetypes(conn: Conn, cache: Cache, filters: FilterParams) -> ArchetypeList:
    """`role_counts` compares single with double controller, duelist, etc.; `archetypes` has
    the exact role split. Mirrors pull a common group towards 50%: see `vs_others`."""
    return cache.get(conn, ("archetypes", *filters.key()), lambda: _archetypes(conn, filters))


def _archetypes(conn: Connection, filters: Filters) -> ArchetypeList:
    params = filters.params()
    by_archetype = conn.execute(
        f"""
        {_TEAM_MAPS}
        SELECT archetype, count(DISTINCT team_id) AS teams, {_RECORD}
        FROM (SELECT *, opp_archetype IS NOT DISTINCT FROM archetype AS mirror FROM tm) tm
        GROUP BY archetype
        ORDER BY count(*) FILTER (WHERE won)::numeric / count(*) DESC, count(*) DESC, archetype
        """,
        params,
    ).fetchall()
    own, opp = (_ROLE_COUNT.format(column=c) for c in ("archetype", "opp_archetype"))
    by_role = conn.execute(
        f"""
        {_TEAM_MAPS}
        SELECT role, n, count(DISTINCT team_id) AS teams, {_RECORD}
        FROM (
            SELECT tm.*, role, position, {own} AS n, {opp} IS NOT DISTINCT FROM {own} AS mirror
            FROM tm CROSS JOIN unnest(ARRAY['Duelist', 'Initiator', 'Controller', 'Sentinel'])
                WITH ORDINALITY AS roles (role, position)
        ) tm
        GROUP BY role, position, n
        ORDER BY position, n
        """,
        params,
    ).fetchall()
    return ArchetypeList(
        team_maps=sum(r["maps"] for r in by_archetype),
        role_counts=[
            RoleCountRow(role=r["role"], count=r["n"], teams=r["teams"], **_record(r))
            for r in by_role
        ],
        archetypes=[
            ArchetypeRow(archetype=r["archetype"], teams=r["teams"], **_record(r))
            for r in by_archetype
        ],
    )


@router.get(
    "/teams",
    response_model=TeamList,
    summary="Each team's record with a comp, an archetype or a role count",
)
def teams(
    conn: Conn,
    cache: Cache,
    filters: FilterParams,
    comp: Annotated[
        str | None, Query(description="Five agents, comma-separated, in any order")
    ] = None,
    archetype: Annotated[str | None, Query(description="e.g. 1D-2I-1C-1S")] = None,
    role: Annotated[Role | None, Query(description="With `count`, e.g. Controller")] = None,
    count: Annotated[int | None, Query(ge=0, le=5, description="Agents of `role`")] = None,
) -> TeamList:
    """Give exactly one of `comp`, `archetype`, or `role` with `count`."""
    if (role is None) != (count is None):
        raise HTTPException(422, "role and count go together")
    if sum(x is not None for x in (comp, archetype, role)) != 1:
        raise HTTPException(422, "Give exactly one of comp, archetype, or role with count")

    agents: list[str] | None = None
    if comp is not None:
        agents = sorted({a.strip().lower() for a in comp.split(",") if a.strip()})
        if len(agents) != 5:
            raise HTTPException(422, "comp needs five different agents, separated by commas")
        group = "string_to_array(lower({c}comp_key), ',') @> %(comp)s::text[]"
    elif archetype is not None:
        group = "{c}archetype = %(archetype)s"
    else:
        group = "substring({c}archetype FROM '([0-9])' || left(%(role)s, 1))::integer = %(count)s"

    params = filters.params(comp=agents, archetype=archetype, role=role, count=count)
    key = ("teams", *filters.key(), tuple(agents or ()), archetype, role, count)
    return cache.get(conn, key, lambda: _teams(conn, group, params))


def _teams(conn: Connection, group: str, params: dict[str, Any]) -> TeamList:
    """`group` is the SQL test for the comps wanted, with {c} before the column name."""
    rows = conn.execute(
        f"""
        {_TEAM_MAPS}
        SELECT t.id, t.name, t.tag, {_RECORD}
        FROM (
            SELECT *, coalesce({group.format(c="opp_")}, false) AS mirror
            FROM tm WHERE {group.format(c="")}
        ) tm
        JOIN teams t ON t.id = tm.team_id
        GROUP BY t.id
        """,
        params,
    ).fetchall()
    items = [TeamRow(team_id=r["id"], name=r["name"], tag=r["tag"], **_record(r)) for r in rows]
    items.sort(key=lambda t: (-(t.maps.ci_low or 0), -t.maps.total, t.name))
    return TeamList(items=items)


@router.get("/agents", response_model=AgentList, summary="Agent pick rates by map or patch")
def agents(
    conn: Conn,
    cache: Cache,
    filters: FilterParams,
    breakdown: Annotated[
        Literal["map", "patch"], Query(description="What `columns` and `cells` split by")
    ] = "map",
) -> AgentList:
    """Every map is in one column: those with no patch listed are in the 'none' patch."""
    key = ("agents", *filters.key(), breakdown)
    return cache.get(conn, key, lambda: _agents(conn, filters, breakdown))


def _agents(conn: Connection, filters: Filters, breakdown: Literal["map", "patch"]) -> AgentList:
    params = filters.params()
    key = {"map": "map_name", "patch": "patch"}[breakdown]
    columns = {
        r["key"]: r["n"]
        for r in conn.execute(
            f"{_TEAM_MAPS} SELECT {key} AS key, count(*) AS n FROM tm GROUP BY 1",
            params,
        )
    }
    order = sorted(columns) if breakdown == "map" else sorted(columns, key=_patch_order)[::-1]
    total = sum(columns.values())

    rows = conn.execute(
        f"""
        {_TEAM_MAPS}
        SELECT pl.agent, min(a.role) AS role, {key} AS key, count(*) AS maps,
               count(*) FILTER (WHERE won) AS wins,
               count(*) FILTER (WHERE NOT mirror) AS vs_maps,
               count(*) FILTER (WHERE won AND NOT mirror) AS vs_wins
        FROM tm
        JOIN map_players pl USING (map_id, team_id)
        CROSS JOIN LATERAL (
            SELECT coalesce(pl.agent = ANY (string_to_array(opp_comp_key, ',')), false)
        ) AS x (mirror)
        LEFT JOIN agents a ON lower(a.name) = lower(pl.agent)
        GROUP BY pl.agent, {key}
        """,
        params,
    ).fetchall()

    by_agent: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        by_agent.setdefault(r["agent"], []).append(r)
    items = []
    for agent, parts in by_agent.items():
        picks = {p["key"]: p["maps"] for p in parts}
        n = sum(picks.values())
        items.append(
            AgentRow(
                agent=agent,
                role=parts[0]["role"],
                picked=rate(n, total),
                maps=rate(sum(p["wins"] for p in parts), n),
                vs_others=rate(sum(p["vs_wins"] for p in parts), sum(p["vs_maps"] for p in parts)),
                cells=[rate(picks.get(c, 0), columns[c]) for c in order],
            )
        )
    items.sort(key=lambda a: (-a.picked.wins, a.agent))
    return AgentList(
        team_maps=total,
        breakdown=breakdown,
        columns=[AgentColumn(key=c, team_maps=columns[c]) for c in order],
        items=items,
    )


@router.get("/sides", response_model=SideList, summary="Attack vs defense rounds on each map")
def sides(conn: Conn, cache: Cache, filters: FilterParams) -> SideList:
    """Every round with a known winning side, overtime included."""
    return cache.get(conn, ("sides", *filters.key()), lambda: _sides(conn, filters))


def _sides(conn: Connection, filters: Filters) -> SideList:
    rows = conn.execute(
        f"""
        SELECT mp.map_name, count(DISTINCT mp.id) AS maps, count(*) AS rounds,
               count(*) FILTER (WHERE r.winner_side = 'attack') AS attack
        FROM rounds r
        JOIN maps mp ON mp.id = r.map_id
        JOIN matches m ON m.id = mp.match_id
        JOIN events e ON e.id = m.event_id
        WHERE {_WHERE} AND r.winner_side IS NOT NULL
        GROUP BY mp.map_name
        ORDER BY count(*) FILTER (WHERE r.winner_side = 'attack')::numeric / count(*) DESC,
                 mp.map_name
        """,
        filters.params(),
    ).fetchall()

    def row(name: str, parts: list[dict[str, Any]]) -> SideRow:
        return SideRow(
            map_name=name,
            maps=sum(p["maps"] for p in parts),
            attack=rate(sum(p["attack"] for p in parts), sum(p["rounds"] for p in parts)),
        )

    return SideList(
        overall=row("All maps", rows) if rows else None,
        items=[row(r["map_name"], [r]) for r in rows],
    )
