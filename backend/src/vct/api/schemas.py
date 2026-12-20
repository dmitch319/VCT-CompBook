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
    key: str = Field(description="Map name or patch; 'none' for maps with no patch listed")
    team_maps: int = Field(description="One per team per map played")


class AgentRow(BaseModel):
    agent: str
    role: Role | None
    picked: Rate = Field(description="Team-maps with the agent, out of every team-map")
    maps: Rate = Field(description="Maps won with the agent")
    vs_others: Rate = Field(description="Maps won when the opponent didn't have the agent")
    cells: list[Rate] = Field(description="Pick rate per column, in the order of `columns`")


class AgentList(BaseModel):
    team_maps: int = Field(description="Sample size: one per team per map played")
    breakdown: Literal["map", "patch"]
    columns: list[AgentColumn] = Field(
        description="Maps by name, or patches newest first and then 'none'"
    )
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
    maps_without_patch: int = Field(description="Maps vlr.gg shows no patch for: patch=none")


class AdjustedCompRow(BaseModel):
    """What a comp adds on a map once team strength is taken out, next to its raw record."""

    map_name: str
    agents: list[str] = Field(description="Sorted alphabetically")
    archetype: str = Field(description="Role counts, e.g. 1D-2I-1C-1S")
    teams: int = Field(description="Teams that played it")
    maps: Rate = Field(description="Maps won, over every team-map: the raw win rate")
    expected: float = Field(
        description="Percent of those maps Elo alone expected its teams to win: the part of "
        "the raw rate that is team strength"
    )
    adjusted: float = Field(
        description="Predicted win percent between equally rated teams, against the map's "
        "average comp. Over 50 means the comp itself helps."
    )
    adjusted_low: float = Field(description="Low end of its 95% range")
    adjusted_high: float = Field(description="High end of its 95% range")


class ScoreDifference(BaseModel):
    """Log loss minus Elo's, per map. Negative is better than Elo."""

    mean: float
    ci_low: float = Field(description="95% bootstrap range, resampling whole matches")
    ci_high: float


class ModelScore(BaseModel):
    model: Literal["coin", "elo", "comps", "boosting"] = Field(
        description="Always 50%; team Elo alone; Elo and comps in a logistic regression (the "
        "model behind `items`); the same inputs in gradient boosting"
    )
    log_loss: float = Field(description="Lower is better; always saying 50% scores 0.693")
    brier: float = Field(description="Lower is better; always saying 50% scores 0.25")
    vs_elo: ScoreDifference | None


class CalibrationBin(BaseModel):
    """A group of maps with similar predictions, from the favourite's side."""

    predicted: float = Field(description="Average predicted win percent")
    actual: Rate = Field(description="How often those favourites won")


class ModelEvaluation(BaseModel):
    """Scores on events the models hadn't seen: each is predicted from earlier maps only."""

    events: int
    maps: int
    since: date = Field(description="The first held-out map")
    verdict: Literal["better", "unproven", "worse"] = Field(
        description="Whether knowing comps beat Elo alone; unproven if the 95% range of the "
        "difference includes zero"
    )
    models: list[ModelScore]
    calibration: list[CalibrationBin] = Field(description="Of the `comps` model")


class AdjustedCompList(BaseModel):
    trained_at: datetime | None = Field(description="NULL if no model has been trained")
    team_maps: int = Field(description="Sample size: one per team per map played")
    min_maps: int
    hidden: int = Field(description="Comps left out for having fewer than min_maps maps")
    items: list[AdjustedCompRow] = Field(description="Highest adjusted win rate first")
    evaluation: ModelEvaluation | None = Field(description="NULL without held-out events yet")


class TeamRating(BaseModel):
    team_id: int
    name: str
    tag: str | None
    elo: int = Field(description="1500 is average; 100 more wins about 64% of maps")
    maps: int
    last_played_at: datetime


class TeamRatingList(BaseModel):
    items: list[TeamRating] = Field(
        description="Strongest first: teams that played in the year before the newest map"
    )


# -------------------------------------------------------------------------- /players


class AgentMaps(BaseModel):
    agent: str
    maps: int


class PlayerRow(BaseModel):
    """A player's stats over the maps the filters select.

    vlr.gg leaves some stats out of some events (several Chinese ones have no rating), so each
    stat is averaged over the maps that have it, weighted by their rounds, and is NULL if
    those add up to fewer than min_rounds.
    """

    player_id: int = Field(description="vlr.gg player ID: one row per player, however renamed")
    handle: str = Field(description="Their latest handle")
    team: str = Field(description="The team they last played for, at the events selected")
    team_tag: str | None
    agents: list[AgentMaps] = Field(
        description="Every agent they played at the events selected, most maps first. "
        "Not narrowed by `agent`."
    )
    rounds: int = Field(description="Sample size: rounds in the maps counted")
    maps: int
    rating: float | None
    acs: int | None
    kills: int | None
    deaths: int | None
    assists: int | None
    kd: float | None = Field(description="Kills per death")
    kast: float | None = Field(description="Percent, 0-100")
    adr: float | None
    hs_pct: float | None = Field(description="Percent, 0-100")
    kpr: float | None = Field(description="Kills per round")
    apr: float | None = Field(description="Assists per round")
    fkpr: float | None = Field(description="First kills per round")
    fdpr: float | None = Field(description="First deaths per round")


class PlayerList(BaseModel):
    min_rounds: int
    hidden: int = Field(description="Players left out for having fewer than min_rounds rounds")
    agents: list[AgentMaps] = Field(
        description="Agents played at the events selected, by name, to filter by. "
        "`maps` counts each player on each map."
    )
    items: list[PlayerRow] = Field(
        description="Highest rating first; those without one last, by ACS"
    )
