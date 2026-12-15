"""Win rates and their 95% Wilson confidence interval (design: "api.stats").

The Wilson interval stays sensible for the small samples comps have: a 4-0 comp gets
51-100%, not the 100-100% a plain normal approximation would claim.
"""

from math import sqrt

from vct.api.schemas import Rate

Z = 1.96  # 95%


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
