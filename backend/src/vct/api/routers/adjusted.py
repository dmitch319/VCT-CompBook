"""GET /analysis/adjusted and /analysis/strength: comps with team strength taken out, and the
strength ratings themselves. `vct-pipeline train` does the work (vct.ml) and stores the
result in comp_models, so nothing here needs the machine learning libraries.
"""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query

from vct.api.deps import Cache, Conn
from vct.api.schemas import (
    AdjustedCompList,
    AdjustedCompRow,
    CalibrationBin,
    ModelEvaluation,
    TeamRating,
    TeamRatingList,
)
from vct.api.stats import rate
from vct.db import Connection

router = APIRouter(prefix="/analysis", tags=["analysis"])


@router.get(
    "/adjusted",
    response_model=AdjustedCompList,
    summary="What each comp adds on each map, adjusted for team strength",
)
def adjusted(
    conn: Conn,
    cache: Cache,
    map: Annotated[str | None, Query(description="Map name, e.g. Ascent")] = None,
    min_maps: Annotated[int, Query(ge=1, description="Hide comps played less than this")] = 10,
) -> AdjustedCompList:
    """The model learns from every map, so there is no event or patch filter. Check
    `evaluation.verdict` before relying on it: it says whether knowing comps predicted
    held-out events any better than team strength alone."""
    model = cache.get(conn, "adjusted", lambda: _model(conn))
    rows = [r for r in model.items if map is None or r.map_name.lower() == map.lower()]
    shown = [r for r in rows if r.maps.total >= min_maps]
    return model.model_copy(
        update={
            "team_maps": sum(r.maps.total for r in rows),
            "min_maps": min_maps,
            "hidden": len(rows) - len(shown),
            "items": shown,
        }
    )


def _model(conn: Connection) -> AdjustedCompList:
    """Everything that was trained, before any filter."""
    row = conn.execute(
        """
        SELECT trained_at, payload->'comps' AS comps, payload->'evaluation' AS evaluation
        FROM comp_models ORDER BY id DESC LIMIT 1
        """
    ).fetchone()
    if row is None:
        return AdjustedCompList(
            trained_at=None, team_maps=0, min_maps=1, hidden=0, items=[], evaluation=None
        )
    return AdjustedCompList(
        trained_at=row["trained_at"],
        team_maps=0,
        min_maps=1,
        hidden=0,
        items=[AdjustedCompRow(maps=rate(c["wins"], c["total"]), **c) for c in row["comps"]],
        evaluation=_evaluation(row["evaluation"]) if row["evaluation"] else None,
    )


def _evaluation(e: dict[str, Any]) -> ModelEvaluation:
    difference = next(m["vs_elo"] for m in e["models"] if m["model"] == "comps")
    verdict: Literal["better", "unproven", "worse"] = "unproven"
    if difference["ci_high"] < 0:
        verdict = "better"
    elif difference["ci_low"] > 0:
        verdict = "worse"
    return ModelEvaluation(
        events=e["events"],
        maps=e["maps"],
        since=e["since"],
        verdict=verdict,
        models=e["models"],
        calibration=[
            CalibrationBin(predicted=b["predicted"], actual=rate(b["wins"], b["total"]))
            for b in e["calibration"]
        ],
    )


@router.get("/strength", response_model=TeamRatingList, summary="Teams ranked by Elo rating")
def strength(conn: Conn, cache: Cache) -> TeamRatingList:
    return cache.get(conn, "strength", lambda: _strength(conn))


def _strength(conn: Connection) -> TeamRatingList:
    rows = conn.execute(
        """
        SELECT t.id AS team_id, t.name, t.tag, r.elo, r.maps, r.last_played_at
        FROM (SELECT payload FROM comp_models ORDER BY id DESC LIMIT 1) model
        CROSS JOIN LATERAL jsonb_to_recordset(payload->'ratings')
            AS r (team_id integer, elo integer, maps integer, last_played_at timestamptz)
        JOIN teams t ON t.id = r.team_id
        ORDER BY r.elo DESC, t.name
        """
    ).fetchall()
    return TeamRatingList(items=[TeamRating(**r) for r in rows])
