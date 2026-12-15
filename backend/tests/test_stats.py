"""Wilson intervals against published values."""

import pytest

from vct.api.stats import rate, wilson


@pytest.mark.parametrize(
    ("wins", "total", "low", "high"),
    [(4, 4, 0.510, 1.0), (0, 4, 0.0, 0.490), (5, 10, 0.237, 0.763), (55, 100, 0.452, 0.644)],
)
def test_wilson(wins: int, total: int, low: float, high: float) -> None:
    assert wilson(wins, total) == pytest.approx((low, high), abs=0.0005)


def test_rate_is_in_percent_and_null_without_a_sample() -> None:
    assert rate(2, 3).model_dump() == {
        "wins": 2, "total": 3, "pct": 66.7, "ci_low": 20.8, "ci_high": 93.9,
    }  # fmt: skip
    for wins, total in ((0, 0), (None, None)):
        r = rate(wins, total)
        assert (r.wins, r.total, r.pct, r.ci_low, r.ci_high) == (0, 0, None, None, None)
