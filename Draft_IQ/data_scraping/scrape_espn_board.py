"""
ESPN prospect big board — Draft_IQ/data_scraping/scrape_espn_board.py

Source: ESPN's public JSON draft API (credit ESPN wherever this data is
shown — see SOURCE_NAME / SOURCE_URL):

  .../seasons/{year}/draft/athletes?limit=1000   -> list of athlete refs
  .../seasons/{year}/draft/athletes/{id}         -> one prospect
  .../v2/colleges/{id}                           -> college name

A JSON API, so there's no HTML parsing and no Playwright (unlike the CBS
mock scraper in data_scraping_mock_drafts.py).

What we keep: FACTUAL fields only — name, position, college, height,
weight, ESPN's overall rank / position rank / grade, and a link back to
the ESPN player card. We deliberately do NOT store the `analysis` field:
that's ESPN analysts' written scouting reports (their copyrighted
prose); the frontend links to ESPN for it instead.

The board grows over the pre-draft season (2027 had 50 prospects in
early December 2026; the 2026 board finished at 689), so the cache
refreshes weekly. Past years' boards keep their pre-draft rankings,
which is what makes Phase 12.4's backtest possible.

Cache: Draft_IQ/data/raw/prospects/{year}.csv

Usage:
    from Draft_IQ.data_scraping.scrape_espn_board import load_board
    board = load_board(2027)     # downloads on first call / when stale
"""

from __future__ import annotations

import logging
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from Player_IQ.systems.age_curves import _normalise_pos

logger = logging.getLogger(__name__)

SOURCE_NAME = "ESPN"
SOURCE_URL = "https://www.espn.com/nfl/draft/"

_API = "https://sports.core.api.espn.com/v2"
_ATHLETES_URL = _API + "/sports/football/leagues/nfl/seasons/{year}/draft/athletes"
_COLLEGE_URL = _API + "/colleges/{college_id}"

_CACHE_DIR = Path(__file__).parent.parent / "data" / "raw" / "prospects"
_CACHE_MAX_AGE_DAYS = 7
_MAX_WORKERS = 8      # polite concurrency: ~700 small JSON requests per full board
_TIMEOUT = 30

# ESPN draft position codes that our shared position map
# (Player_IQ.systems.age_curves._POS_GROUP) doesn't already know.
_ESPN_POS_ALIASES = {"PK": "K"}

BOARD_COLUMNS = [
    "year", "espn_id", "name", "position", "position_group", "college",
    "height_in", "weight_lb", "overall_rank", "position_rank", "grade", "espn_url",
]


# ---------------------------------------------------------------------------
# Parsing (pure — unit-tested without the network)
# ---------------------------------------------------------------------------

def position_group(espn_position: str) -> str:
    """ESPN draft position code -> this project's canonical position group."""
    code = str(espn_position or "").strip().upper()
    return _normalise_pos(_ESPN_POS_ALIASES.get(code, code))


def _college_id(athlete: dict) -> str | None:
    ref = (athlete.get("college") or {}).get("$ref", "")
    m = re.search(r"/colleges/(\d+)", ref)
    return m.group(1) if m else None


def _attribute(athlete: dict, name: str) -> float | None:
    for attr in athlete.get("attributes") or []:
        if attr.get("name") == name:
            value = attr.get("value")
            # ESPN uses 0 for "not set" (e.g. speed=0 on every 2027 prospect),
            # and no real rank or grade is ever 0.
            return float(value) if value else None
    return None


def _player_card_url(athlete: dict) -> str:
    for link in athlete.get("links") or []:
        if "playercard" in (link.get("rel") or []) and link.get("href", "").startswith("http"):
            return link["href"]
    return ""


def parse_athlete(athlete: dict, year: int) -> dict:
    """One ESPN draft-athlete record -> one board row (factual fields only)."""
    position = ((athlete.get("position") or {}).get("abbreviation") or "").upper()
    rank = _attribute(athlete, "overall")
    pos_rank = _attribute(athlete, "rank")
    return {
        "year": year,
        "espn_id": str(athlete["id"]),
        "name": athlete.get("fullName") or athlete.get("displayName") or "",
        "position": position,
        "position_group": position_group(position),
        "college_id": _college_id(athlete),
        "height_in": athlete.get("height"),
        "weight_lb": athlete.get("weight"),
        "overall_rank": int(rank) if rank is not None else None,
        "position_rank": int(pos_rank) if pos_rank is not None else None,
        "grade": _attribute(athlete, "grade"),
        "espn_url": _player_card_url(athlete),
    }


def finalize_board(rows: list[dict], colleges: dict[str, str]) -> pd.DataFrame:
    """Attach college names, sort by ESPN overall rank (unranked last)."""
    df = pd.DataFrame(rows)
    if df.empty:
        return pd.DataFrame(columns=BOARD_COLUMNS)
    df["college"] = df["college_id"].map(lambda cid: colleges.get(cid, "") if cid else "")
    df["overall_rank"] = df["overall_rank"].astype("Int64")
    df["position_rank"] = df["position_rank"].astype("Int64")
    df = df.sort_values(["overall_rank", "name"], na_position="last").reset_index(drop=True)
    return df[BOARD_COLUMNS]


# ---------------------------------------------------------------------------
# Fetching
# ---------------------------------------------------------------------------

def _session() -> requests.Session:
    s = requests.Session()
    retry = Retry(total=4, backoff_factor=1.0, status_forcelist=(429, 500, 502, 503, 504))
    s.mount("https://", HTTPAdapter(max_retries=retry, pool_maxsize=_MAX_WORKERS))
    return s


def _get_json(session, url: str) -> dict:
    r = session.get(url, timeout=_TIMEOUT)
    r.raise_for_status()
    return r.json()


def fetch_board(year: int, session=None) -> pd.DataFrame:
    """Fetch the full ESPN board for a draft year straight from the API (no cache)."""
    session = session or _session()
    # Boards can exceed one 1000-item page (the 2023 board has 1,230
    # prospects), so walk every page.
    refs, page, page_count = [], 1, 1
    while page <= page_count:
        listing = _get_json(session, _ATHLETES_URL.format(year=year) + f"?limit=1000&page={page}")
        refs += [item["$ref"].replace("http://", "https://", 1) for item in listing.get("items", [])]
        page_count = listing.get("pageCount", 1)
        page += 1
    if len(refs) != listing.get("count", len(refs)):
        raise RuntimeError(f"ESPN {year} board: got {len(refs)} of {listing.get('count')} prospects")

    with ThreadPoolExecutor(max_workers=_MAX_WORKERS) as pool:
        athletes = list(pool.map(lambda url: _get_json(session, url), refs))
    rows = [parse_athlete(a, year) for a in athletes]

    college_ids = sorted({r["college_id"] for r in rows if r["college_id"]})
    with ThreadPoolExecutor(max_workers=_MAX_WORKERS) as pool:
        college_json = list(pool.map(
            lambda cid: _get_json(session, _COLLEGE_URL.format(college_id=cid)), college_ids))
    colleges = {cid: (c.get("name") or c.get("shortName") or "") for cid, c in zip(college_ids, college_json)}

    return finalize_board(rows, colleges)


# ---------------------------------------------------------------------------
# Cache layer (same freshness pattern as scrape_trades / scrape_games)
# ---------------------------------------------------------------------------

def _cache_path(year: int) -> Path:
    return _CACHE_DIR / f"{year}.csv"


def _cache_is_fresh(year: int) -> bool:
    path = _cache_path(year)
    if not path.exists():
        return False
    age = datetime.now() - datetime.fromtimestamp(path.stat().st_mtime)
    return age < timedelta(days=_CACHE_MAX_AGE_DAYS)


def download_board(year: int, force: bool = False) -> pd.DataFrame:
    """Download (or load cached) ESPN board for one draft year."""
    path = _cache_path(year)
    if not force and _cache_is_fresh(year):
        df = pd.read_csv(path, dtype={"espn_id": str, "college": str, "espn_url": str},
                         keep_default_na=False, na_values={"overall_rank": [""], "position_rank": [""],
                                                           "grade": [""], "height_in": [""], "weight_lb": [""]})
        df["overall_rank"] = df["overall_rank"].astype("Int64")
        df["position_rank"] = df["position_rank"].astype("Int64")
        print(f"[espn-board] {year}: loaded {len(df)} prospects from cache.")
        return df

    print(f"[espn-board] {year}: downloading from ESPN ...")
    df = fetch_board(year)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)
    print(f"[espn-board] {year}: {len(df)} prospects "
          f"({df['overall_rank'].notna().sum()} ranked) cached.")
    return df


def load_board(year: int) -> pd.DataFrame:
    """Load one draft year's ESPN board, downloading it when missing or stale."""
    return download_board(year, force=False)


# ---------------------------------------------------------------------------
# Official draft order (Phase 12.2)
# ---------------------------------------------------------------------------
# .../draft/rounds is EMPTY until ESPN publishes the order (it was empty
# for 2027 on 2026-12-06). Once it's published it lists every pick,
# compensatory picks included (the 2026 draft had 257), with the owning
# team as an ESPN team id and traded picks marked like tradeNote="From CLE".

_ROUNDS_URL = _API + "/sports/football/leagues/nfl/seasons/{year}/draft/rounds"
_TEAMS_URL = "https://site.api.espn.com/apis/site/v2/sports/football/nfl/teams"
_ORDER_CACHE_DIR = Path(__file__).parent.parent / "data" / "raw" / "draft_order"

ORDER_COLUMNS = [
    "overall", "round", "pick_in_round", "original_team", "current_team",
    "is_traded", "is_conditional", "note",
    "espn_id",   # the player taken at this pick; blank until the pick is made (Phase 12.4 backtest)
]


def parse_trade_note(note: str) -> str | None:
    """'From CLE' -> 'CLE' (the original owner, in ESPN's code), else None."""
    m = re.search(r"\bFrom\s+([A-Z]{2,3})\b", note or "")
    return m.group(1) if m else None


def parse_order(rounds_json: dict, team_codes: dict[str, str]) -> pd.DataFrame:
    """ESPN /draft/rounds payload -> one row per pick, in Core.franchise current codes."""
    from Core.franchise import current_team_code

    rows = []
    for rnd in rounds_json.get("items", []):
        for p in rnd.get("picks", []):
            team_id = re.search(r"/teams/(\d+)", (p.get("team") or {}).get("$ref", ""))
            current = team_codes[team_id.group(1)] if team_id else None
            if current is None:
                raise ValueError(f"ESPN pick {p.get('overall')} has no team")
            original_espn = parse_trade_note(p.get("tradeNote", ""))
            original = current_team_code(original_espn) if original_espn else current
            athlete = re.search(r"/athletes/(\d+)", (p.get("athlete") or {}).get("$ref", ""))
            rows.append({
                "overall": int(p["overall"]),
                "round": int(p["round"]),
                "pick_in_round": int(p["pick"]),
                "original_team": original,
                "current_team": current,
                "is_traded": bool(p.get("traded")) or original != current,
                "is_conditional": False,
                "note": p.get("tradeNote", "") or "",
                "espn_id": athlete.group(1) if athlete else "",
            })
    return pd.DataFrame(rows, columns=ORDER_COLUMNS).sort_values("overall").reset_index(drop=True)


def espn_team_codes(session=None) -> dict[str, str]:
    """ESPN team id -> Core.franchise current code ('28' -> 'WAS', '14' -> 'LA')."""
    from Core.franchise import current_team_code

    session = session or _session()
    data = _get_json(session, _TEAMS_URL)
    teams = [t["team"] for t in data["sports"][0]["leagues"][0]["teams"]]
    return {str(t["id"]): current_team_code(t["abbreviation"]) for t in teams}


def fetch_espn_order(year: int, session=None) -> pd.DataFrame:
    """ESPN's official order for `year`, or an empty frame if it isn't published yet."""
    session = session or _session()
    rounds_json = _get_json(session, _ROUNDS_URL.format(year=year))
    if not rounds_json.get("items"):
        return pd.DataFrame(columns=ORDER_COLUMNS)
    return parse_order(rounds_json, espn_team_codes(session))


def load_espn_order(year: int, force: bool = False) -> pd.DataFrame:
    """Cached for 7 days. An unpublished (empty) order is never cached, so it's re-checked each run."""
    path = _ORDER_CACHE_DIR / f"{year}_espn.csv"
    if not force and path.exists() and \
            datetime.now() - datetime.fromtimestamp(path.stat().st_mtime) < timedelta(days=_CACHE_MAX_AGE_DAYS):
        return pd.read_csv(path, keep_default_na=False, dtype={"note": str, "espn_id": str})

    order = fetch_espn_order(year)
    if not order.empty:
        path.parent.mkdir(parents=True, exist_ok=True)
        order.to_csv(path, index=False)
    print(f"[espn-order] {year}: " + (f"{len(order)} picks published." if len(order) else "not published yet."))
    return order


def upcoming_draft_year(today: datetime | None = None) -> int:
    """The next NFL Draft's year: drafts run in late April, so May onward looks ahead a year."""
    today = today or datetime.now()
    return today.year + 1 if today.month >= 5 else today.year


if __name__ == "__main__":
    import sys
    download_board(int(sys.argv[1]) if len(sys.argv) > 1 else upcoming_draft_year(), force=True)
