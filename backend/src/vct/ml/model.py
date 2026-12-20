"""P(team 1 wins the map) from both comps, the map and both teams' Elo.

Every input is team 1's value minus team 2's and there is no intercept, so swapping the
teams flips the prediction and a mirror between equal teams is exactly 50%. That also means
a map or patch can't matter on its own, only through how it changes an agent's or role's
value: the comp features are agents and role counts, each overall and on this map. (Agents
per season, standing in for the patch, didn't help on the tuning events. Boosting gets the
patch number directly.)

The logistic regressions are ridge-penalised. Elo has its own penalty, the same one in the
Elo-only baseline and in the comp model: with a shared penalty the comp model looks better
just for trusting Elo a little less, which says nothing about comps.

Evaluation replays time. Each held-out event is predicted by models fitted only on maps
played before its first one, the way the site would have been trained at that moment.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from math import sqrt
from typing import Any

import numpy as np
from numpy.typing import NDArray
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression

from vct.ml.data import PlayedMap, Side
from vct.ml.elo import rate_teams

Array = NDArray[np.float64]
Rows = NDArray[np.intp]  # positions in the dataset

# Events starting from here score the models. Everything below was tuned on 2024-25 events,
# so this must not move earlier, and retuning on these events would spoil the comparison.
HOLDOUT_FROM = datetime(2026, 1, 1, tzinfo=UTC)

ELO_PENALTY = 1000.0  # ridge strength (scikit-learn's alpha): bigger shrinks more
COMP_PENALTY = 500.0
ELO_UNIT = 40.0
BOOSTING = {
    "learning_rate": 0.02,
    "max_iter": 200,
    "max_leaf_nodes": 3,
    "l2_regularization": 50,
    "min_samples_leaf": 40,
    "early_stopping": False,
    "random_state": 0,
}

BOOTSTRAPS = 4000
CALIBRATION_BINS = 8


def comp_features(side: Side, map_name: str) -> list[str]:
    parts = [*side.agents, *side.archetype.split("-")]
    return [*parts, *(f"{p} on {map_name}" for p in parts)]


@dataclass
class Dataset:
    """Maps with both comps known. `elo` is the rating difference before each map."""

    maps: list[PlayedMap]
    elo: Array
    won: Array
    names: list[str]
    comps: Array  # one column per name: team 1 has it minus team 2 has it

    @classmethod
    def build(cls, maps: Sequence[PlayedMap]) -> "Dataset":
        # Maps with an incomplete comp still count towards the ratings
        diffs, _ = rate_teams(maps)
        kept = [(m, d) for m, d in zip(maps, diffs, strict=True) if m.full_comps]
        names = sorted(
            {f for m, _ in kept for s in (m.team1, m.team2) for f in comp_features(s, m.map_name)}
        )
        index = {f: i for i, f in enumerate(names)}
        comps = np.zeros((len(kept), len(names)))
        for row, (m, _) in enumerate(kept):
            for side, sign in ((m.team1, 1), (m.team2, -1)):
                for f in comp_features(side, m.map_name):
                    comps[row, index[f]] += sign
        return cls(
            maps=[m for m, _ in kept],
            elo=np.array([d for _, d in kept]),
            won=np.array([float(m.team1_won) for m, _ in kept]),
            names=names,
            comps=comps,
        )


def _sigmoid(x: Array) -> Array:
    return np.asarray(1 / (1 + np.exp(-x)))


def _fit(x: Array, won: Array, penalty: float) -> Array:
    model = LogisticRegression(alpha=penalty, fit_intercept=False, max_iter=2000)
    return np.asarray(model.fit(x, won).coef_[0])


def _elo_inputs(data: Dataset) -> Array:
    return np.asarray((data.elo / ELO_UNIT)[:, None])


def _comp_inputs(data: Dataset) -> Array:
    """Elo first, scaled so COMP_PENALTY weighs on it exactly as ELO_PENALTY would."""
    return np.hstack([_elo_inputs(data) * sqrt(COMP_PENALTY / ELO_PENALTY), data.comps])


def _predict_elo(data: Dataset, train: Rows, test: Rows) -> Array:
    x = _elo_inputs(data)
    return _sigmoid(x[test] @ _fit(x[train], data.won[train], ELO_PENALTY))


def _predict_comps(data: Dataset, train: Rows, test: Rows) -> Array:
    x = _comp_inputs(data)
    return _sigmoid(x[test] @ _fit(x[train], data.won[train], COMP_PENALTY))


def _predict_boosting(data: Dataset, train: Rows, test: Rows) -> Array:
    """Trees can find interactions by themselves, so they get the plain inputs: Elo, agents,
    each team's role counts, map and patch. They see every map from both sides, and the two
    answers are averaged, so this too flips when the teams do."""
    agents = [i for i, n in enumerate(data.names) if " on " not in n and not n[0].isdigit()]
    roles = np.array(
        [
            [[int(r[0]) for r in s.archetype.split("-")] for s in (m.team1, m.team2)]
            for m in data.maps
        ],
        dtype=float,
    )
    map_names = sorted({m.map_name for m in data.maps})
    where = np.array([[map_names.index(m.map_name), _patch(m.patch)] for m in data.maps])

    def side(sign: int) -> Array:
        own, other = (0, 1) if sign == 1 else (1, 0)
        return np.hstack(
            [
                sign * _elo_inputs(data),
                sign * data.comps[:, agents],
                roles[:, own],
                roles[:, other],
                where,
            ]
        )

    one, two = side(1), side(-1)
    model = HistGradientBoostingClassifier(**BOOSTING)
    model.fit(
        np.vstack([one[train], two[train]]),
        np.concatenate([data.won[train], 1 - data.won[train]]),
    )
    p = (model.predict_proba(one[test])[:, 1] + model.predict_proba(two[test])[:, 0]) / 2
    return np.asarray(p)


def _patch(patch: str | None) -> float:
    """12.04 -> 1204, in order; trees handle the missing ones."""
    if patch is None:
        return float("nan")
    major, _, minor = patch.partition(".")
    return int(major) * 100 + int(minor or 0)


MODELS: dict[str, Callable[[Dataset, Rows, Rows], Array]] = {
    "coin": lambda data, train, test: np.full(len(test), 0.5),
    "elo": _predict_elo,
    "comps": _predict_comps,
    "boosting": _predict_boosting,
}


def evaluate(data: Dataset, holdout_from: datetime = HOLDOUT_FROM) -> dict[str, Any] | None:
    """Scores on the held-out events, or None without both training and held-out maps."""
    starts: dict[int, datetime] = {}
    for m in data.maps:
        starts.setdefault(m.event_id, m.played_at)
    played = np.array([m.played_at.timestamp() for m in data.maps])
    events = np.array([m.event_id for m in data.maps])
    folds = [
        (np.flatnonzero(played < start.timestamp()), np.flatnonzero(events == event))
        for event, start in starts.items()
        if start >= holdout_from
    ]
    folds = [(train, test) for train, test in folds if len(set(data.won[train])) == 2]
    if not folds:
        return None

    test = np.concatenate([t for _, t in folds])
    won = data.won[test]
    matches = np.array([m.match_id for m in data.maps])[test]
    predicted = {
        name: np.concatenate([predict(data, *fold) for fold in folds])
        for name, predict in MODELS.items()
    }
    losses = {name: -(won * np.log(p) + (1 - won) * np.log(1 - p)) for name, p in predicted.items()}
    return {
        "events": len(folds),
        "maps": len(test),
        "since": min(data.maps[i].played_at for i in test).date().isoformat(),
        "models": [
            {
                "model": name,
                "log_loss": round(float(losses[name].mean()), 5),
                "brier": round(float(((p - won) ** 2).mean()), 5),
                "vs_elo": None
                if name == "elo"
                else _difference(losses[name] - losses["elo"], matches),
            }
            for name, p in predicted.items()
        ],
        "calibration": _calibration(predicted["comps"], won),
    }


def _difference(per_map: Array, matches: NDArray[Any]) -> dict[str, float]:
    """Mean log loss difference with a 95% bootstrap range. Whole matches are resampled,
    because the maps of one match share their teams and mostly their comps."""
    _, match = np.unique(matches, return_inverse=True)
    total, count = np.bincount(match, per_map), np.bincount(match)
    n = len(count)
    draws = np.random.default_rng(0).multinomial(n, np.full(n, 1 / n), BOOTSTRAPS)
    low, high = np.percentile((draws @ total) / (draws @ count), [2.5, 97.5])
    return {
        "mean": round(float(per_map.mean()), 5),
        "ci_low": round(float(low), 5),
        "ci_high": round(float(high), 5),
    }


def _calibration(predicted: Array, won: Array) -> list[dict[str, float]]:
    """Equal-sized groups of maps by predicted chance, seen from the favourite's side."""
    favourite = np.maximum(predicted, 1 - predicted)
    favourite_won = np.where(predicted >= 0.5, won, 1 - won)
    order = np.argsort(favourite, kind="stable")
    return [
        {
            "predicted": round(100 * float(favourite[group].mean()), 1),
            "wins": int(favourite_won[group].sum()),
            "total": len(group),
        }
        for group in np.array_split(order, CALIBRATION_BINS)
        if len(group)
    ]


def comp_values(data: Dataset) -> tuple[list[dict[str, Any]], dict[str, float]]:
    """What each comp adds on each map it was played on, from a fit on every map.

    `adjusted` is the predicted win rate between two equally rated teams when the opponent
    brings the map's average comp. Its range is the ridge fit's 95% posterior interval, i.e.
    it assumes, as the penalty does, that most agents and roles matter little.

    `expected` is what Elo alone predicts for the teams that played the comp against the
    opponents they had: how much of the raw win rate is team strength.
    """
    x = _comp_inputs(data)
    weights = _fit(x, data.won, COMP_PENALTY)
    p = _sigmoid(x @ weights)
    precision = (x * (p * (1 - p))[:, None]).T @ x + np.eye(x.shape[1]) * COMP_PENALTY
    covariance = np.linalg.inv(precision)[1:, 1:]  # comps only: the teams are equal
    weights = weights[1:]

    elo = _elo_inputs(data)
    expected = _sigmoid(elo @ _fit(elo, data.won, ELO_PENALTY))

    index = {f: i for i, f in enumerate(data.names)}
    groups: dict[tuple[str, tuple[str, ...]], dict[str, Any]] = {}
    average: dict[str, Array] = {}
    played: dict[str, int] = {}
    for i, m in enumerate(data.maps):
        for side, won, chance in (
            (m.team1, m.team1_won, expected[i]),
            (m.team2, not m.team1_won, 1 - expected[i]),
        ):
            group = groups.get((m.map_name, side.agents))
            if group is None:
                features = np.zeros(len(index))
                for f in comp_features(side, m.map_name):
                    features[index[f]] += 1
                group = {
                    "features": features,
                    "archetype": side.archetype,
                    "teams": set(),
                    "wins": 0,
                    "total": 0,
                    "expected": 0.0,
                }
                groups[m.map_name, side.agents] = group
            group["teams"].add(side.team_id)
            group["wins"] += won
            group["total"] += 1
            group["expected"] += float(chance)
            average[m.map_name] = average.get(m.map_name, 0) + group["features"]
            played[m.map_name] = played.get(m.map_name, 0) + 1

    values = []
    for (map_name, agents), g in groups.items():
        versus = g["features"] - average[map_name] / played[map_name]
        log_odds = float(versus @ weights)
        margin = 1.96 * sqrt(float(versus @ covariance @ versus))
        low, mid, high = (
            round(100 * float(_sigmoid(np.array(v))), 1)
            for v in (log_odds - margin, log_odds, log_odds + margin)
        )
        values.append(
            {
                "map_name": map_name,
                "agents": list(agents),
                "archetype": g["archetype"],
                "teams": len(g["teams"]),
                "wins": g["wins"],
                "total": g["total"],
                "expected": round(100 * g["expected"] / g["total"], 1),
                "adjusted": mid,
                "adjusted_low": low,
                "adjusted_high": high,
            }
        )
    values.sort(key=lambda v: (-v["adjusted"], -v["total"], v["map_name"], v["agents"]))
    return values, dict(zip(data.names, weights.round(5).tolist(), strict=True))
