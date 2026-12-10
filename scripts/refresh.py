"""Weekly refresh job: pull the latest nflverse data, optionally retrain, re-project.

Run on a schedule (Railway cron, e.g. Tuesdays 12:00 UTC after Monday Night Football):
    python scripts/refresh.py            # ingest current season + projections
    python scripts/refresh.py --retrain  # also rebuild features and refit the model
"""

import argparse
import logging
import subprocess
import sys
from pathlib import Path

import nflreadpy as nfl

from ffproj.db.session import get_engine
from ffproj.models.predict import run as run_predictions

SCRIPTS = Path(__file__).resolve().parent


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser()
    parser.add_argument("--retrain", action="store_true")
    args = parser.parse_args()

    season = nfl.get_current_season()
    # Only the in-progress season changes week to week; history stays cached.
    subprocess.run([sys.executable, str(SCRIPTS / "ingest.py"), "--seasons", str(season),
                    "--refresh-current"], check=True)
    if args.retrain:
        subprocess.run([sys.executable, str(SCRIPTS / "build_features.py")], check=True)
        subprocess.run([sys.executable, str(SCRIPTS / "train.py")], check=True)
    books = run_predictions(get_engine())
    for fmt, book in books.items():
        print(f"projections written ({fmt}):", {w: len(b) for w, b in book.items()})


if __name__ == "__main__":
    main()
