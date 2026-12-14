"""GET /meta/last-sync: when the data was last updated, for the site's footer."""

from fastapi import APIRouter

from vct.api.deps import Conn
from vct.api.schemas import LastSync

router = APIRouter(prefix="/meta", tags=["meta"])


@router.get("/last-sync", response_model=LastSync, summary="When the data was last updated")
def last_sync(conn: Conn) -> LastSync:
    # A failed run stored nothing new, and a running one hasn't finished: skip both
    row = conn.execute(
        """
        SELECT finished_at, status, details->>'mode' AS mode, matches_fetched
        FROM sync_runs
        WHERE command = 'sync' AND finished_at IS NOT NULL
          AND status IN ('success', 'partial')
        ORDER BY finished_at DESC
        LIMIT 1
        """
    ).fetchone()
    if row is None:
        return LastSync(finished_at=None, status=None, mode=None, matches_fetched=None)
    return LastSync(
        finished_at=row["finished_at"],
        status=row["status"],
        mode=row["mode"] or "backfill",
        matches_fetched=row["matches_fetched"],
    )
