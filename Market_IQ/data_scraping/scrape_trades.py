"""
Historical trade data — Market_IQ/data_scraping/scrape_trades.py

Downloads the nflverse trades dataset (maintained by Lee Sharpe): every
NFL trade from 2002 onward, one row per asset (player or pick) moved:

  trade_id, season, trade_date, gave, received, pick_season, pick_round,
  pick_number, conditional, pfr_id, pfr_name

Same rationale as Draft_IQ/data_scraping/scrape_draft_history.py: nflverse
republishes this as a clean CSV on GitHub releases, so one HTTP GET
replaces scraping Cloudflare-protected PFR transaction pages.

Cache: Market_IQ/data/raw/trades/trades.csv (refreshed if > 30 days old;
historical trades never change once recorded, but the current season's
in-progress rows do).

Usage:
    from Market_IQ.data_scraping.scrape_trades import load_trades
    df = load_trades()          # downloads on first call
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
    "trades/trades.csv"
)
_CACHE_PATH = Path(__file__).parent.parent / "data" / "raw" / "trades" / "trades.csv"
_CACHE_MAX_AGE_DAYS = 30

def _cache_is_fresh() -> bool:
    if not _CACHE_PATH.exists():
        return False
    age = datetime.now() - datetime.fromtimestamp(_CACHE_PATH.stat().st_mtime)
    return age < timedelta(days=_CACHE_MAX_AGE_DAYS)

def download_trades(force: bool = False) -> pd.DataFrame:
    """Download (or load cached) nflverse trades, 2002-present."""
    if not force and _cache_is_fresh():
        df = pd.read_csv(_CACHE_PATH)
        print(f"[trades] Loaded {len(df)} trade-asset rows from cache.")
        return df

    print(f"[trades] Downloading {_NFLVERSE_URL} ...")
    r = requests.get(_NFLVERSE_URL, timeout=120)
    r.raise_for_status()
    df = pd.read_csv(io.BytesIO(r.content))

    _CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(_CACHE_PATH, index=False)
    print(f"[trades] {len(df)} trade-asset rows "
          f"({int(df.season.min())}-{int(df.season.max())}) cached.")
    return df

def load_trades() -> pd.DataFrame:
    """Load trade history, downloading it on first use."""
    return download_trades(force=False)

if __name__ == "__main__":
    download_trades(force=True)
