"""Write projections for a week to the database (default: the next unplayed week).

Usage:
    python scripts/predict.py
    python scripts/predict.py --season 2026 --week 14
"""

import argparse

from ffproj.db.session import get_engine
from ffproj.models.predict import run


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--season", type=int)
    parser.add_argument("--week", type=int)
    args = parser.parse_args()
    proj = run(get_engine(), args.season, args.week)
    season, week = int(proj["season"].iloc[0]), int(proj["week"].iloc[0])
    print(f"{len(proj)} projections for {season} week {week}")
    for pos in ["QB", "RB", "WR", "TE"]:
        top = proj[proj.position == pos].nlargest(5, "mean")
        print(f"\n{pos}")
        print(top[["player_name", "team", "opponent", "q0.10", "mean", "q0.90"]]
              .round(1).to_string(index=False))


if __name__ == "__main__":
    main()
