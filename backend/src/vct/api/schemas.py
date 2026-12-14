"""Response models. They are the API's contract with the frontend and appear in /docs."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field


class EventRef(BaseModel):
    id: int
    name: str


class EventSummary(EventRef):
    region: str | None
    status: str | None = Field(description="upcoming / ongoing / completed")
    start_date: date | None
    end_date: date | None
    matches: int = Field(description="Matches the site has for the event")
    last_played_at: datetime | None


class MatchTeam(BaseModel):
    id: int
    name: str
    tag: str | None
    score: int | None = Field(description="Maps won in the series")


class MapScore(BaseModel):
    order: int = Field(description="Position in the series, 1-5")
    map_name: str
    team1_rounds: int
    team2_rounds: int
    winner_team_id: int | None


class MatchSummary(BaseModel):
    id: int = Field(description="vlr.gg match ID")
    event: EventRef
    stage: str | None
    series: str | None
    played_at: datetime | None
    best_of: int | None
    patch: str | None
    team1: MatchTeam | None
    team2: MatchTeam | None
    winner_team_id: int | None
    maps: list[MapScore]


class MatchList(BaseModel):
    total: int = Field(description="Matches matching the filters, ignoring limit/offset")
    limit: int
    offset: int
    items: list[MatchSummary]


class VetoStep(BaseModel):
    step: int
    team_id: int | None = Field(description="NULL for the decider")
    action: Literal["ban", "pick", "decider"]
    map_name: str


class MapSide(BaseModel):
    """One team on one map."""

    team_id: int
    won: bool
    agents: list[str] = Field(description="The team's comp, sorted alphabetically")
    archetype: str | None = Field(description="Role counts, e.g. 1D-2I-1C-1S")
    start_side: Literal["attack", "defense"] | None
    rounds_won: int
    rounds_won_attack: int | None
    rounds_won_defense: int | None
    rounds_won_ot: int | None


class MapDetail(MapScore):
    patch: str | None
    picked_by_team_id: int | None = Field(description="NULL for the decider")
    duration_seconds: int | None
    teams: list[MapSide] = Field(description="Team 1 first")


class PlayerLine(BaseModel):
    """A player's stats on the selected map, or across every map of the match.

    Across maps, counts are summed and rating, ACS, KAST, ADR and HS% are averaged
    weighted by each map's rounds.
    """

    player_id: int = Field(description="vlr.gg player ID")
    handle: str = Field(description="As shown in this match")
    agents: list[str] = Field(description="One per map, in map order")
    maps_played: int
    rating: float | None
    acs: int | None
    kills: int | None
    deaths: int | None
    assists: int | None
    kast: float | None = Field(description="Percent, 0-100")
    adr: float | None
    hs_pct: float | None = Field(description="Percent, 0-100")
    first_kills: int | None
    first_deaths: int | None


class Lineup(BaseModel):
    team_id: int
    players: list[PlayerLine] = Field(description="Highest ACS first")


class Round(BaseModel):
    round_number: int
    winner_team_id: int | None
    winner_side: Literal["attack", "defense"] | None
    win_type: str | None = Field(description="elim / boom / defuse / time")


class MatchDetail(BaseModel):
    id: int = Field(description="vlr.gg match ID")
    event: EventRef
    stage: str | None
    series: str | None
    played_at: datetime | None
    best_of: int | None
    patch: str | None
    team1: MatchTeam | None
    team2: MatchTeam | None
    winner_team_id: int | None
    veto: list[VetoStep]
    maps: list[MapDetail] = Field(description="Every map played, in order")
    selected_map: int | None = Field(description="The map the lineups are for; NULL = all")
    lineups: list[Lineup] = Field(description="Team 1 first")
    rounds: list[Round] | None = Field(description="Only when a map is selected")


class LastSync(BaseModel):
    """The last sync that finished and stored data (status success or partial)."""

    finished_at: datetime | None = Field(description="NULL if no sync has finished yet")
    status: Literal["success", "partial"] | None
    mode: str | None = Field(description="backfill or incremental")
    matches_fetched: int | None
