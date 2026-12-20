"""Every map the site shows, oldest first: what the ratings and models learn from."""

from dataclasses import dataclass
from datetime import datetime

from vct.api.routers.matches import VISIBLE
from vct.db import Connection


@dataclass(frozen=True)
class Side:
    team_id: int
    rounds: int
    agents: tuple[str, ...]  # in comp_key order
    archetype: str


@dataclass(frozen=True)
class PlayedMap:
    match_id: int
    event_id: int
    played_at: datetime
    map_name: str
    patch: str | None
    team1: Side
    team2: Side
    team1_won: bool

    @property
    def full_comps(self) -> bool:
        """Five agents with known roles on both teams, as the rest of the analysis needs."""
        return all(len(s.agents) == 5 and "?" not in s.archetype for s in (self.team1, self.team2))


_FROM = f"""
    FROM maps mp
    JOIN matches m ON m.id = mp.match_id
    JOIN events e ON e.id = m.event_id
    JOIN team_maps a ON a.map_id = mp.id AND a.team_id = m.team1_id
    JOIN team_maps b ON b.map_id = mp.id AND b.team_id = m.team2_id
    WHERE {VISIBLE} AND m.played_at IS NOT NULL AND a.won <> b.won
"""


def load_maps(conn: Connection) -> list[PlayedMap]:
    rows = conn.execute(
        f"""
        SELECT m.id AS match_id, m.event_id, m.played_at, mp.map_name,
               coalesce(mp.patch, m.patch) AS patch, a.won,
               a.team_id AS team1, a.rounds_won AS rounds1, a.comp_key AS comp1,
               a.archetype AS archetype1,
               b.team_id AS team2, b.rounds_won AS rounds2, b.comp_key AS comp2,
               b.archetype AS archetype2
        {_FROM}
        ORDER BY m.played_at, m.id, mp.map_order
        """
    ).fetchall()

    def side(r: dict[str, object], n: int) -> Side:
        comp = r[f"comp{n}"]
        return Side(
            team_id=int(str(r[f"team{n}"])),
            rounds=int(str(r[f"rounds{n}"])),
            agents=tuple(str(comp).split(",")) if comp else (),
            archetype=str(r[f"archetype{n}"] or "?"),
        )

    return [
        PlayedMap(
            match_id=r["match_id"],
            event_id=r["event_id"],
            played_at=r["played_at"],
            map_name=r["map_name"],
            patch=r["patch"],
            team1=side(r, 1),
            team2=side(r, 2),
            team1_won=r["won"],
        )
        for r in rows
    ]


def fingerprint(conn: Connection) -> str:
    """Changes when a match is stored, parsed again, excluded or untracked, or a comp changes."""
    row = conn.execute(
        f"""
        SELECT count(*) AS n, max(m.parsed_at) AS parsed_at,
               sum(hashtext(concat_ws('|', mp.id, a.comp_key, a.archetype, b.comp_key,
                                      b.archetype))) AS comps
        {_FROM}
        """
    ).fetchone()
    assert row is not None
    return f"{row['n']} maps, parsed {row['parsed_at']}, comps {row['comps']}"
