"""
Historical draft data — Draft_IQ/data_scraping/scrape_draft_history.py

Downloads the nflverse draft_picks dataset: every NFL draft pick from
1980 onward with Pro Football Reference career outcomes attached:

  season, round, pick, team, pfr_player_name, position, college, hof,
  age, to (final season), allpro (1st-team All-Pro selections),
  probowls, seasons_started, w_av (weighted career Approximate Value),
  car_av, dr_av, games, plus counting stats.

nflverse republishes PFR's data as a clean CSV on GitHub releases, so
one HTTP GET replaces scraping 46 Cloudflare-protected pages.

Cache: Draft_IQ/data/raw/draft_history.csv (refreshed if > 30 days old;
career AV moves slowly).

Usage:
    from Draft_IQ.data_scraping.scrape_draft_history import load_draft_history
    df = load_draft_history()          # downloads on first call
"""

from __future__ import annotations

import io
import sys
import logging
from datetime import datetime, timedelta
from pathlib import Path

import requests
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

logger = logging.getLogger(__name__)

_NFLVERSE_URL = (
    "https://github.com/nflverse/nflverse-data/releases/download/"
    "draft_picks/draft_picks.csv"
)
_CACHE_PATH = Path(__file__).parent.parent / "data" / "raw" / "draft_history.csv"
_CACHE_MAX_AGE_DAYS = 30


def _cache_is_fresh() -> bool:
    if not _CACHE_PATH.exists():
        return False
    age = datetime.now() - datetime.fromtimestamp(_CACHE_PATH.stat().st_mtime)
    return age < timedelta(days=_CACHE_MAX_AGE_DAYS)


def download_draft_history(force: bool = False) -> pd.DataFrame:
    """Download (or load cached) nflverse draft picks, 1980-present."""
    if not force and _cache_is_fresh():
        df = pd.read_csv(_CACHE_PATH)
        print(f"[draft history] Loaded {len(df)} picks from cache.")
        return df

    print(f"[draft history] Downloading {_NFLVERSE_URL} ...")
    r = requests.get(_NFLVERSE_URL, timeout=120)
    r.raise_for_status()
    df = pd.read_csv(io.BytesIO(r.content))

    _CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(_CACHE_PATH, index=False)
    print(f"[draft history] {len(df)} picks "
          f"({int(df.season.min())}-{int(df.season.max())}) cached.")
    return df


def load_draft_history() -> pd.DataFrame:
    """Load the draft history, downloading it on first use."""
    return download_draft_history(force=False)


if __name__ == "__main__":
    download_draft_history(force=True)
