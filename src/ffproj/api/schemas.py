"""Pydantic request/response models (these also drive the OpenAPI docs at /docs)."""

from pydantic import BaseModel, Field


class Range(BaseModel):
    mean: float
    p10: float
    p50: float
    p90: float


class Projection(BaseModel):
    player_id: str
    name: str | None
    position: str
    team: str | None
    opponent: str | None
    season: int
    week: int
    mean: float
    quantiles: dict[str, float]  # "0.05" ... "0.95"


class GamePoints(BaseModel):
    season: int
    week: int
    opponent: str | None
    points: float


class PlayerDetail(BaseModel):
    projection: Projection | None
    upcoming: list[Projection]
    recent: list[GamePoints]


class PlayerHit(BaseModel):
    player_id: str
    name: str
    position: str
    team: str | None


class StartSit(BaseModel):
    week: int
    a: Projection
    b: Projection
    p_a: float
    p_b: float
    a_range: Range
    b_range: Range
    margin: Range
    n_sims: int


class TradeRequest(BaseModel):
    team_a: str
    team_b: str
    a_gives: list[str] = Field(min_length=1)
    b_gives: list[str] = Field(min_length=1)
    n_sims: int = Field(default=5000, ge=500, le=20000)


class TradeSide(BaseModel):
    team_id: str
    name: str
    ros_points_before: float
    ros_points_after: float
    ros_points_delta: float
    playoff_prob_before: float
    playoff_prob_after: float
    playoff_prob_delta: float
    champion_prob_before: float | None = None
    champion_prob_after: float | None = None


class TradeResult(BaseModel):
    team_a: TradeSide
    team_b: TradeSide
    weeks: list[int]
    n_sims: int


class TeamOdds(BaseModel):
    team_id: str
    name: str
    wins: int
    losses: int
    ties: int
    points_for: float
    playoff_prob: float
    first_seed_prob: float
    expected_wins: float
    expected_seed: float
    ros_points_mean: float
    seed_dist: list[float]
    finals_prob: float | None = None
    champion_prob: float | None = None


class PlayoffOdds(BaseModel):
    league: str
    season: int
    weeks_remaining: list[int]
    playoff_teams: int
    tiebreaker: str
    n_sims: int
    playoff_weeks: list[int] = []
    teams: list[TeamOdds]


class RosterPlayer(BaseModel):
    player_id: str
    name: str | None
    position: str | None
    team: str | None
    next_week_mean: float | None
    out_this_week: bool


class LeagueTeam(BaseModel):
    team_id: str
    name: str
    wins: int
    losses: int
    ties: int
    points_for: float
    roster: list[RosterPlayer]


class LeagueInfo(BaseModel):
    name: str
    season: int
    current_week: int
    regular_season_weeks: int
    playoff_teams: int
    slots: dict[str, int]
    teams: list[LeagueTeam]
    unmatched_players: list[dict]
    notes: list[str] = []


class Meta(BaseModel):
    season: int
    next_week: int
    model_version: str | None
    projections_updated: str | None
    league_configured: bool
