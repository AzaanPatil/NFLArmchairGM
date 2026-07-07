"""
"App open" auto-refresh hook — Core/startup.py

Call ensure_fresh_data() at the very top of any module's main() so
opening ANY CLI (Draft_IQ, Market_IQ, or Player_IQ) keeps the underlying
data current, without ever blocking on the expensive parts:

  FAST tier (few seconds to ~1 min): Market_IQ contracts + transactions.
  Runs synchronously if stale, using the same NFL-calendar interval as
  Market_IQ.scheduler (2h in free agency, 12h in season, 48h in the
  dead offseason, ...). Also runs the league-year rollover check, so a
  new league year gets last year's contract snapshot frozen before any
  new-year data starts landing in the live cache.

  SLOW tier (~20-30 min): ESPN stats scrape + Player_IQ model retrain.
  Far too slow to run inline, so when it's stale (weekly, or right
  after a league-year rollover) it's launched as a DETACHED background
  process — the CLI command you actually ran returns immediately, and
  the refreshed data/model are just there next time you open the app.
  A lock file stops a second one being launched while one is running.

Never raises: a network hiccup on startup should degrade to
stale-but-usable data, not crash whatever command the user was running.

Usage (top of any Module/main.py):
    from Core.startup import ensure_fresh_data
    ensure_fresh_data()
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

logger = logging.getLogger(__name__)

_PROJECT_ROOT = Path(__file__).parent.parent
_PLAYER_IQ_STATE = _PROJECT_ROOT / "Player_IQ" / "data" / "state.json"
_LOCK_PATH = _PROJECT_ROOT / "Player_IQ" / "data" / ".refresh.lock"
_REFRESH_LOG = _PROJECT_ROOT / "Player_IQ" / "data" / "refresh.log"

_SLOW_REFRESH_INTERVAL_DAYS = 7
_LOCK_STALE_HOURS = 3   # a lock older than this implies a crashed subprocess


# ---------------------------------------------------------------------------
# Fast tier: Market_IQ contracts + transactions
# ---------------------------------------------------------------------------

def _fast_refresh_if_stale(verbose: bool) -> dict:
    from Market_IQ.systems.updater import load_state, run_update
    from Core.league_year import nfl_update_interval_hours

    state = load_state()
    last_run = state.get("last_run", "")
    stale = True
    if last_run:
        try:
            age = datetime.now() - datetime.fromisoformat(last_run)
            stale = age > timedelta(hours=nfl_update_interval_hours())
        except Exception:
            stale = True

    if not stale:
        return {"fast_refreshed": False, "reason": "fresh"}

    if verbose:
        print("[Startup] Refreshing contracts + transactions...")
    try:
        run_update()
        return {"fast_refreshed": True}
    except Exception as e:
        logger.warning(f"[Startup] Fast refresh failed: {e}")
        if verbose:
            print(f"[Startup] Refresh failed ({e}); continuing with cached data.")
        return {"fast_refreshed": False, "error": str(e)}


# ---------------------------------------------------------------------------
# Slow tier: ESPN stats scrape + model retrain (background subprocess)
# ---------------------------------------------------------------------------

def _load_player_iq_state() -> dict:
    if _PLAYER_IQ_STATE.exists():
        try:
            return json.loads(_PLAYER_IQ_STATE.read_text())
        except Exception:
            pass
    return {}


def _lock_is_active() -> bool:
    if not _LOCK_PATH.exists():
        return False
    age_hours = (datetime.now().timestamp() - _LOCK_PATH.stat().st_mtime) / 3600
    return age_hours < _LOCK_STALE_HOURS


def _write_lock() -> None:
    _LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    _LOCK_PATH.write_text(json.dumps({
        "pid": os.getpid(),
        "started_at": datetime.now().isoformat(),
    }))


def _launch_background_refresh() -> None:
    _REFRESH_LOG.parent.mkdir(parents=True, exist_ok=True)
    creationflags = 0
    kwargs = {}
    if sys.platform == "win32":
        creationflags = subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS
        kwargs["creationflags"] = creationflags
    else:
        kwargs["start_new_session"] = True

    with open(_REFRESH_LOG, "a", encoding="utf-8") as logf:
        logf.write(f"\n=== Background refresh launched {datetime.now().isoformat()} ===\n")
        logf.flush()
        subprocess.Popen(
            [sys.executable, "-m", "Player_IQ.refresh"],
            stdout=logf,
            stderr=subprocess.STDOUT,
            cwd=str(_PROJECT_ROOT),
            close_fds=(sys.platform != "win32"),
            **kwargs,
        )


def _slow_refresh_if_stale(verbose: bool) -> dict:
    from Core.league_year import has_rolled_over

    state = _load_player_iq_state()
    rolled_over = has_rolled_over(state.get("league_year"))

    stale = rolled_over
    last = state.get("last_slow_refresh", "")
    if not stale:
        if not last:
            stale = True
        else:
            try:
                age = datetime.now() - datetime.fromisoformat(last)
                stale = age > timedelta(days=_SLOW_REFRESH_INTERVAL_DAYS)
            except Exception:
                stale = True

    if not stale:
        return {"slow_refresh_launched": False, "reason": "fresh"}

    if _lock_is_active():
        return {"slow_refresh_launched": False, "reason": "already running"}

    try:
        _write_lock()
        _launch_background_refresh()
    except Exception as e:
        logger.warning(f"[Startup] Could not launch background refresh: {e}")
        return {"slow_refresh_launched": False, "error": str(e)}

    if verbose:
        reason = "league year rolled over" if rolled_over else "stats look stale"
        print(f"[Startup] Player stats/model refresh needed ({reason}) — "
              "running in the background (ESPN scrape + retrain, ~20-30 min). "
              f"This won't block you; log: {_REFRESH_LOG}")
    return {"slow_refresh_launched": True}


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def ensure_fresh_data(fast: bool = True, slow: bool = True, verbose: bool = True) -> dict:
    """
    Call at the top of a CLI entrypoint's main(). Returns a small report
    dict; never raises — failures degrade to "keep using cached data".
    """
    report: dict = {}
    if fast:
        try:
            report.update(_fast_refresh_if_stale(verbose))
        except Exception as e:
            logger.warning(f"[Startup] Fast-tier check failed: {e}")
    if slow:
        try:
            report.update(_slow_refresh_if_stale(verbose))
        except Exception as e:
            logger.warning(f"[Startup] Slow-tier check failed: {e}")
    return report
