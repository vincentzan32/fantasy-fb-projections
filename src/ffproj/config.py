"""Central configuration: environment settings plus league scoring rules."""

from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
ARTIFACTS_DIR = DATA_DIR / "artifacts"
REPORTS_DIR = PROJECT_ROOT / "reports"

# Fantasy-relevant positions. Everything else is dropped at ingest.
POSITIONS = ("QB", "RB", "WR", "TE")

HISTORY_SEASONS = list(range(2018, 2026))  # 2018-2025: complete seasons for training/backtest


class ScoringRules(BaseModel):
    """Points per unit of each stat. Defaults are standard full PPR."""

    passing_yards: float = 0.04  # 1 pt / 25 yds
    passing_tds: float = 4.0
    passing_interceptions: float = -2.0
    passing_2pt_conversions: float = 2.0
    rushing_yards: float = 0.1
    rushing_tds: float = 6.0
    rushing_2pt_conversions: float = 2.0
    receptions: float = 1.0
    receiving_yards: float = 0.1
    receiving_tds: float = 6.0
    receiving_2pt_conversions: float = 2.0
    fumbles_lost: float = -2.0  # applied to rushing + receiving + sack fumbles lost
    special_teams_tds: float = 6.0
    fumble_recovery_tds: float = 6.0  # offensive player recovers a fumble for a TD


# The league's actual scoring (Sleeper "2026 Fantasy Full PPR"): standard full PPR except
# interceptions are -1. Stored fantasy points, the model and projections all use this.
LEAGUE_SCORING = ScoringRules(passing_interceptions=-1.0)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", extra="ignore")

    database_url: str = "postgresql+psycopg://ffproj:ffproj@localhost:5433/ffproj"
    test_database_url: str = "postgresql+psycopg://ffproj:ffproj@localhost:5433/ffproj_test"

    league_platform: str = "sleeper"  # "sleeper", "espn", or "demo"
    league_id: str = ""
    espn_s2: str = ""
    espn_swid: str = ""

    scoring: ScoringRules = LEAGUE_SCORING


@lru_cache
def get_settings() -> Settings:
    return Settings()
