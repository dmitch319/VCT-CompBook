"""Team strength as an Elo rating, updated after every map.

Ratings are zero-sum, so 1500 is always the average. A win moves them more the bigger the
round difference, and each new year pulls them towards 1500, since rosters change between
seasons. The constants were tuned on 2024-25 events only (see model.HOLDOUT_FROM).
"""

from collections.abc import Sequence
from math import log

from vct.ml.data import PlayedMap

START = 1500.0
K = 40.0
KEEP_PER_YEAR = 0.8
TYPICAL_MARGIN = 5  # rounds; a win by this many counts exactly K


def win_probability(diff: float) -> float:
    return float(1 / (1 + 10 ** (-diff / 400)))


def rate_teams(maps: Sequence[PlayedMap]) -> tuple[list[float], dict[int, float]]:
    """For each map (oldest first), team 1's rating minus team 2's *before* it was played;
    and every team's rating after the last one."""
    ratings: dict[int, float] = {}
    diffs = []
    year = None
    for m in maps:
        if m.played_at.year != year:
            year = m.played_at.year
            ratings = {t: START + (r - START) * KEEP_PER_YEAR for t, r in ratings.items()}
        one = ratings.get(m.team1.team_id, START)
        two = ratings.get(m.team2.team_id, START)
        diffs.append(one - two)

        margin = log(abs(m.team1.rounds - m.team2.rounds) + 1) / log(TYPICAL_MARGIN + 1)
        change = K * margin * (m.team1_won - win_probability(one - two))
        ratings[m.team1.team_id] = one + change
        ratings[m.team2.team_id] = two - change
    return diffs, ratings
