"""Platform-agnostic league model. Sleeper/ESPN loaders (ffproj.ingest.league) build these."""

from dataclasses import dataclass, field

# Default starting lineup: 1 QB, 2 RB, 2 WR, 1 TE, 1 FLEX (RB/WR/TE), 1 K, 1 DST.
DEFAULT_SLOTS = {"QB": 1, "RB": 2, "WR": 2, "TE": 1, "FLEX": 1, "K": 1, "DEF": 1}

# Slot -> eligible positions.
SLOT_ELIGIBILITY = {
    "QB": {"QB"}, "RB": {"RB"}, "WR": {"WR"}, "TE": {"TE"},
    "FLEX": {"RB", "WR", "TE"}, "WRRB_FLEX": {"RB", "WR"}, "REC_FLEX": {"WR", "TE"},
    "SUPER_FLEX": {"QB", "RB", "WR", "TE"},
}

# Positions we don't model (kickers, team defenses): league-average normal distributions.
# They're identical for every team, so they add realistic matchup noise without bias.
UNMODELED_SLOTS = {"K": (8.0, 4.0), "DEF": (7.0, 5.5)}


@dataclass
class Team:
    team_id: str
    name: str
    player_ids: list[str]           # gsis ids of rostered players we can project
    wins: int = 0
    losses: int = 0
    ties: int = 0
    points_for: float = 0.0


@dataclass
class Matchup:
    week: int
    team_a: str
    team_b: str


@dataclass
class League:
    name: str
    season: int
    current_week: int               # first fantasy week not yet completed
    regular_season_weeks: int       # last week of the fantasy regular season
    playoff_teams: int
    teams: list[Team]
    schedule: list[Matchup]         # full regular-season schedule (past weeks are ignored)
    slots: dict = field(default_factory=lambda: dict(DEFAULT_SLOTS))
    tiebreaker: str = "points_for"  # "points_for" or "head_to_head"
    # Players ruled out (OUT / IR) for the current week only; later weeks assume they play.
    unavailable_now: set = field(default_factory=set)
    notes: list = field(default_factory=list)  # warnings, e.g. non-standard scoring
    # Fantasy playoff weeks, one per bracket round (empty = don't simulate the bracket).
    playoff_weeks: list = field(default_factory=list)
    # Real scores for completed playoff weeks: {(team_id, week): points}.
    actual_scores: dict = field(default_factory=dict)

    def team(self, team_id: str) -> Team:
        return next(t for t in self.teams if t.team_id == team_id)

    @property
    def remaining_weeks(self) -> list[int]:
        """Regular-season weeks still to play."""
        return list(range(self.current_week, self.regular_season_weeks + 1))

    @property
    def sim_weeks(self) -> list[int]:
        """Every week the simulator needs scores for: remaining regular season + playoffs
        not yet completed."""
        done = {w for (_, w) in self.actual_scores}
        po = [w for w in self.playoff_weeks if w >= self.current_week and w not in done]
        return self.remaining_weeks + [w for w in po if w not in self.remaining_weeks]
