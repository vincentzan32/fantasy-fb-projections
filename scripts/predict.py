"""Write projections to the database (default: every remaining regular-season week).

Usage:
    python scripts/predict.py
    python scripts/predict.py --season 2026 --weeks 14 15
"""

import argparse

from ffproj.db.session import get_engine
from ffproj.models.predict import run


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--season", type=int)
    parser.add_argument("--weeks", type=int, nargs="+")
    args = parser.parse_args()
    books = run(get_engine(), args.season, args.weeks)
    for fmt, b in books.items():
        print(f"{fmt}:", {w: len(x) for w, x in b.items()}, "projections per week")
    fmt = "ppr" if "ppr" in books else next(iter(books))
    book = books[fmt]
    week = min(book)
    proj = book[week].reset_index()
    print(f"\nTop projections ({fmt}), week {week}")
    for pos in ["QB", "RB", "WR", "TE", "K", "DEF"]:
        top = proj[proj.position == pos].nlargest(5, "mean")
        print(f"\n{pos}")
        print(top[["player_name", "team", "opponent", "q0.10", "mean", "q0.90"]]
              .round(1).to_string(index=False))


if __name__ == "__main__":
    main()
