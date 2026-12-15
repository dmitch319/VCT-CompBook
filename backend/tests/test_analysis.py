"""/analysis tests. The `synced` data is Alpha beating Bravo 2-0 twice, on Ascent 13-9 and
Lotus 13-11: Alpha always on ALPHA_COMP (one controller), Bravo on two-controller comps."""

from typing import Any

import fixtures as fx
import pytest
from fastapi.testclient import TestClient
from test_api import get
from test_cache import finish_run

from vct.db import Connection
from vct.pipeline.parse import refresh_comps

ALPHA_COMP = sorted(fx.ALPHA_COMP, key=str.lower)
ENDPOINTS = ("comps", "archetypes", "agents", "sides", "teams?archetype=1D-2I-1C-1S")


def record(row: dict[str, Any], key: str = "maps") -> tuple[int, int]:
    return row[key]["wins"], row[key]["total"]


def set_bravo_comp(db: Connection, map_name: str, agents: list[str]) -> None:
    """Put Bravo on other agents on one map of match 1001."""
    db.execute(
        """
        UPDATE map_players pl SET agent = (%s::text[])[right(pl.handle, 1)::integer]
        FROM maps mp WHERE mp.id = pl.map_id AND mp.match_id = %s AND mp.map_name = %s
                       AND pl.team_id = %s
        """,
        (agents, fx.MATCH_ID, map_name, fx.BRAVO),
    )
    refresh_comps(db)


def test_comps_are_ranked_per_map(api: TestClient, synced: Connection) -> None:
    body = get(api, "/analysis/comps?min_maps=1")
    assert (body["team_maps"], body["min_maps"], body["hidden"]) == (8, 1, 0)
    assert [(c["map_name"], record(c)) for c in body["items"]] == [
        ("Ascent", (2, 2)),
        ("Lotus", (2, 2)),
        ("Ascent", (0, 2)),
        ("Lotus", (0, 2)),
    ]
    best = body["items"][0]
    assert (best["agents"], best["archetype"], best["teams"]) == (ALPHA_COMP, "1D-2I-1C-1S", 1)
    assert best["maps"] == {"wins": 2, "total": 2, "pct": 100, "ci_low": 34.2, "ci_high": 100}


def test_min_maps_hides_rare_comps_and_says_how_many(
    api: TestClient,
    synced: Connection,
) -> None:
    body = get(api, "/analysis/comps")
    assert (body["min_maps"], body["hidden"], body["items"]) == (10, 4, [])
    assert len(get(api, "/analysis/comps?min_maps=2")["items"]) == 4
    get(api, "/analysis/comps?min_maps=0", 422)


def test_side_rates_use_each_sides_rounds(api: TestClient, synced: Connection) -> None:
    won = {
        (r["team"], r["side"]): r["n"]
        for r in synced.execute(
            """
            SELECT r.winner_team_id AS team, r.winner_side AS side, count(*) AS n
            FROM rounds r JOIN maps mp ON mp.id = r.map_id WHERE map_name = 'Ascent' GROUP BY 1, 2
            """
        )
    }
    alpha = get(api, "/analysis/comps?map=Ascent&min_maps=1")["items"][0]
    atk, dfn = won[fx.ALPHA, "attack"], won[fx.ALPHA, "defense"]
    assert record(alpha, "attack") == (atk, atk + won[fx.BRAVO, "defense"])
    assert record(alpha, "defense") == (dfn, dfn + won[fx.BRAVO, "attack"])
    assert alpha["attack"]["total"] + alpha["defense"]["total"] == 2 * 22


def test_filters_apply_everywhere(api: TestClient, synced: Connection) -> None:
    synced.execute("UPDATE maps SET patch = '9.11' WHERE match_id = %s", (fx.GRAND_FINAL,))

    def total(query: str) -> int:
        return get(api, f"/analysis/archetypes?{query}")["team_maps"]

    assert total("") == 8
    assert total("map=ascent") == total("patch=9.11") == 4
    assert total(f"map=Ascent&patch=9.11&event={fx.EVENT_ID}") == 2
    for path in ENDPOINTS:
        sep = "&" if "?" in path else "?"
        for nothing in ("event=2002", "patch=1.0", "map=Nowhere"):
            body = get(api, f"/analysis/{path}{sep}{nothing}")
            assert not body.get("items", body.get("archetypes")), (path, nothing)


def test_several_events_are_pooled(api: TestClient, synced: Connection) -> None:
    synced.execute("UPDATE events SET tracked = true WHERE id = 2002")
    synced.execute("UPDATE matches SET event_id = 2002 WHERE id = %s", (fx.GRAND_FINAL,))

    def total(query: str) -> int:
        return get(api, f"/analysis/archetypes?{query}")["team_maps"]

    assert total(f"event={fx.EVENT_ID}") == total("event=2002") == 4
    assert total(f"event={fx.EVENT_ID}&event=2002") == 8
    assert total("event=2002&event=999") == 4
    assert total(f"event={fx.EVENT_ID}&event=2002&map=Ascent") == 4
    both = get(api, f"/analysis/sides?event={fx.EVENT_ID}&event=2002")
    assert both["overall"]["maps"] == 4
    get(api, "/analysis/comps?event=2002&event=abc", 422)


def test_patch_filter_handles_maps_with_no_patch(api: TestClient, synced: Connection) -> None:
    synced.execute("UPDATE maps SET patch = NULL WHERE match_id = %s", (fx.GRAND_FINAL,))

    def total(query: str) -> int:
        return get(api, f"/analysis/archetypes?{query}")["team_maps"]

    # Every map is under exactly one patch choice, and no filter means all of them
    assert (total("patch=12.04"), total("patch=none"), total("")) == (4, 4, 8)
    assert total("patch=none&map=Ascent") == 2
    for path in ENDPOINTS:
        sep = "&" if "?" in path else "?"
        get(api, f"/analysis/{path}{sep}patch=none")
    assert get(api, "/analysis/sides?patch=none")["overall"]["maps"] == 2


def test_excluded_matches_and_incomplete_comps_dont_count(
    api: TestClient,
    synced: Connection,
) -> None:
    synced.execute("INSERT INTO match_exclusions VALUES (%s, 'test')", (fx.GRAND_FINAL,))
    assert get(api, "/analysis/archetypes")["team_maps"] == 4
    assert get(api, "/analysis/sides")["overall"]["maps"] == 2
    assert [m["maps"] for m in get(api, "/analysis/options")["maps"]] == [1, 1]

    set_bravo_comp(synced, "Ascent", ["Raze", "Breach", "Viper", "Omen", "Brandnew"])
    finish_run(synced)  # answers are cached until the next run
    assert get(api, "/analysis/archetypes")["team_maps"] == 3
    assert get(api, "/analysis/agents")["team_maps"] == 3


def test_archetypes_and_controller_counts(api: TestClient, synced: Connection) -> None:
    body = get(api, "/analysis/archetypes")
    assert [(a["archetype"], record(a)) for a in body["archetypes"]] == [
        ("1D-2I-1C-1S", (4, 4)),
        ("1D-1I-2C-1S", (0, 4)),
    ]
    rows = {(r["role"], r["count"]): r for r in body["role_counts"]}
    assert record(rows["Controller", 1]) == record(rows["Controller", 1], "vs_others") == (4, 4)
    assert record(rows["Controller", 2]) == (0, 4)
    # Both teams always ran one duelist: 50% by definition, and nothing once mirrors go
    assert record(rows["Duelist", 1]) == (4, 8)
    assert rows["Duelist", 1]["vs_others"]["pct"] is None


def test_mirrors_are_left_out_of_vs_others(api: TestClient, synced: Connection) -> None:
    set_bravo_comp(synced, "Ascent", fx.ALPHA_COMP)
    comp = get(api, "/analysis/comps?map=Ascent&min_maps=1")["items"][0]
    assert (comp["teams"], record(comp), record(comp, "vs_others")) == (2, (2, 3), (1, 1))

    teams = get(api, f"/analysis/teams?map=Ascent&comp={','.join(fx.ALPHA_COMP)}")["items"]
    assert [(t["name"], record(t), record(t, "vs_others")) for t in teams] == [
        ("Team Alpha", (2, 2), (1, 1)),
        ("Team Bravo", (0, 1), (0, 0)),
    ]


def test_teams_on_a_comp_archetype_or_role_count(api: TestClient, synced: Connection) -> None:
    def names(query: str) -> list[tuple[int, tuple[int, int]]]:
        items = get(api, f"/analysis/teams?{query}")["items"]
        return [(t["team_id"], record(t)) for t in items]

    assert names("comp=sova, OMEN,fade,killjoy,jett") == [(fx.ALPHA, (4, 4))]
    assert names("comp=Neon,KAY/O,Harbor,Viper,Chamber") == [(fx.BRAVO, (0, 2))]
    assert names("archetype=1D-1I-2C-1S") == [(fx.BRAVO, (0, 4))]
    assert names("role=Duelist&count=1") == [(fx.ALPHA, (4, 4)), (fx.BRAVO, (0, 4))]
    assert names("role=Controller&count=3") == []

    for bad in ("", "comp=Jett", "role=Duelist", "count=1", "role=Support&count=1",
                "archetype=1D-2I-1C-1S&role=Duelist&count=1"):  # fmt: skip
        get(api, f"/analysis/teams?{bad}", 422)


def test_agent_pick_rates_by_map(api: TestClient, synced: Connection) -> None:
    body = get(api, "/analysis/agents")
    assert [(c["key"], c["team_maps"]) for c in body["columns"]] == [("Ascent", 4), ("Lotus", 4)]
    agents = {a["agent"]: a for a in body["items"]}
    omen = agents["Omen"]  # Alpha on both maps, Bravo on Ascent only
    assert (omen["role"], record(omen, "picked"), omen["picked"]["pct"]) == (
        "Controller",
        (6, 8),
        75,
    )
    assert [(c["wins"], c["total"]) for c in omen["cells"]] == [(4, 4), (2, 4)]
    assert omen["cells"][1]["ci_low"] == 15
    assert (record(omen), record(omen, "vs_others")) == ((4, 6), (2, 2))
    assert [c["pct"] for c in agents["KAY/O"]["cells"]] == [0, 50]
    assert body["items"][0]["agent"] == "Omen"


def test_agent_pick_rates_by_patch_newest_first(api: TestClient, synced: Connection) -> None:
    synced.execute("UPDATE maps SET patch = '9.11' WHERE map_name = 'Ascent'")
    synced.execute(
        "UPDATE maps SET patch = NULL WHERE map_name = 'Lotus' AND match_id = %s", (fx.GRAND_FINAL,)
    )
    body = get(api, "/analysis/agents?breakdown=patch")
    assert [(c["key"], c["team_maps"]) for c in body["columns"]] == [
        ("12.04", 2),
        ("9.11", 4),
        ("none", 2),
    ]
    assert body["team_maps"] == 8
    omen = next(a for a in body["items"] if a["agent"] == "Omen")
    assert [c["pct"] for c in omen["cells"]] == [50, 100, 50]

    assert get(api, "/analysis/options") == {
        "maps": [{"name": "Ascent", "maps": 2}, {"name": "Lotus", "maps": 2}],
        "patches": [{"patch": "12.04", "maps": 1}, {"patch": "9.11", "maps": 2}],
        "maps_without_patch": 1,
    }


def test_sides_count_rounds_by_winning_side(api: TestClient, synced: Connection) -> None:
    expected = {
        r["map_name"]: (r["attack"], r["n"])
        for r in synced.execute(
            """
            SELECT map_name, count(*) AS n, count(*) FILTER (WHERE winner_side = 'attack') AS attack
            FROM rounds r JOIN maps mp ON mp.id = r.map_id GROUP BY 1
            """
        )
    }
    body = get(api, "/analysis/sides")
    assert {r["map_name"]: record(r, "attack") for r in body["items"]} == expected
    assert [r["attack"]["pct"] for r in body["items"]] == sorted(
        (r["attack"]["pct"] for r in body["items"]), reverse=True
    )
    assert (body["overall"]["maps"], body["overall"]["attack"]["total"]) == (4, 2 * (22 + 24))
    assert len(get(api, "/analysis/sides?map=Lotus")["items"]) == 1


@pytest.mark.parametrize("path", ENDPOINTS)
def test_analysis_on_an_empty_database(api: TestClient, path: str) -> None:
    get(api, f"/analysis/{path}")
