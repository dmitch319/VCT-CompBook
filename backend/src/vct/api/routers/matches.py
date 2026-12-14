"""GET /matches and GET /matches/{id}: the match list and match detail pages.

Only matches the site analyses are served: in a tracked event, parsed, and not excluded
by hand (seed/match_exclusions.csv). Anything else is a 404, as if it didn't exist.
"""

from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query

from vct.api.deps import Conn
from vct.api.schemas import (
    EventRef,
    Lineup,
    MapDetail,
    MapScore,
    MapSide,
    MatchDetail,
    MatchList,
    MatchSummary,
    MatchTeam,
    PlayerLine,
    Round,
    VetoStep,
)

router = APIRouter(prefix="/matches", tags=["matches"])

_VISIBLE = """
    e.tracked
    AND m.parsed_at IS NOT NULL
    AND NOT EXISTS (SELECT 1 FROM match_exclusions x WHERE x.match_id = m.id)
"""

# The header columns shared by the list and the detail page
_HEADER = """
    m.id, m.event_id, e.name AS event_name, m.stage, m.series, m.played_at, m.best_of,
    m.patch, m.winner_team_id,
    m.team1_id, t1.name AS team1_name, t1.tag AS team1_tag, m.team1_score,
    m.team2_id, t2.name AS team2_name, t2.tag AS team2_tag, m.team2_score
    FROM matches m
    JOIN events e ON e.id = m.event_id
    LEFT JOIN teams t1 ON t1.id = m.team1_id
    LEFT JOIN teams t2 ON t2.id = m.team2_id
"""


def _team(row: dict[str, Any], n: int) -> MatchTeam | None:
    if row[f"team{n}_id"] is None:
        return None
    return MatchTeam(
        id=row[f"team{n}_id"],
        name=row[f"team{n}_name"],
        tag=row[f"team{n}_tag"],
        score=row[f"team{n}_score"],
    )


def _header(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "event": EventRef(id=row["event_id"], name=row["event_name"]),
        "stage": row["stage"],
        "series": row["series"],
        "played_at": row["played_at"],
        "best_of": row["best_of"],
        "patch": row["patch"],
        "team1": _team(row, 1),
        "team2": _team(row, 2),
        "winner_team_id": row["winner_team_id"],
    }


@router.get("", response_model=MatchList, summary="Recent matches, newest first")
def list_matches(
    conn: Conn,
    event: Annotated[int | None, Query(description="vlr.gg event ID")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> MatchList:
    params = {"event": event, "limit": limit, "offset": offset}
    where = _VISIBLE + " AND (%(event)s::integer IS NULL OR m.event_id = %(event)s)"

    count = conn.execute(
        f"SELECT count(*) AS n FROM matches m JOIN events e ON e.id = m.event_id WHERE {where}",
        params,
    ).fetchone()
    rows = conn.execute(
        f"""
        SELECT {_HEADER}
        WHERE {where}
        ORDER BY m.played_at DESC NULLS LAST, m.id DESC
        LIMIT %(limit)s OFFSET %(offset)s
        """,
        params,
    ).fetchall()

    maps: dict[int, list[MapScore]] = {r["id"]: [] for r in rows}
    if maps:
        for mp in conn.execute(
            """
            SELECT match_id, map_order, map_name, team1_rounds, team2_rounds, winner_team_id
            FROM maps WHERE match_id = ANY(%s) ORDER BY match_id, map_order
            """,
            (list(maps),),
        ):
            maps[mp["match_id"]].append(
                MapScore(
                    order=mp["map_order"],
                    map_name=mp["map_name"],
                    team1_rounds=mp["team1_rounds"],
                    team2_rounds=mp["team2_rounds"],
                    winner_team_id=mp["winner_team_id"],
                )
            )

    return MatchList(
        total=count["n"] if count else 0,
        limit=limit,
        offset=offset,
        items=[MatchSummary(**_header(r), maps=maps[r["id"]]) for r in rows],
    )


# Per-player stats over the chosen maps. One map: the stored values. Several: counts are
# summed; rates are averaged weighted by the map's rounds, over the maps that have them.
_PLAYERS = """
WITH pm AS (
    SELECT pl.*, mp.map_order, mp.team1_rounds + mp.team2_rounds AS r
    FROM map_players pl JOIN maps mp ON mp.id = pl.map_id
    WHERE mp.match_id = %(match)s
      AND (%(map)s::smallint IS NULL OR mp.map_order = %(map)s)
)
SELECT
    team_id,
    player_id,
    (array_agg(handle ORDER BY map_order DESC))[1] AS handle,
    array_agg(agent ORDER BY map_order) AS agents,
    count(*) AS maps_played,
    round(sum(rating * r) / nullif(sum(r) FILTER (WHERE rating IS NOT NULL), 0), 2)
        AS rating,
    round(sum(acs * r)::numeric / nullif(sum(r) FILTER (WHERE acs IS NOT NULL), 0))
        AS acs,
    sum(kills) AS kills,
    sum(deaths) AS deaths,
    sum(assists) AS assists,
    round(sum(kast * r) / nullif(sum(r) FILTER (WHERE kast IS NOT NULL), 0), 2) AS kast,
    round(sum(adr * r) / nullif(sum(r) FILTER (WHERE adr IS NOT NULL), 0), 1) AS adr,
    round(sum(hs_pct * r) / nullif(sum(r) FILTER (WHERE hs_pct IS NOT NULL), 0), 2)
        AS hs_pct,
    sum(first_kills) AS first_kills,
    sum(first_deaths) AS first_deaths
FROM pm
GROUP BY team_id, player_id
ORDER BY acs DESC NULLS LAST, handle
"""


@router.get(
    "/{match_id}",
    response_model=MatchDetail,
    summary="One match: score, veto, maps, and each team's players",
    responses={404: {"description": "No such match, or that map wasn't played"}},
)
def get_match(
    conn: Conn,
    match_id: int,
    map: Annotated[
        int | None,
        Query(ge=1, le=5, description="Map number in the series; omit for all maps"),
    ] = None,
) -> MatchDetail:
    row = conn.execute(f"SELECT {_HEADER} WHERE m.id = %s AND {_VISIBLE}", (match_id,)).fetchone()
    if row is None:
        raise HTTPException(404, f"Match {match_id} not found")
    team_order = [t for t in (row["team1_id"], row["team2_id"]) if t is not None]

    sides: dict[int, list[MapSide]] = {}
    for s in conn.execute(
        """
        SELECT tm.*, mp.map_order
        FROM team_maps tm JOIN maps mp ON mp.id = tm.map_id
        WHERE mp.match_id = %s
        """,
        (match_id,),
    ):
        sides.setdefault(s["map_order"], []).append(
            MapSide(
                team_id=s["team_id"],
                won=s["won"],
                agents=s["comp_key"].split(",") if s["comp_key"] else [],
                archetype=s["archetype"],
                start_side=s["start_side"],
                rounds_won=s["rounds_won"],
                rounds_won_attack=s["rounds_won_attack"],
                rounds_won_defense=s["rounds_won_defense"],
                rounds_won_ot=s["rounds_won_ot"],
            )
        )

    def team_rank(team_id: int) -> int:
        return team_order.index(team_id) if team_id in team_order else len(team_order)

    maps = [
        MapDetail(
            order=mp["map_order"],
            map_name=mp["map_name"],
            team1_rounds=mp["team1_rounds"],
            team2_rounds=mp["team2_rounds"],
            winner_team_id=mp["winner_team_id"],
            patch=mp["patch"],
            picked_by_team_id=mp["picked_by_team_id"],
            duration_seconds=mp["duration_seconds"],
            teams=sorted(sides.get(mp["map_order"], []), key=lambda s: team_rank(s.team_id)),
        )
        for mp in conn.execute(
            "SELECT * FROM maps WHERE match_id = %s ORDER BY map_order", (match_id,)
        )
    ]
    if map is not None and map not in {m.order for m in maps}:
        raise HTTPException(404, f"Map {map} was not played in match {match_id}")

    veto = [
        VetoStep(
            step=v["step_order"], team_id=v["team_id"], action=v["action"], map_name=v["map_name"]
        )
        for v in conn.execute(
            "SELECT * FROM veto_steps WHERE match_id = %s ORDER BY step_order", (match_id,)
        )
    ]

    lineups: dict[int, list[PlayerLine]] = {}
    for p in conn.execute(_PLAYERS, {"match": match_id, "map": map}):
        lineups.setdefault(p["team_id"], []).append(
            PlayerLine.model_validate({k: v for k, v in p.items() if k != "team_id"})
        )

    rounds = None
    if map is not None:
        rounds = [
            Round(**r)
            for r in conn.execute(
                """
                SELECT r.round_number, r.winner_team_id, r.winner_side, r.win_type
                FROM rounds r JOIN maps mp ON mp.id = r.map_id
                WHERE mp.match_id = %s AND mp.map_order = %s
                ORDER BY r.round_number
                """,
                (match_id, map),
            )
        ]

    return MatchDetail(
        **_header(row),
        veto=veto,
        maps=maps,
        selected_map=map,
        lineups=[
            Lineup(team_id=t, players=ps)
            for t, ps in sorted(lineups.items(), key=lambda kv: team_rank(kv[0]))
        ],
        rounds=rounds,
    )
