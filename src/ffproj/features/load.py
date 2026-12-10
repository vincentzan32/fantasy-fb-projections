"""Read the tables feature engineering needs from Postgres into DataFrames."""

from dataclasses import dataclass
from functools import cached_property

import pandas as pd
from sqlalchemy import Engine

from ffproj.features.build import prepare_history


@dataclass
class Tables:
    player_weeks: pd.DataFrame
    snaps: pd.DataFrame
    games: pd.DataFrame
    players: pd.DataFrame
    roster_weeks: pd.DataFrame

    @cached_property
    def history(self) -> pd.DataFrame:
        return prepare_history(self.player_weeks, self.snaps)


def load_tables(engine: Engine) -> Tables:
    with engine.connect() as conn:
        return Tables(
            player_weeks=pd.read_sql("select * from player_weeks", conn),
            snaps=pd.read_sql("select player_id, game_id, offense_pct from snap_counts", conn),
            games=pd.read_sql("select * from games", conn),
            players=pd.read_sql("select * from players", conn),
            roster_weeks=pd.read_sql("select * from roster_weeks", conn),
        )
