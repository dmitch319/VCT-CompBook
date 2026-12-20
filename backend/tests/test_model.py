"""Elo, the comp models and the endpoints that serve them."""

from datetime import UTC, datetime, timedelta
from random import Random
from typing import Any

import fixtures as fx
import numpy as np
import pytest
from fastapi.testclient import TestClient
from test_api import get

from vct.db import Connection
from vct.ml.data import PlayedMap, Side, load_maps
from vct.ml.elo import rate_teams, win_probability
from vct.ml.model import HOLDOUT_FROM, MODELS, Dataset, comp_values, evaluate
from vct.ml.train import train
from vct.pipeline.cli import main

STRONG = ("Jett", "Killjoy", "Omen", "Skye", "Sova")
WEAK = ("Breach", "Cypher", "Omen", "Raze", "Viper")
SHAPES = {STRONG: "1D-2I-1C-1S", WEAK: "1D-1I-2C-1S"}


def side(team: int, rounds: int, agents: tuple[str, ...] = STRONG) -> Side:
    return Side(team, rounds, agents, SHAPES[agents])


def played(
    one: Side, two: Side, at: datetime, event: int = 1, match: int = 1, name: str = "Ascent"
) -> PlayedMap:
    return PlayedMap(match, event, at, name, "12.04", one, two, one.rounds > two.rounds)


def season(comp_matters: bool, n: int = 1500) -> list[PlayedMap]:
    """Eight teams, the better half always on STRONG more often. Five 'events', the last two
    held out. Wins come from team strength, and from the comp only if comp_matters."""
    rng = Random(1)
    start = HOLDOUT_FROM - timedelta(days=300)
    maps = []
    for i in range(n):
        a, b = rng.sample(range(8), 2)
        comps = [STRONG if rng.random() < (0.8 if t < 4 else 0.2) else WEAK for t in (a, b)]
        strength = 0.25 * (b - a)
        if comp_matters:
            strength += 1.2 * ((comps[0] == STRONG) - (comps[1] == STRONG))
        won = rng.random() < 1 / (1 + np.exp(-strength))
        score = (13, 8) if won else (8, 13)
        maps.append(
            played(
                side(a, score[0], comps[0]),
                side(b, score[1], comps[1]),
                start + timedelta(hours=12 * i * 1000 / n),
                event=5 * i // n,
                match=i,
            )
        )
    return maps


def test_elo_uses_only_earlier_maps_and_is_zero_sum() -> None:
    day = datetime(2025, 3, 1, tzinfo=UTC)
    maps = [played(side(1, 13), side(2, 11), day + timedelta(days=i)) for i in range(3)]
    diffs, ratings = rate_teams(maps)
    assert diffs[0] == 0 and 0 < diffs[1] < diffs[2]
    assert ratings[1] + ratings[2] == pytest.approx(3000)
    assert rate_teams(maps[:2])[0] == diffs[:2]

    # A bigger win counts for more, and a new year pulls everyone towards the average
    assert rate_teams([played(side(1, 13), side(2, 2), day)])[1][1] > rate_teams(maps[:1])[1][1]
    later = [*maps, played(side(1, 13), side(2, 11), day.replace(year=2026))]
    assert rate_teams(later)[0][3] == pytest.approx(0.8 * (ratings[1] - ratings[2]))
    assert win_probability(0) == 0.5
    assert win_probability(100) == pytest.approx(0.64, abs=0.001)


@pytest.mark.parametrize("name", MODELS)
def test_swapping_the_teams_flips_every_prediction(name: str) -> None:
    maps = season(comp_matters=True, n=400)
    swapped = [
        PlayedMap(m.match_id, m.event_id, m.played_at, m.map_name, m.patch, m.team2, m.team1,
                  not m.team1_won)
        for m in maps
    ]  # fmt: skip
    train_rows, test_rows = np.arange(300), np.arange(300, 400)
    p, q = (MODELS[name](Dataset.build(x), train_rows, test_rows) for x in (maps, swapped))
    assert p + q == pytest.approx(np.ones(100), abs=1e-3)


def scores(maps: list[PlayedMap]) -> dict[str, Any]:
    result = evaluate(Dataset.build(maps))
    assert result is not None
    return result


def test_evaluation_finds_a_comp_effect_only_when_there_is_one() -> None:
    real = scores(season(comp_matters=True))
    by_name = {m["model"]: m for m in real["models"]}
    assert (real["events"], real["maps"]) == (2, 600)
    assert by_name["coin"]["log_loss"] == pytest.approx(np.log(2), abs=1e-5)
    assert by_name["coin"]["brier"] == 0.25
    assert by_name["elo"]["vs_elo"] is None
    assert by_name["comps"]["vs_elo"]["ci_high"] < 0
    assert sum(b["total"] for b in real["calibration"]) == 600
    assert all(b["predicted"] >= 50 for b in real["calibration"])

    none = next(m for m in scores(season(comp_matters=False))["models"] if m["model"] == "comps")
    assert none["vs_elo"]["ci_high"] > 0


def test_held_out_events_are_predicted_from_earlier_maps_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    maps = season(comp_matters=True)
    data = Dataset.build(maps)
    folds = []

    def spy(d: Dataset, train_rows: Any, test_rows: Any) -> Any:
        folds.append((train_rows, test_rows))
        return np.full(len(test_rows), 0.5)

    for name in MODELS:
        monkeypatch.setitem(MODELS, name, spy)
    evaluate(data)
    assert len(folds) == 2 * len(MODELS)
    for train_rows, test_rows in folds:
        first = min(maps[i].played_at for i in test_rows)
        assert first >= HOLDOUT_FROM
        assert all(maps[i].played_at < first for i in train_rows)


def test_comp_values_take_team_strength_out() -> None:
    def gap(comp_matters: bool) -> tuple[float, float]:
        values, _ = comp_values(Dataset.build(season(comp_matters)))
        strong, weak = (next(v for v in values if v["agents"] == list(c)) for c in (STRONG, WEAK))
        assert strong["adjusted_low"] < strong["adjusted"] < strong["adjusted_high"]
        assert strong["expected"] > 50 > weak["expected"]
        raw = 100 * (strong["wins"] / strong["total"] - weak["wins"] / weak["total"])
        return raw, strong["adjusted"] - weak["adjusted"]

    # Better teams favour STRONG, so it wins more either way; only one of those is the comp
    raw, adjusted = gap(comp_matters=False)
    assert raw > 10 and abs(adjusted) < raw / 3
    assert gap(comp_matters=True)[1] > 10


def test_incomplete_comps_count_for_elo_only(synced: Connection) -> None:
    synced.execute("UPDATE team_maps SET comp_key = NULL, archetype = NULL WHERE won")
    maps = load_maps(synced)
    assert len(maps) == 4
    assert rate_teams(maps)[1][fx.ALPHA] > 1500
    assert Dataset.build(maps).maps == []
    assert train(synced) is None


def test_endpoints_before_training(api: TestClient) -> None:
    body = get(api, "/analysis/adjusted")
    assert (body["trained_at"], body["items"], body["evaluation"]) == (None, [], None)
    assert get(api, "/analysis/strength") == {"items": []}


@pytest.fixture
def both_win(synced: Connection) -> Connection:
    """`synced`, but Bravo wins the maps of the grand final."""
    synced.execute(
        """
        UPDATE team_maps SET won = NOT won
        WHERE map_id IN (SELECT id FROM maps WHERE match_id = %s)
        """,
        (fx.GRAND_FINAL,),
    )
    return synced


def test_trained_model_is_served(api: TestClient, both_win: Connection) -> None:
    assert get(api, "/analysis/adjusted")["items"] == []  # cached until the run finishes
    assert train(both_win) is not None

    body = get(api, "/analysis/adjusted?min_maps=1")
    assert body["trained_at"] is not None
    assert (body["team_maps"], body["hidden"], len(body["items"])) == (8, 0, 4)
    assert body["evaluation"] is None  # a single event can't be held out
    comp = body["items"][0]
    assert (comp["maps"]["wins"], comp["maps"]["total"]) == (1, 2)
    values = [c["adjusted"] for c in body["items"]]
    assert values == sorted(values, reverse=True)

    assert get(api, "/analysis/adjusted?min_maps=1&map=ascent")["team_maps"] == 4
    assert get(api, "/analysis/adjusted")["hidden"] == 4
    get(api, "/analysis/adjusted?min_maps=0", 422)

    teams = get(api, "/analysis/strength")["items"]
    assert {t["team_id"] for t in teams} == {fx.ALPHA, fx.BRAVO}
    assert [t["elo"] for t in teams] == sorted((t["elo"] for t in teams), reverse=True)
    assert teams[0]["maps"] == 4


@pytest.mark.parametrize(
    ("low", "high", "verdict"),
    [(-0.004, -0.001, "better"), (-0.003, 0.001, "unproven"), (0.001, 0.004, "worse")],
)
def test_verdict_needs_the_whole_range(
    api: TestClient, both_win: Connection, low: float, high: float, verdict: str
) -> None:
    train(both_win)
    both_win.execute(
        "UPDATE comp_models SET payload = jsonb_set(payload, '{evaluation}', %s::jsonb)",
        (
            f"""{{"events": 1, "maps": 9, "since": "2026-01-15",
                "models": [{{"model": "comps", "log_loss": 0.68, "brier": 0.24, "vs_elo":
                    {{"mean": {(low + high) / 2}, "ci_low": {low}, "ci_high": {high}}}}}],
                "calibration": [{{"predicted": 61.5, "wins": 6, "total": 9}}]}}""",
        ),
    )
    e = get(api, "/analysis/adjusted")["evaluation"]
    assert e["verdict"] == verdict
    assert e["calibration"][0]["actual"]["pct"] == 66.7


def test_trains_again_only_when_the_maps_change(both_win: Connection) -> None:
    assert train(both_win) is not None
    assert train(both_win) is None
    assert train(both_win, force=True) is not None
    both_win.execute(
        "INSERT INTO match_exclusions (match_id, reason) VALUES (%s, 'test')", (fx.GRAND_FINAL,)
    )
    assert train(both_win) is None  # only Alpha has wins left: nothing to learn from
    both_win.execute("DELETE FROM match_exclusions WHERE match_id = %s", (fx.GRAND_FINAL,))
    both_win.execute("UPDATE matches SET parsed_at = clock_timestamp()")
    assert train(both_win) is not None
    n = both_win.execute("SELECT count(*) AS n FROM comp_models").fetchone()
    assert n is not None and n["n"] == 1


def test_cli_trains(
    both_win: Connection, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from conftest import TEST_DATABASE_URL

    from vct.config import get_settings

    monkeypatch.setenv("DATABASE_URL", TEST_DATABASE_URL)
    get_settings.cache_clear()
    try:
        assert main(["train"]) == 0
        assert "trained on 4 maps" in capsys.readouterr().out
        assert main(["train"]) == 0
        assert "no new maps" in capsys.readouterr().out
    finally:
        get_settings.cache_clear()
