"""GET /events: the events the site has matches for, for the event filter."""

from fastapi import APIRouter

from vct.api.deps import Conn
from vct.api.routers.matches import VISIBLE
from vct.api.schemas import EventSummary

router = APIRouter(prefix="/events", tags=["events"])


@router.get("", response_model=list[EventSummary], summary="Events with matches, newest first")
def list_events(conn: Conn) -> list[EventSummary]:
    rows = conn.execute(
        f"""
        SELECT e.id, e.name, e.region, e.status, e.start_date, e.end_date,
               count(*) AS matches, max(m.played_at) AS last_played_at
        FROM matches m JOIN events e ON e.id = m.event_id
        WHERE {VISIBLE}
        GROUP BY e.id
        ORDER BY max(m.played_at) DESC NULLS LAST, e.id DESC
        """
    ).fetchall()
    return [EventSummary.model_validate(r) for r in rows]
