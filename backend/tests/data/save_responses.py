"""Save real vlrggapi responses for the tests, from raw_responses (never from vlr.gg).

    python tests/data/save_responses.py NAME EVENT_ID MATCH_ID [MATCH_ID ...]

Reads DATABASE_URL (normally your local database after a backfill) and writes
tests/data/NAME.json: every response a sync of those matches needs, as
[{endpoint, params, body}], latest successful response per request:

  - the /v2/events page that lists the event (whole page: real event names)
  - the event's match list, cut down to the chosen matches (rows kept as received)
  - the event's roster (/v2/event/{id}?include=teams)
  - each match's detail
  - every stored roster history of the teams in those matches; sync only asks for the
    ones it needs

Bodies are otherwise saved exactly as stored. Re-run it to refresh a scenario after
bumping the pinned vlrggapi commit.
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from vct.db import Connection, connect

DATA_DIR = Path(__file__).resolve().parent


def find_latest(conn: Connection, endpoint: str, params: dict[str, str]) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT endpoint, params, body FROM raw_responses
        WHERE endpoint = %s AND params = %s::jsonb AND status_code = 200 AND body IS NOT NULL
        ORDER BY fetched_at DESC, id DESC LIMIT 1
        """,
        (endpoint, json.dumps(params)),
    ).fetchone()
    return None if row is None else dict(row)


def latest(conn: Connection, endpoint: str, params: dict[str, str]) -> dict[str, Any]:
    row = find_latest(conn, endpoint, params)
    if row is None:
        raise SystemExit(f"no stored response for {endpoint} {params}")
    return row


def collect(conn: Connection, event_id: int, match_ids: list[int]) -> list[dict[str, Any]]:
    events = conn.execute(
        """
        SELECT endpoint, params, body FROM raw_responses
        WHERE endpoint = '/v2/events' AND status_code = 200
          AND body @? %s::jsonpath
        ORDER BY fetched_at DESC, id DESC LIMIT 1
        """,
        (f'$.data.segments[*] ? (@.event_id == "{event_id}")',),
    ).fetchone()
    if events is None:
        raise SystemExit(f"no stored /v2/events page lists event {event_id}")
    out = [dict(events)]

    listing = latest(conn, "/v2/events/matches", {"event_id": str(event_id)})
    wanted = {str(m) for m in match_ids}
    segments = listing["body"]["data"]["segments"]
    listing["body"]["data"]["segments"] = [s for s in segments if s.get("match_id") in wanted]
    missing = wanted - {s["match_id"] for s in listing["body"]["data"]["segments"]}
    if missing:
        raise SystemExit(f"not in event {event_id}'s match list: {sorted(missing)}")
    out.append(listing)

    roster_params = {"event_id": str(event_id), "include": "teams"}
    out.append(latest(conn, "/v2/event/{event_id}", roster_params))
    out += [latest(conn, "/v2/match/details", {"match_id": m}) for m in sorted(wanted)]

    teams = conn.execute(
        "SELECT DISTINCT unnest(ARRAY[team1_id, team2_id]) AS id FROM matches WHERE id = ANY(%s)",
        (match_ids,),
    ).fetchall()
    for team in sorted(t["id"] for t in teams if t["id"] is not None):
        roster = find_latest(conn, "/v2/team/{team_id}/roster", {"team_id": str(team)})
        if roster is not None:  # None: never needed, every player was on the event roster
            out.append(roster)
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("name")
    parser.add_argument("event_id", type=int)
    parser.add_argument("match_ids", type=int, nargs="+")
    args = parser.parse_args()
    with connect() as conn:
        responses = collect(conn, args.event_id, args.match_ids)
    path = DATA_DIR / f"{args.name}.json"
    path.write_text(json.dumps(responses, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {len(responses)} responses to {path}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
