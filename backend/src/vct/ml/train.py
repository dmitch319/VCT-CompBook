"""`vct-pipeline train`: fit on every stored map and replace the model the API serves."""

from datetime import timedelta
from typing import Any

from psycopg.types.json import Jsonb

from vct.db import Connection
from vct.ml.data import PlayedMap, fingerprint, load_maps
from vct.ml.elo import rate_teams
from vct.ml.model import Dataset, comp_values, evaluate
from vct.pipeline.runs import Run

# Raise it when a change to vct.ml should replace the stored model on the next run
VERSION = 1

# Teams that haven't played for this long before the newest map aren't ranked
ACTIVE = timedelta(days=365)


def train(conn: Connection, force: bool = False) -> dict[str, Any] | None:
    """The new model's payload, or None if there was nothing new to train on."""
    trained_on = f"v{VERSION}: {fingerprint(conn)}"
    current = conn.execute(
        "SELECT 1 FROM comp_models WHERE trained_on = %s", (trained_on,)
    ).fetchone()
    if current is not None and not force:
        return None
    maps = load_maps(conn)
    if len({m.team1_won for m in maps if m.full_comps}) < 2:
        return None  # nothing to tell wins from losses by yet

    run = Run(conn, "train")  # finishing it also clears the API's cache
    try:
        data = Dataset.build(maps)
        comps, coefficients = comp_values(data)
        payload = {
            "maps": len(data.maps),
            "comps": comps,
            "ratings": rankings(maps),
            "evaluation": evaluate(data),
            "coefficients": coefficients,
        }
        with conn.transaction():
            conn.execute("DELETE FROM comp_models")
            conn.execute(
                "INSERT INTO comp_models (trained_on, payload) VALUES (%s, %s)",
                (trained_on, Jsonb(payload)),
            )
    except Exception as exc:
        run.finish(exc)
        raise
    run.finish()
    return payload


def rankings(maps: list[PlayedMap]) -> list[dict[str, Any]]:
    """Teams by rating, strongest first."""
    _, ratings = rate_teams(maps)
    last = {}
    played: dict[int, int] = {}
    for m in maps:
        for side in (m.team1, m.team2):
            last[side.team_id] = m.played_at
            played[side.team_id] = played.get(side.team_id, 0) + 1
    newest = maps[-1].played_at
    return [
        {
            "team_id": team,
            "elo": round(elo),
            "maps": played[team],
            "last_played_at": last[team].isoformat(),
        }
        for team, elo in sorted(ratings.items(), key=lambda r: -r[1])
        if newest - last[team] <= ACTIVE
    ]
