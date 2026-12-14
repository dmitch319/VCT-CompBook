"""The pipeline against real vlrggapi responses saved in tests/data (never vlr.gg).

champions_2026.json is three Valorant Champions 2026 matches, exported from a local
backfill by tests/data/save_responses.py:
  753444  Bo3, every player on the event roster
  753459  Bo3 whose players aren't on the event roster: resolved from team rosters
  754737  Bo5 grand final
"""

import json
import string
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
from test_pipeline import snapshot

from vct.db import Connection
from vct.pipeline.client import VlrClient
from vct.pipeline.parse import parse_events
from vct.pipeline.reparse import reparse
from vct.pipeline.sync import sync

DATA_DIR = Path(__file__).resolve().parent / "data"
EVENT_ID = 2766


class SavedVlrggapi:
    """Serves saved responses by path and query; anything not saved is a 404."""

    def __init__(self, name: str) -> None:
        self.responses: dict[tuple[str, frozenset[tuple[str, str]]], Any] = {}
        self.calls: Counter[str] = Counter()
        saved = json.loads((DATA_DIR / f"{name}.json").read_text(encoding="utf-8"))
        for r in saved:
            endpoint, params = r["endpoint"], r["params"]
            in_path = {f for _, f, _, _ in string.Formatter().parse(endpoint) if f}
            path = endpoint.format(**{k: params[k] for k in in_path})
            query = frozenset((k, v) for k, v in params.items() if k not in in_path)
            self.responses[(path, query)] = r["body"]

    def body(self, endpoint: str, **params: str) -> Any:
        return self.responses[(endpoint, frozenset(params.items()))]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls[request.url.path] += 1
        key = (request.url.path, frozenset(request.url.params.items()))
        if key not in self.responses:
            return httpx.Response(404, json={"detail": "not saved"})
        return httpx.Response(200, json=self.responses[key])


@pytest.fixture
def api() -> SavedVlrggapi:
    return SavedVlrggapi("champions_2026")


def run_sync(db: Connection, api: SavedVlrggapi) -> Any:
    client = VlrClient(
        db, "http://vlrggapi.test", throttle=False, transport=httpx.MockTransport(api)
    )
    with client:
        return sync(db, client, event_ids=[EVENT_ID])


def test_real_event_list_tracks_tier1_events(db: Connection, api: SavedVlrggapi) -> None:
    with db.transaction():
        n = parse_events(db, api.body("/v2/events", q="completed", page="2"))
    assert n > 0
    event = db.execute("SELECT name, status, tracked FROM events WHERE id = %s", (EVENT_ID,))
    assert event.fetchone() == {
        "name": "Valorant Champions 2026",
        "status": "completed",
        "tracked": True,
    }


def test_real_matches_parse_cleanly(db: Connection, api: SavedVlrggapi) -> None:
    from vct.pipeline.status import collect_status

    with db.transaction():
        parse_events(db, api.body("/v2/events", q="completed", page="2"))
    run = run_sync(db, api)
    assert (run.matches_fetched, run.matches_failed) == (3, 0), run.errors
    assert run.warnings == {}  # validation found nothing to flag

    matches = db.execute(
        "SELECT id, best_of, team1_id, team2_id, team1_score, team2_score, winner_team_id,"
        " patch, played_at FROM matches ORDER BY id"
    ).fetchall()
    assert [tuple(m.values()) for m in matches] == [
        (753444, 3, 120, 14, 2, 0, 120, "13.05", datetime(2026, 9, 27, 9, tzinfo=UTC)),
        (753459, 3, 8877, 13581, 2, 0, 8877, "13.05", datetime(2026, 9, 25, 11, 25, tzinfo=UTC)),
        (754737, 5, 6961, 2059, 3, 1, 6961, "13.05", datetime(2026, 10, 18, 6, tzinfo=UTC)),
    ]
    maps = db.execute(
        "SELECT match_id, map_name, team1_rounds, team2_rounds FROM maps"
        " ORDER BY match_id, map_order"
    ).fetchall()
    assert [tuple(m.values()) for m in maps] == [
        (753444, "Summit", 13, 8),
        (753444, "Ascent", 13, 9),
        (753459, "Sunset", 13, 3),
        (753459, "Abyss", 13, 6),
        (754737, "Summit", 13, 11),
        (754737, "Lotus", 8, 13),
        (754737, "Sunset", 13, 5),
        (754737, "Haven", 13, 10),
    ]

    # Every team-map has a full comp of known agents, from 30 distinct players
    s = collect_status(db)
    assert (s["team_maps"], s["team_maps_full_comp"]) == (16, 16)
    players = db.execute("SELECT count(DISTINCT player_id) AS n FROM map_players").fetchone()
    assert players == {"n": 30}

    # vlrggapi gives no team tags; they come from the short names in each veto, which
    # resolve to teams even where they aren't the team's name
    tags = db.execute("SELECT id, tag FROM teams WHERE id IN (120, 14, 8877, 13581, 6961, 2059)")
    assert {t["id"]: t["tag"] for t in tags.fetchall()} == {
        120: "100T", 14: "T1", 8877: "KC", 13581: "XLG", 6961: "LOUD", 2059: "VIT",
    }  # fmt: skip
    unresolved = db.execute(
        "SELECT match_id, step_order FROM veto_steps WHERE action <> 'decider' AND team_id IS NULL"
    ).fetchall()
    assert unresolved == []
    vit = db.execute(
        "SELECT step_order, team_id, action, map_name FROM veto_steps"
        " WHERE match_id = 754737 ORDER BY step_order"
    ).fetchall()
    assert [tuple(v.values()) for v in vit][3:] == [
        (4, 2059, "pick", "Lotus"),
        (5, 6961, "pick", "Sunset"),
        (6, 2059, "pick", "Haven"),
        (7, None, "decider", "Abyss"),
    ]

    # 753459's teams weren't on the event roster: their roster histories were fetched
    assert api.calls["/v2/team/8877/roster"] == 1
    assert api.calls["/v2/team/13581/roster"] == 1


def test_real_responses_resync_and_reparse_to_the_same_rows(
    db: Connection, api: SavedVlrggapi
) -> None:
    with db.transaction():
        parse_events(db, api.body("/v2/events", q="completed", page="2"))
    run_sync(db, api)
    before = snapshot(db)

    run = run_sync(db, api)
    assert (run.matches_fetched, run.matches_failed) == (0, 0)
    assert api.calls["/v2/match/details"] == 3  # each fetched once
    assert snapshot(db) == before

    run = reparse(db)
    assert (run.matches_fetched, run.matches_failed) == (3, 0)
    assert snapshot(db) == before
