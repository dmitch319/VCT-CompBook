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


# ------------------------------------------------------------------------- /analysis


class Rate(BaseModel):
    """Wins out of a sample, with the 95% Wilson confidence interval. NULL if total is 0."""

    wins: int
    total: int = Field(description="Sample size")
    pct: float | None = Field(description="Percent, 0-100")
    ci_low: float | None = Field(description="Percent, 0-100")
    ci_high: float | None = Field(description="Percent, 0-100")


class CompRecord(BaseModel):
    """How a comp (or a group of comps) did. Each team on each map counts once, so a
    mirror (both teams on it) adds a win and a loss; vs_others leaves mirrors out."""

    maps: Rate = Field(description="Maps won, over every team-map")
    vs_others: Rate = Field(description="Maps won, leaving out mirrors")
    attack: Rate = Field(description="Attack rounds won, overtime not included")
    defense: Rate = Field(description="Defense rounds won, overtime not included")


class CompRow(CompRecord):
    map_name: str
    agents: list[str] = Field(description="Sorted alphabetically")
    archetype: str = Field(description="Role counts, e.g. 1D-2I-1C-1S")
    teams: int = Field(description="Teams that played it")


class CompList(BaseModel):
    team_maps: int = Field(description="Sample size: one per team per map played")
    min_maps: int
    hidden: int = Field(description="Comps left out for having fewer than min_maps maps")
    items: list[CompRow] = Field(description="Highest win rate first")


Role = Literal["Duelist", "Initiator", "Controller", "Sentinel"]


class ArchetypeRow(CompRecord):
    archetype: str = Field(description="Role counts, e.g. 1D-2I-1C-1S")
    teams: int = Field(description="Teams that played it")


class RoleCountRow(CompRecord):
    """Every comp with this many agents of one role, e.g. double controller."""

    role: Role
    count: int
    teams: int = Field(description="Teams that played it")


class ArchetypeList(BaseModel):
    team_maps: int = Field(description="Sample size: one per team per map played")
    role_counts: list[RoleCountRow] = Field(
        description="By role, then count. A comp is in one row per role."
    )
    archetypes: list[ArchetypeRow] = Field(description="Highest win rate first")


class TeamRow(CompRecord):
    team_id: int
    name: str
    tag: str | None


class TeamList(BaseModel):
    items: list[TeamRow] = Field(
        description="Best-proven first: by the low end of the win rate's confidence interval"
    )


class AgentColumn(BaseModel):
    key: str = Field(description="Map name or patch")
    team_maps: int = Field(description="One per team per map played")


class AgentRow(BaseModel):
    agent: str
    role: Role | None
    picks: int = Field(description="Team-maps with the agent")
    pick_rate: float = Field(description="Percent of team-maps, 0-100")
    maps: Rate = Field(description="Maps won with the agent")
    vs_others: Rate = Field(description="Maps won when the opponent didn't have the agent")
    cells: list[float] = Field(description="Pick rate per column, in the order of `columns`")


class AgentList(BaseModel):
    team_maps: int = Field(description="Sample size: one per team per map played")
    breakdown: Literal["map", "patch"]
    columns: list[AgentColumn] = Field(description="Maps by name, or patches newest first")
    items: list[AgentRow] = Field(description="Most picked first")


class SideRow(BaseModel):
    map_name: str
    maps: int = Field(description="Maps played")
    attack: Rate = Field(description="Rounds won by the attackers; the rest went to defense")


class SideList(BaseModel):
    overall: SideRow | None = Field(description="Every map together; NULL if there are none")
    items: list[SideRow] = Field(description="Most attack-sided first")


class MapOption(BaseModel):
    name: str
    maps: int


class PatchOption(BaseModel):
    patch: str
    maps: int


class AnalysisOptions(BaseModel):
    maps: list[MapOption] = Field(description="By name")
    patches: list[PatchOption] = Field(description="Newest first")
    maps_without_patch: int = Field(
        description="Maps vlr.gg shows no patch for; a patch filter leaves them out"
    )
