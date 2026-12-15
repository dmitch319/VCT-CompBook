"""The analysis cache: reused between syncs, cleared by one."""

import fixtures as fx
from fastapi.testclient import TestClient
from test_api import get

from vct.api.cache import AnalysisCache
from vct.db import Connection


def finish_run(db: Connection, command: str = "sync", status: str = "success") -> None:
    db.execute(
        "INSERT INTO sync_runs (command, finished_at, status) VALUES (%s, clock_timestamp(), %s)",
        (command, status),
    )


def test_answers_are_cached_until_a_sync_finishes(api: TestClient, synced: Connection) -> None:
    paths = {
        "/analysis/comps?min_maps=1": lambda b: b["team_maps"],
        "/analysis/archetypes": lambda b: b["team_maps"],
        "/analysis/agents": lambda b: b["team_maps"],
        "/analysis/sides": lambda b: b["overall"]["attack"]["total"],
        "/analysis/teams?archetype=1D-2I-1C-1S": lambda b: b["items"][0]["maps"]["total"],
        "/analysis/options": lambda b: sum(m["maps"] for m in b["maps"]),
    }
    before = {p: size(get(api, p)) for p, size in paths.items()}

    synced.execute("DELETE FROM matches WHERE id = %s", (fx.GRAND_FINAL,))
    assert {p: size(get(api, p)) for p, size in paths.items()} == before

    # One still running changes nothing; it clears the cache when it finishes
    synced.execute("INSERT INTO sync_runs (command) VALUES ('sync')")
    assert {p: size(get(api, p)) for p, size in paths.items()} == before
    synced.execute("UPDATE sync_runs SET finished_at = clock_timestamp(), status = 'success'")
    assert {p: size(get(api, p)) for p, size in paths.items()} == {
        p: n // 2 for p, n in before.items()
    }


def test_each_filter_combination_has_its_own_entry(api: TestClient, synced: Connection) -> None:
    def total(query: str) -> int:
        return get(api, f"/analysis/archetypes?{query}")["team_maps"]

    queries = ("", "map=Ascent", "event=2002", "patch=none", "patch=12.04")
    assert [total(q) for q in queries] == [8, 4, 0, 0, 8]
    assert [total(q) for q in queries] == [8, 4, 0, 0, 8]
    # min_maps applies after the cache
    assert len(get(api, "/analysis/comps?min_maps=1")["items"]) == 4
    assert len(get(api, "/analysis/comps?min_maps=3")["items"]) == 0
    assert len(get(api, "/analysis/comps?min_maps=2")["items"]) == 4


def test_old_and_surplus_entries_are_dropped(db: Connection) -> None:
    now = 0.0
    cache = AnalysisCache(max_entries=2, max_age=60, clock=lambda: now)
    computed: list[str] = []

    def get_key(key: str) -> None:
        cache.get(db, key, lambda: computed.append(key))

    for key in ("a", "b", "a", "c"):  # c pushes out b, the least recently used
        get_key(key)
    assert computed == ["a", "b", "c"]
    get_key("a")
    get_key("b")
    assert computed == ["a", "b", "c", "b"]

    now = 61.0
    get_key("b")
    assert computed[-2:] == ["b", "b"]


def test_a_result_from_before_a_sync_is_not_kept(db: Connection) -> None:
    cache = AnalysisCache()

    def slow() -> str:
        finish_run(db)  # finishes while this query runs...
        cache.get(db, "other", lambda: None)  # ...and another request notices
        return "old"

    assert cache.get(db, "key", slow) == "old"
    assert cache.get(db, "key", lambda: "new") == "new"
