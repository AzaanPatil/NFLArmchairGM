"""
Core/players.py: one directory of NFL players, from nflverse (Phase 15.1).

nflverse (maintained by Lee Sharpe) publishes a players file that links
every player's ids across sites (PFR, ESPN, OTC, GSIS) and carries a
birth date. This project's other sources each use a different id:
trades carry PFR ids, the stats cache carries ESPN ids, contracts come
from OTC. This file joins them, and gives a real age on any date.

Why it exists: the ESPN stats scrape never filled in `age` (it's empty in
every row), so anything that needed a player's age from the stats cache,
like the trade valuer, silently skipped every player.

Cache: Core/data/players.csv, only the columns used here (the full file
is about 7.7 MB). It's refreshed when older than 30 days, like the other
nflverse loaders.

Usage:
    from Core.players import load_player_directory, age_on
    d = load_player_directory()
    p = d.find(pfr_id="MahoPa00")
    age_on(p["birth_date"], date(2022, 3, 16))
"""

from __future__ import annotations

import io
import math
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path

import pandas as pd
import requests

_NFLVERSE_URL = "https://github.com/nflverse/nflverse-data/releases/download/players/players.csv"
_CACHE_PATH = Path(__file__).parent / "data" / "players.csv"
_CACHE_MAX_AGE_DAYS = 30

COLUMNS = [
    "gsis_id", "display_name", "pfr_id", "espn_id", "otc_id", "birth_date",
    "position", "position_group", "rookie_season", "last_season", "latest_team",
    "draft_year", "draft_round", "draft_pick", "draft_team",
]
ID_COLUMNS = ("pfr_id", "espn_id", "otc_id", "gsis_id")


def _cache_is_fresh(path: Path) -> bool:
    if not path.exists():
        return False
    age = datetime.now() - datetime.fromtimestamp(path.stat().st_mtime)
    return age < timedelta(days=_CACHE_MAX_AGE_DAYS)


def download_players(force: bool = False, path: Path = _CACHE_PATH) -> pd.DataFrame:
    """Download (or load the cached) nflverse players file, trimmed to COLUMNS."""
    if not force and _cache_is_fresh(path):
        return pd.read_csv(path, dtype=str)
    try:
        r = requests.get(_NFLVERSE_URL, timeout=120)
        r.raise_for_status()
    except requests.RequestException:
        if path.exists():  # offline: an old copy beats no copy
            print(f"[players] Download failed; using the cached copy from {path}.")
            return pd.read_csv(path, dtype=str)
        raise
    df = pd.read_csv(io.BytesIO(r.content), dtype=str, low_memory=False)
    df = df[[c for c in COLUMNS if c in df.columns]]
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)
    print(f"[players] {len(df)} players cached ({df['birth_date'].notna().sum()} with a birth date).")
    return df


def load_players() -> pd.DataFrame:
    return download_players(force=False)


def clean_id(value) -> str | None:
    """Ids arrive as ints, floats ('2580.0') or strings; compare them as plain strings."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    text = str(value).strip()
    if not text or text.lower() == "nan":
        return None
    if text.endswith(".0") and text[:-2].isdigit():
        text = text[:-2]
    return text


def age_on(birth_date, on: date) -> float | None:
    """Age in years (with a fraction) on a date, or None without a usable birth date."""
    if birth_date is None or (isinstance(birth_date, float) and math.isnan(birth_date)):
        return None
    try:
        born = pd.Timestamp(birth_date).date()
    except (ValueError, TypeError):
        return None
    return round((on - born).days / 365.25, 2)


class PlayerDirectory:
    """Look a player up by any one of their ids."""

    def __init__(self, players_df: pd.DataFrame):
        self._by = {col: {} for col in ID_COLUMNS}
        records = players_df.to_dict("records")
        for rec in records:
            rec = {k: (None if isinstance(v, float) and math.isnan(v) else v) for k, v in rec.items()}
            for col in ID_COLUMNS:
                key = clean_id(rec.get(col))
                if key:
                    rec[col] = key
                    self._by[col].setdefault(key, rec)
        self.size = len(records)

    def find(self, pfr_id=None, espn_id=None, otc_id=None, gsis_id=None) -> dict | None:
        for col, value in (("pfr_id", pfr_id), ("espn_id", espn_id), ("otc_id", otc_id), ("gsis_id", gsis_id)):
            key = clean_id(value)
            if key and key in self._by[col]:
                return self._by[col][key]
        return None


@lru_cache(maxsize=1)
def load_player_directory() -> PlayerDirectory:
    return PlayerDirectory(load_players())
