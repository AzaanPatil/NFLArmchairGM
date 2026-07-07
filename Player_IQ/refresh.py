"""
Background full refresh — Player_IQ/refresh.py

Runs the expensive leg of keeping Player_IQ current: the ESPN stats
scrape (only re-fetches the in-progress season; historical seasons are
cached forever) plus a full model retrain against the latest OTC
contract history. Together these take ~20-30 minutes, so this is meant
to be launched as a DETACHED background process by
Core.startup.ensure_fresh_data rather than run inline in a CLI command.

Also archives the previous league year's model snapshot (see
Core.data_lifecycle) if a rollover happened since the last refresh, so
"what did the model say during the 2026 league year" stays answerable
after training moves on to 2027.

Safe to run directly / synchronously too:
    python -m Player_IQ.refresh
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

_DATA_DIR = Path(__file__).parent / "data"
_STATE_PATH = _DATA_DIR / "state.json"
_LOCK_PATH = _DATA_DIR / ".refresh.lock"
_ARCHIVE_ROOT = _DATA_DIR / "archive"
_MODEL_DIR = _DATA_DIR / "models"


def _load_state() -> dict:
    if _STATE_PATH.exists():
        try:
            return json.loads(_STATE_PATH.read_text())
        except Exception:
            pass
    return {}


def _save_state(state: dict) -> None:
    _DATA_DIR.mkdir(parents=True, exist_ok=True)
    _STATE_PATH.write_text(json.dumps(state, indent=2))


def run_full_refresh(start_year: int = 2015) -> None:
    from Player_IQ.data_scraping.scrape_player_stats import scrape_all_stats
    from Player_IQ.train import run_training
    from Core.league_year import current_stats_season
    from Core.data_lifecycle import check_and_archive_rollover

    state = _load_state()

    # Freeze last league year's model before retraining moves it forward
    state = check_and_archive_rollover(
        state,
        archive_root=_ARCHIVE_ROOT,
        current_files={
            "model": _MODEL_DIR / "value_model.joblib",
            "model_meta": _MODEL_DIR / "value_model_meta.json",
        },
        module_name="Player_IQ",
    )

    end_year = current_stats_season()
    print(f"[Player_IQ refresh] Scraping ESPN stats {start_year}-{end_year} "
          f"(only season {end_year} is re-checked for freshness)...")
    scrape_all_stats(start=start_year, end=end_year)

    print("[Player_IQ refresh] Retraining value model...")
    run_training()

    state["last_slow_refresh"] = datetime.now().isoformat()
    _save_state(state)

    if _LOCK_PATH.exists():
        _LOCK_PATH.unlink()

    print("[Player_IQ refresh] Done.")


if __name__ == "__main__":
    try:
        run_full_refresh()
    finally:
        # Always release the lock, even if the refresh raised partway through —
        # a stuck lock would silently block every future auto-refresh attempt.
        if _LOCK_PATH.exists():
            _LOCK_PATH.unlink()
