"""/players tests. The `synced` data is two matches of two maps each (22 + 24 rounds), where
Alpha's players keep one agent and Bravo's change between the maps."""

from typing import Any

import fixtures as fx
from fastapi.testclient import TestClient
from test_api import get
from test_pipeline import FakeVlrggapi, client_for, run_full_sync

from vct.db import Connection
from vct.pipeline.sync import sync

JETT, RAZE_NEON = 101, 201  # alp_1 and brv_1
MATCH_ROUNDS = 22 + 24


def players(api: TestClient, query: str = "") -> dict[int, dict[str, Any]]:
    """The rows by player ID; every query here lists each player once."""
    items = get(api, f"/players?{query}")["items"]
    by_id = {p["player_id"]: p for p in items}
    assert len(by_id) == len(items)
    return by_id


def test_lists_every_player_with_their_top_agents(api: TestClient, synced: Connection) -> None:
    rows = players(api, "min_rounds=1")
    assert set(rows) == set(fx.PLAYER_IDS.values())
    brv = rows[RAZE_NEON]
    assert brv["agents"] == [{"agent": "Neon", "maps": 2}, {"agent": "Raze", "maps": 2}]
    assert (brv["handle"], brv["team"], brv["team_tag"]) == ("brv_1", "Team Bravo", "BRV")
    assert (brv["maps"], brv["rounds"]) == (4, 2 * MATCH_ROUNDS)
    assert (brv["rating"], brv["acs"], brv["kast"], brv["adr"]) == (1.1, 230, 74, 151.3)
    assert (brv["kills"], brv["deaths"], brv["kd"]) == (72, 60, 1.2)
    per_round = {"kpr": 72, "apr": 24, "fkpr": 12, "fdpr": 8}
    assert {k: brv[k] for k in per_round} == {
        k: round(n / (2 * MATCH_ROUNDS), 2) for k, n in per_round.items()
    }


def test_renamed_player_is_one_row(api: TestClient, db: Connection) -> None:
    vlr = FakeVlrggapi()
    run_full_sync(db, vlr)
    renamed = dict(fx.PLAYER_IDS)
    renamed["alp_one"] = renamed.pop("alp_1")
    vlr.event_detail = fx.event_detail_body(renamed)
    vlr.event_matches = fx.event_matches_body(extra_completed=((1003, "2026-03-12 18:00:00"),))
    vlr.details["1003"] = fx.renamed_detail_body(1003, "alp_1", "alp_one")
    with client_for(db, vlr) as client:
        sync(db, client)

    for query in ("min_rounds=1", "min_rounds=1&agent=Jett"):
        rows = players(api, query)
        assert [p["player_id"] for p in rows.values() if p["handle"].startswith("alp_1")] == []
        assert rows[JETT]["handle"] == "alp_one"
        assert rows[JETT]["rounds"] == 2 * MATCH_ROUNDS  # from before and after the rename
    # An event they only played under the old handle shows the current one too
    db.execute("DELETE FROM matches WHERE id = 1003")
    assert players(api, f"min_rounds=2&event={fx.EVENT_ID}")[JETT]["handle"] == "alp_one"


def test_filters_by_event_agent_or_both(api: TestClient, synced: Connection) -> None:
    synced.execute("UPDATE events SET tracked = true WHERE id = 2002")
    synced.execute("UPDATE matches SET event_id = 2002 WHERE id = %s", (fx.GRAND_FINAL,))

    both = players(api, f"min_rounds=1&event=2002&agent=neon&event={fx.EVENT_ID}")
    assert {k: (p["maps"], p["rounds"]) for k, p in both.items()} == {RAZE_NEON: (2, 48)}
    # Only the stats are narrowed to the agent: the top agents show what else they play
    assert [a["agent"] for a in both[RAZE_NEON]["agents"]] == ["Neon", "Raze"]

    at_event = players(api, "min_rounds=1&event=2002")
    assert len(at_event) == 10
    assert at_event[RAZE_NEON]["rounds"] == MATCH_ROUNDS
    assert players(api, "min_rounds=1&event=2002&agent=Neon")[RAZE_NEON]["rounds"] == 24
    assert players(api, "min_rounds=1&agent=Nobody") == players(api, "event=999") == {}
    get(api, "/players?event=abc", 422)


def test_agent_choices_follow_the_event_not_the_agent(api: TestClient, synced: Connection) -> None:
    body = get(api, "/players?agent=Jett")
    assert {"agent": "Jett", "maps": 4} in body["agents"]
    assert {"agent": "Omen", "maps": 6} in body["agents"]  # both teams had it on Ascent
    assert [a["agent"] for a in body["agents"]] == sorted(a["agent"] for a in body["agents"])
    assert get(api, "/players?event=999")["agents"] == []


def test_min_rounds_keeps_one_good_map_off_the_top(api: TestClient, synced: Connection) -> None:
    synced.execute(
        "UPDATE map_players SET rating = 2.5 WHERE agent = 'Raze' AND map_id IN"
        " (SELECT id FROM maps WHERE match_id = %s)",
        (fx.MATCH_ID,),
    )
    synced.execute("DELETE FROM map_players WHERE player_id = %s AND rating <> 2.5", (RAZE_NEON,))

    body = get(api, "/players?min_rounds=1")
    assert (body["items"][0]["player_id"], body["items"][0]["rounds"]) == (RAZE_NEON, 22)
    body = get(api, "/players?min_rounds=23")
    assert (body["hidden"], len(body["items"])) == (1, 9)
    assert RAZE_NEON not in players(api, "min_rounds=23")
    # The minimum counts rounds on the agent, not all of a player's
    body = get(api, "/players?min_rounds=49&agent=Harbor")
    assert (body["hidden"], body["items"]) == (1, [])

    body = get(api, "/players")
    assert (body["min_rounds"], body["hidden"]) == (100, 10)
    get(api, "/players?min_rounds=0", 422)


def test_rates_are_weighted_by_rounds_and_skip_missing_stats(
    api: TestClient, synced: Connection
) -> None:
    synced.execute(
        """
        UPDATE map_players pl SET rating = v.rating, acs = NULL, deaths = 0
        FROM maps mp JOIN (VALUES ('Ascent', 1.5), ('Lotus', 0.5)) v (map_name, rating)
                       USING (map_name)
        WHERE mp.id = pl.map_id AND pl.player_id = %s
        """,
        (JETT,),
    )
    alp = players(api, "min_rounds=1")[JETT]
    assert alp["rating"] == round((1.5 * 22 + 0.5 * 24) / 46, 2)
    assert (alp["acs"], alp["kd"], alp["kills"]) == (None, None, 72)

    synced.execute("UPDATE map_players SET rating = NULL WHERE player_id = %s", (JETT,))
    assert players(api, "min_rounds=2")[JETT]["rating"] is not None  # still cached


def test_min_rounds_applies_to_each_stats_own_sample(api: TestClient, synced: Connection) -> None:
    """vlr.gg lists no rating for several Chinese events: one rated map can't top the list."""
    synced.execute(
        """
        UPDATE map_players pl SET
            rating = CASE WHEN mp.match_id = %(final)s AND map_name = 'Lotus' THEN 2.5 END,
            first_kills = CASE WHEN mp.match_id = %(final)s THEN first_kills END,
            first_deaths = CASE WHEN mp.match_id = %(final)s THEN first_deaths END
        FROM maps mp WHERE mp.id = pl.map_id AND pl.player_id = %(player)s
        """,
        {"final": fx.GRAND_FINAL, "player": JETT},
    )
    body = get(api, "/players?min_rounds=24")
    assert (body["items"][0]["player_id"], body["items"][0]["rating"]) == (JETT, 2.5)
    assert body["items"][0]["fkpr"] == round(6 / MATCH_ROUNDS, 2)  # not out of all 92 rounds

    body = get(api, "/players?min_rounds=25")
    last = body["items"][-1]
    assert (body["hidden"], last["player_id"], last["rating"]) == (0, JETT, None)
    assert (last["rounds"], last["acs"], last["kills"]) == (2 * MATCH_ROUNDS, 230, 72)
    assert last["fkpr"] is not None
    assert players(api, "min_rounds=47")[JETT]["fkpr"] is None


def test_team_is_the_latest_one_at_the_events(api: TestClient, synced: Connection) -> None:
    synced.execute("UPDATE events SET tracked = true WHERE id = 2002")
    synced.execute("UPDATE matches SET event_id = 2002 WHERE id = %s", (fx.GRAND_FINAL,))
    # alp_1 moved to Bravo before the grand final
    synced.execute(
        "UPDATE map_players SET team_id = %s WHERE player_id = %s AND map_id IN"
        " (SELECT id FROM maps WHERE match_id = %s)",
        (fx.BRAVO, JETT, fx.GRAND_FINAL),
    )
    rows = players(api, "min_rounds=1")
    assert (rows[JETT]["team"], rows[JETT]["maps"]) == ("Team Bravo", 4)
    assert players(api, f"min_rounds=1&event={fx.EVENT_ID}")[JETT]["team"] == "Team Alpha"


def test_excluded_and_untracked_matches_dont_count(api: TestClient, synced: Connection) -> None:
    synced.execute("INSERT INTO match_exclusions VALUES (%s, 'test')", (fx.GRAND_FINAL,))
    assert players(api, "min_rounds=1")[JETT]["rounds"] == MATCH_ROUNDS
    synced.execute("UPDATE events SET tracked = false")
    assert players(api, "min_rounds=1&event=2001") == {}
