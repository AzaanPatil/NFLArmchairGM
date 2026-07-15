"""
Game/schedule data — Coach_IQ/data_scraping/scrape_games.py

Downloads nflverse's games dataset (maintained by Lee Sharpe): every
NFL game from 1999 onward, with the exact head coach on each side and
the final score:

  game_id, season, game_type (REG/WC/DIV/CON/SB), week, away_team,
  away_score, home_team, home_score, result, away_coach, home_coach,
  plus scheduling/odds/weather columns this project doesn't use.

This is Coach_IQ's entire foundation: unlike GM tenure (Phase 9, 100%
hand-curated — no dataset existed), coach identity and win/loss/playoff
record need ZERO manual curation. away_coach/home_coach have no nulls
across the whole file, confirmed directly.

Cache: Coach_IQ/data/raw/games.csv, refreshed every 7 days (not the 30
draft_history/trades use) — scores update weekly all season, and a
mid-season coaching change needs to show up promptly, unlike those two
genuinely-static historical datasets.

Usage:
    from Coach_IQ.data_scraping.scrape_games import load_games
    df = load_games()          # downloads on first call
"""

from __future__ import annotations

import io
import logging
from datetime import datetime, timedelta
from pathlib import Path

import requests
import pandas as pd

logger = logging.getLogger(__name__)

_NFLVERSE_URL = (
    "https://github.com/nflverse/nflverse-data/releases/download/"
    "schedules/games.csv"
)
_CACHE_PATH = Path(__file__).parent.parent / "data" / "raw" / "games.csv"
_CACHE_MAX_AGE_DAYS = 7

def _cache_is_fresh() -> bool:
    if not _CACHE_PATH.exists():
        return False
    age = datetime.now() - datetime.fromtimestamp(_CACHE_PATH.stat().st_mtime)
    return age < timedelta(days=_CACHE_MAX_AGE_DAYS)

def download_games(force: bool = False) -> pd.DataFrame:
    """Download (or load cached) nflverse games, 1999-present."""
    if not force and _cache_is_fresh():
        df = pd.read_csv(_CACHE_PATH)
        print(f"[games] Loaded {len(df)} games from cache.")
        return df

    print(f"[games] Downloading {_NFLVERSE_URL} ...")
    r = requests.get(_NFLVERSE_URL, timeout=120)
    r.raise_for_status()
    df = pd.read_csv(io.BytesIO(r.content))

    _CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(_CACHE_PATH, index=False)
    print(f"[games] {len(df)} games "
          f"({int(df.season.min())}-{int(df.season.max())}) cached.")
    return df

def load_games() -> pd.DataFrame:
    """Load game history, downloading it on first use."""
    return download_games(force=False)

if __name__ == "__main__":
    download_games(force=True)
