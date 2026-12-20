"""GET /players: who plays each agent best, at an event or of all time.

One row per vlr.gg player ID, so a player who changed handle or team is still one row.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Query

from vct.api.deps import Cache, Conn
from vct.api.routers.matches import VISIBLE
from vct.api.schemas import AgentMaps, PlayerList, PlayerRow
from vct.api.stats import PLAYER_STATS
from vct.db import Connection

router = APIRouter(prefix="/players", tags=["players"])

# Each stat shown, and the map_players column that says whether vlr.gg listed it for a map
_STAT_SOURCE = {
    "rating": "rating",
    "acs": "acs",
    "kills": "kills",
    "deaths": "kills",
    "assists": "kills",
    "kd": "kills",
    "kast": "kast",
    "adr": "adr",
    "hs_pct": "hs_pct",
    "kpr": "kills",
    "apr": "kills",
    "fkpr": "first_kills",
    "fdpr": "first_kills",
}
_SOURCES = sorted(set(_STAT_SOURCE.values()))
_SAMPLES = ", ".join(
    f"coalesce(sum(r) FILTER (WHERE {c} IS NOT NULL), 0) AS {c}_rounds" for c in _SOURCES
)

# `pm` is every player-map at the events; only `stats` is narrowed to the agent, so each
# player's top agents still show what else they play.
_PLAYERS = f"""
WITH pm AS (
    SELECT p.*, p.rounds_played AS r
    FROM player_agent_maps p
    JOIN matches m ON m.id = p.match_id
    JOIN events e ON e.id = p.event_id
    WHERE {VISIBLE} AND (%(event)s::integer[] IS NULL OR p.event_id = ANY (%(event)s))
),
stats AS (
    SELECT player_id, min(handle) AS handle, count(*) AS maps, sum(r) AS rounds,
           {PLAYER_STATS},
           {_SAMPLES}
    FROM pm
    WHERE %(agent)s::text IS NULL OR lower(agent) = lower(%(agent)s)
    GROUP BY player_id
),
picks AS (
    SELECT player_id, array_agg(agent ORDER BY n DESC, agent) AS agents,
           array_agg(n ORDER BY n DESC, agent) AS agent_maps
    FROM (SELECT player_id, agent, count(*) AS n FROM pm GROUP BY player_id, agent) a
    GROUP BY player_id
),
latest AS (
    SELECT DISTINCT ON (player_id) player_id, team_id
    FROM pm ORDER BY player_id, played_at DESC NULLS LAST, map_id DESC
)
SELECT s.*, round(s.kills::numeric / nullif(s.deaths, 0), 2) AS kd,
       round(s.kills::numeric / nullif(s.kills_rounds, 0), 2) AS kpr,
       round(s.assists::numeric / nullif(s.kills_rounds, 0), 2) AS apr,
       round(s.first_kills::numeric / nullif(s.first_kills_rounds, 0), 2) AS fkpr,
       round(s.first_deaths::numeric / nullif(s.first_kills_rounds, 0), 2) AS fdpr,
       t.name AS team, t.tag AS team_tag, picks.agents, picks.agent_maps
FROM stats s
JOIN picks USING (player_id)
JOIN latest USING (player_id)
JOIN teams t ON t.id = latest.team_id
"""


@router.get("", response_model=PlayerList, summary="Every player's stats and top agents")
def list_players(
    conn: Conn,
    cache: Cache,
    event: Annotated[
        list[int] | None, Query(description="vlr.gg event ID; repeat for several events")
    ] = None,
    agent: Annotated[
        str | None, Query(description="Count only maps on this agent, e.g. Jett")
    ] = None,
    min_rounds: Annotated[
        int, Query(ge=1, description="Hide players with fewer rounds than this")
    ] = 100,
) -> PlayerList:
    """With an `agent`, the stats and `min_rounds` count only their maps on it."""
    events = None if event is None else sorted(set(event))
    agent = agent.lower() if agent else None
    # Cached before min_rounds applies, so moving the slider doesn't query again
    key = ("players", None if events is None else tuple(events), agent)
    agents, rows = cache.get(conn, key, lambda: _players(conn, events, agent))
    shown = [_row(r, min_rounds) for r in rows if r["rounds"] >= min_rounds]
    shown.sort(key=lambda p: (-(p.rating or 0), -(p.acs or 0), -p.rounds, p.player_id))
    return PlayerList(
        min_rounds=min_rounds, hidden=len(rows) - len(shown), agents=agents, items=shown
    )


def _players(
    conn: Connection, events: list[int] | None, agent: str | None
) -> tuple[list[AgentMaps], list[dict[str, Any]]]:
    agents = conn.execute(
        f"""
        SELECT p.agent, count(*) AS maps
        FROM player_agent_maps p
        JOIN matches m ON m.id = p.match_id
        JOIN events e ON e.id = p.event_id
        WHERE {VISIBLE} AND (%(event)s::integer[] IS NULL OR p.event_id = ANY (%(event)s))
        GROUP BY p.agent
        ORDER BY p.agent
        """,
        {"event": events},
    ).fetchall()
    rows = conn.execute(_PLAYERS, {"event": events, "agent": agent}).fetchall()
    return [AgentMaps(**a) for a in agents], rows


def _row(r: dict[str, Any], min_rounds: int) -> PlayerRow:
    """Without the stats listed for too few of the player's rounds to judge them by."""
    return PlayerRow(
        player_id=r["player_id"],
        handle=r["handle"],
        team=r["team"],
        team_tag=r["team_tag"],
        agents=[
            AgentMaps(agent=a, maps=n) for a, n in zip(r["agents"], r["agent_maps"], strict=True)
        ],
        rounds=r["rounds"],
        maps=r["maps"],
        **{
            stat: r[stat] if r[f"{source}_rounds"] >= min_rounds else None
            for stat, source in _STAT_SOURCE.items()
        },
    )
