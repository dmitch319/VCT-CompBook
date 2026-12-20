"""Win rates with their 95% Wilson confidence interval, and player stats over several maps
(design: "api.stats").

The Wilson interval stays sensible for the small samples comps have: a 4-0 comp gets
51-100%, not the 100-100% a plain normal approximation would claim.
"""

from math import sqrt

from vct.api.schemas import Rate

Z = 1.96  # 95%

# SQL for one player's stats over a group of map_players rows, where r is the map's rounds.
# Counts are summed; rates are averaged weighted by rounds, over the maps that have them.
PLAYER_STATS = """
    round(sum(rating * r) / nullif(sum(r) FILTER (WHERE rating IS NOT NULL), 0), 2)
        AS rating,
    round(sum(acs * r)::numeric / nullif(sum(r) FILTER (WHERE acs IS NOT NULL), 0))
        AS acs,
    sum(kills) AS kills,
    sum(deaths) AS deaths,
    sum(assists) AS assists,
    round(sum(kast * r) / nullif(sum(r) FILTER (WHERE kast IS NOT NULL), 0), 2) AS kast,
    round(sum(adr * r) / nullif(sum(r) FILTER (WHERE adr IS NOT NULL), 0), 1) AS adr,
    round(sum(hs_pct * r) / nullif(sum(r) FILTER (WHERE hs_pct IS NOT NULL), 0), 2)
        AS hs_pct,
    sum(first_kills) AS first_kills,
    sum(first_deaths) AS first_deaths
"""


def wilson(wins: int, total: int) -> tuple[float, float]:
    """The 95% confidence interval for a win rate, as fractions. total must be > 0."""
    p = wins / total
    z2 = Z * Z
    centre = p + z2 / (2 * total)
    margin = Z * sqrt(p * (1 - p) / total + z2 / (4 * total * total))
    scale = 1 + z2 / total
    return max(0.0, (centre - margin) / scale), min(1.0, (centre + margin) / scale)


def rate(wins: int | None, total: int | None) -> Rate:
    """A win rate in percent with its sample size and range; NULL rates for no sample."""
    if not total:
        return Rate(wins=0, total=0, pct=None, ci_low=None, ci_high=None)
    wins = wins or 0
    low, high = wilson(wins, total)
    return Rate(
        wins=wins,
        total=total,
        pct=round(100 * wins / total, 1),
        ci_low=round(100 * low, 1),
        ci_high=round(100 * high, 1),
    )
