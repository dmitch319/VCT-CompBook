"""API tests: a real app and Postgres, filled by a pipeline sync of the fixture responses."""

from collections.abc import Iterator
from typing import Any

import fixtures as fx
import pytest
from conftest import TEST_DATABASE_URL
from fastapi.testclient import TestClient
from test_pipeline import FakeVlrggapi, add_grand_final, run_full_sync

from vct.api.app import create_app
from vct.config import Settings
from vct.db import Connection

GRAND_FINAL = 1003


@pytest.fixture
def api(db: Connection) -> Iterator[TestClient]:
    settings = Settings(database_url=TEST_DATABASE_URL, vlrggapi_url="unused")
    with TestClient(create_app(settings)) as client:
        yield client


@pytest.fixture
def synced(db: Connection) -> Connection:
    """Event 2001 with two parsed matches: 1001 (Mar 10) and the grand final (Mar 12)."""
    vlr = FakeVlrggapi()
    add_grand_final(vlr, GRAND_FINAL)
    run_full_sync(db, vlr)
    return db


def get(api: TestClient, url: str, status: int = 200) -> Any:
    r = api.get(url)
    assert r.status_code == status, r.text
    return r.json()


# ---------------------------------------------------------------------------- /matches


def test_matches_lists_parsed_matches_newest_first(api: TestClient, synced: Connection) -> None:
    body = get(api, "/matches")
    assert (body["total"], body["limit"], body["offset"]) == (2, 20, 0)
    assert [m["id"] for m in body["items"]] == [GRAND_FINAL, fx.MATCH_ID]  # 1002 is upcoming

    m = body["items"][1]
    assert m["event"] == {"id": fx.EVENT_ID, "name": "Champions Tour 2026: Masters Santiago"}
    assert (m["stage"], m["series"], m["best_of"], m["patch"]) == (
        "Playoffs",
        "Upper Final",
        3,
        "12.04",
    )
    assert m["played_at"] == "2026-03-10T18:00:00Z"
    assert m["team1"] == {"id": fx.ALPHA, "name": "Team Alpha", "tag": "ALP", "score": 2}
    assert m["team2"] == {"id": fx.BRAVO, "name": "Team Bravo", "tag": "BRV", "score": 0}
    assert m["winner_team_id"] == fx.ALPHA
    assert m["maps"] == [
        {"order": 1, "map_name": "Ascent", "team1_rounds": 13, "team2_rounds": 9,
         "winner_team_id": fx.ALPHA},
        {"order": 2, "map_name": "Lotus", "team1_rounds": 13, "team2_rounds": 11,
         "winner_team_id": fx.ALPHA},
    ]  # fmt: skip


def test_matches_pages_and_filters_by_event(api: TestClient, synced: Connection) -> None:
    page = get(api, "/matches?limit=1&offset=1")
    assert (page["total"], [m["id"] for m in page["items"]]) == (2, [fx.MATCH_ID])
    assert get(api, "/matches?offset=5") == {"total": 2, "limit": 20, "offset": 5, "items": []}

    assert get(api, f"/matches?event={fx.EVENT_ID}")["total"] == 2
    assert get(api, "/matches?event=2002") == {"total": 0, "limit": 20, "offset": 0, "items": []}

    for bad in ("limit=0", "limit=101", "offset=-1", "event=abc"):
        get(api, f"/matches?{bad}", 422)


def test_excluded_and_untracked_matches_are_hidden(api: TestClient, synced: Connection) -> None:
    synced.execute("INSERT INTO match_exclusions VALUES (%s, 'test')", (GRAND_FINAL,))
    assert [m["id"] for m in get(api, "/matches")["items"]] == [fx.MATCH_ID]
    get(api, f"/matches/{GRAND_FINAL}", 404)

    synced.execute("UPDATE events SET tracked = false WHERE id = %s", (fx.EVENT_ID,))
    assert get(api, "/matches")["total"] == 0
    get(api, f"/matches/{fx.MATCH_ID}", 404)


def test_matches_on_an_empty_database(api: TestClient) -> None:
    assert get(api, "/matches") == {"total": 0, "limit": 20, "offset": 0, "items": []}


# ------------------------------------------------------------------------ /matches/{id}


def test_match_detail_all_maps(api: TestClient, synced: Connection) -> None:
    # Different ACS per map, to check the all-maps average is weighted by rounds
    synced.execute(
        """
        UPDATE map_players pl SET acs = CASE mp.map_order WHEN 1 THEN 300 ELSE 200 END
        FROM maps mp WHERE mp.id = pl.map_id AND mp.match_id = %s AND pl.handle = 'alp_1'
        """,
        (fx.MATCH_ID,),
    )
    m = get(api, f"/matches/{fx.MATCH_ID}")

    assert (m["id"], m["team1"]["id"], m["team2"]["id"]) == (fx.MATCH_ID, fx.ALPHA, fx.BRAVO)
    assert (m["selected_map"], m["rounds"]) == (None, None)
    assert [(v["action"], v["team_id"], v["map_name"]) for v in m["veto"]] == [
        ("ban", fx.ALPHA, "Bind"),
        ("ban", fx.BRAVO, "Haven"),
        ("pick", fx.ALPHA, "Ascent"),
        ("pick", fx.BRAVO, "Lotus"),
        ("ban", fx.ALPHA, "Split"),
        ("ban", fx.BRAVO, "Icebox"),
        ("decider", None, "Sunset"),
    ]

    ascent, lotus = m["maps"]
    assert (ascent["order"], ascent["map_name"], ascent["picked_by_team_id"]) == (
        1,
        "Ascent",
        fx.ALPHA,
    )
    assert ascent["duration_seconds"] == 41 * 60 + 7
    assert [t["team_id"] for t in ascent["teams"]] == [fx.ALPHA, fx.BRAVO]
    alpha, bravo = ascent["teams"]
    assert alpha["agents"] == sorted(fx.ALPHA_COMP)
    assert (alpha["archetype"], alpha["won"], alpha["start_side"]) == (
        "1D-2I-1C-1S",
        True,
        "defense",
    )
    assert (alpha["rounds_won"], bravo["rounds_won"]) == (13, 9)
    assert alpha["rounds_won_attack"] + alpha["rounds_won_defense"] == 13
    assert lotus["teams"][1]["agents"] == sorted(fx.BRAVO_COMP_2)

    assert [lu["team_id"] for lu in m["lineups"]] == [fx.ALPHA, fx.BRAVO]
    players = {p["handle"]: p for lu in m["lineups"] for p in lu["players"]}
    assert set(players) == set(fx.PLAYER_IDS)
    alp_1 = players["alp_1"]
    assert alp_1["player_id"] == fx.PLAYER_IDS["alp_1"]
    assert (alp_1["agents"], alp_1["maps_played"]) == (["Jett", "Jett"], 2)
    assert alp_1["acs"] == round((300 * 22 + 200 * 24) / 46)  # 248
    assert (alp_1["kills"], alp_1["deaths"], alp_1["assists"]) == (36, 30, 12)
    assert (alp_1["rating"], alp_1["kast"], alp_1["adr"], alp_1["hs_pct"]) == (1.1, 74, 151.3, 27)
    assert (alp_1["first_kills"], alp_1["first_deaths"]) == (6, 4)
    assert m["lineups"][0]["players"][0]["handle"] == "alp_1"  # highest ACS first
    assert players["brv_1"]["agents"] == [fx.BRAVO_COMP_1[0], fx.BRAVO_COMP_2[0]]


def test_match_detail_one_map(api: TestClient, synced: Connection) -> None:
    m = get(api, f"/matches/{fx.MATCH_ID}?map=2")
    assert m["selected_map"] == 2
    assert len(m["maps"]) == 2  # the map list is always the whole series

    alpha, bravo = m["lineups"]
    assert [len(alpha["players"]), len(bravo["players"])] == [5, 5]
    assert sorted(p["agents"][0] for p in bravo["players"]) == sorted(fx.BRAVO_COMP_2)
    assert all(p["maps_played"] == 1 and p["kills"] == 18 for p in alpha["players"])

    rounds = m["rounds"]
    assert [r["round_number"] for r in rounds] == list(range(1, 25))
    wins = [r["winner_team_id"] for r in rounds]
    assert (wins.count(fx.ALPHA), wins.count(fx.BRAVO)) == (13, 11)
    assert {r["winner_side"] for r in rounds} == {"attack", "defense"}
    assert rounds[0]["win_type"] == "elim"


def test_match_detail_not_found(api: TestClient, synced: Connection) -> None:
    assert get(api, "/matches/999999", 404) == {"detail": "Match 999999 not found"}
    get(api, "/matches/1002", 404)  # listed but upcoming, so never parsed
    # Map 3 is the unplayed decider
    assert get(api, f"/matches/{fx.MATCH_ID}?map=3", 404) == {
        "detail": f"Map 3 was not played in match {fx.MATCH_ID}"
    }
    for bad in ("map=0", "map=6", "map=all"):
        get(api, f"/matches/{fx.MATCH_ID}?{bad}", 422)


# -------------------------------------------------------------------- /meta/last-sync


def test_last_sync_before_any_sync(api: TestClient) -> None:
    assert get(api, "/meta/last-sync") == {
        "finished_at": None,
        "status": None,
        "mode": None,
        "matches_fetched": None,
    }


def test_last_sync_skips_failed_and_running_runs(api: TestClient, synced: Connection) -> None:
    first = get(api, "/meta/last-sync")
    assert (first["status"], first["mode"], first["matches_fetched"]) == ("success", "backfill", 2)
    assert first["finished_at"] is not None

    # A later failed run and one still running don't count as updates
    synced.execute(
        """
        INSERT INTO sync_runs (command, started_at, finished_at, status) VALUES
            ('sync', now() + interval '1 hour', now() + interval '1 hour', 'failed'),
            ('sync', now() + interval '2 hours', NULL, 'running'),
            ('reparse', now() + interval '3 hours', now() + interval '3 hours', 'success')
        """
    )
    assert get(api, "/meta/last-sync") == first

    synced.execute(
        """
        INSERT INTO sync_runs (command, finished_at, status, matches_fetched, details)
        VALUES ('sync', now() + interval '4 hours', 'partial', 1, '{"mode": "incremental"}')
        """
    )
    latest = get(api, "/meta/last-sync")
    assert (latest["status"], latest["mode"], latest["matches_fetched"]) == (
        "partial",
        "incremental",
        1,
    )


# ----------------------------------------------------------------------------- /events


def test_events_lists_only_events_with_visible_matches(api: TestClient, synced: Connection) -> None:
    events = get(api, "/events")
    # 2002 is listed by vlr.gg but untracked, so it has no matches here
    assert [(e["id"], e["name"], e["matches"]) for e in events] == [
        (fx.EVENT_ID, "Champions Tour 2026: Masters Santiago", 2)
    ]
    assert events[0]["last_played_at"] == "2026-03-12T18:00:00Z"

    synced.execute(
        "INSERT INTO match_exclusions VALUES (%s, 'test'), (%s, 'test')", (fx.MATCH_ID, GRAND_FINAL)
    )
    assert get(api, "/events") == []


# ------------------------------------------------------------------------ deployment


def test_responses_are_cacheable_and_compressed(api: TestClient, synced: Connection) -> None:
    r = api.get(f"/matches/{fx.MATCH_ID}", headers={"Accept-Encoding": "gzip"})
    assert r.headers["cache-control"] == "public, max-age=60, stale-while-revalidate=300"
    assert r.headers["content-encoding"] == "gzip"

    # Errors and the health check aren't cached
    assert "cache-control" not in api.get("/matches/999999").headers
    assert "cache-control" not in api.get("/health").headers


def test_cors_allows_the_frontend_and_its_previews(db: Connection) -> None:
    # The pattern set as CORS_ORIGIN_REGEX on Render
    settings = Settings(
        database_url=TEST_DATABASE_URL,
        vlrggapi_url="unused",
        cors_origin_regex=r"https://vct-comp-book(-[a-z0-9-]+)?\.vercel\.app",
    )
    with TestClient(create_app(settings)) as client:

        def allowed(origin: str) -> bool:
            r = client.get("/meta/last-sync", headers={"Origin": origin})
            return r.headers.get("access-control-allow-origin") == origin

        assert allowed("https://vct-comp-book.vercel.app")  # production
        assert allowed("https://vct-comp-book-git-matches-dmitch319.vercel.app")  # branch
        assert allowed("https://vct-comp-book-a1b2c3d4e-dmitch319.vercel.app")  # deployment
        for origin in (
            "https://vct-comp-book.vercel.app.evil.com",  # must match the whole origin
            "https://evil-vct-comp-book.vercel.app",
            "http://vct-comp-book.vercel.app",
            "https://vct-compbook.vercel.app",
        ):
            assert not allowed(origin), origin
