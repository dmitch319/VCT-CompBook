"""Should a scheduled check sync now? Decided from the database alone, so the workflow
can skip starting vlrggapi on days with no matches.

The workflow syncs nightly no matter what, and checks every few hours in between. A
check syncs when a tracked event has a match that may have just finished: one whose
listed start time has passed within LOOKBACK and that isn't parsed or excluded yet.
Match times come from the event's match list, which the nightly sync refreshes, so an
event's first match day is picked up from its first nightly sync on.
"""

from dataclasses import dataclass
from datetime import timedelta

from vct.db import Connection

# Long enough for a Bo5 that started just after the previous check, plus delays
LOOKBACK = timedelta(hours=24)


@dataclass(frozen=True)
class Due:
    due: bool
    reason: str


def sync_due(conn: Connection, lookback: timedelta = LOOKBACK) -> Due:
    row = conn.execute(
        """
        SELECT m.id, m.event_id, m.played_at, m.status
        FROM matches m
        JOIN events e ON e.id = m.event_id
        WHERE e.tracked AND m.parsed_at IS NULL
          AND NOT EXISTS (SELECT 1 FROM match_exclusions x WHERE x.match_id = m.id)
          AND (
            m.played_at BETWEEN now() - %(lookback)s AND now()
            -- No listed time (TBD): may be playing now, but only while the event runs
            OR (m.played_at IS NULL AND e.status = 'ongoing'
                AND lower(coalesce(m.status, '')) <> 'completed')
          )
        ORDER BY m.played_at NULLS LAST, m.id
        LIMIT 1
        """,
        {"lookback": lookback},
    ).fetchone()
    if row is None:
        return Due(False, f"no tracked match started in the last {_hours(lookback)}")
    when = row["played_at"].isoformat() if row["played_at"] else "no listed time"
    return Due(True, f"match {row['id']} (event {row['event_id']}, {when}) not stored yet")


def _hours(delta: timedelta) -> str:
    return f"{delta.total_seconds() / 3600:g}h"
