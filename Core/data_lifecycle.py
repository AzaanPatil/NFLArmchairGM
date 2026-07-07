"""
League-year data lifecycle — Core/data_lifecycle.py

Implements the "tab per league year" model: each module keeps ONE live
snapshot (the current league year, kept fresh by the normal scrapers)
plus a growing set of frozen archives — one per past league year, never
touched again once written.

check_and_archive_rollover() is the rollover trigger. Call it at the
start of any refresh cycle, passing the state dict (module-owned,
persisted by the caller) and the files that represent "this league
year's snapshot" for that module. If the league year has advanced
since state was last saved:
  1. copy each current file into data/archive/<old_year>/ (frozen)
  2. write a _FROZEN.json marker (so accidental re-archival is a no-op)
  3. bump state["league_year"] to the new year
The live files themselves are left alone — the normal scrapers keep
writing them, now representing the NEW league year.

Usage:
    from Core.data_lifecycle import check_and_archive_rollover, load_archived_year

    state = check_and_archive_rollover(
        state,
        archive_root=Path("Market_IQ/data/archive"),
        current_files={"contracts": Path("Market_IQ/data/raw/contracts/all.csv")},
    )
    save_state(state)   # caller's own state persistence

    # Later, to inspect a frozen year:
    df = load_archived_year(Path("Market_IQ/data/archive"), 2026, "contracts")
"""

from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Optional

import pandas as pd

from Core.league_year import current_league_year, has_rolled_over


def _frozen_marker(archive_dir: Path) -> Path:
    return archive_dir / "_FROZEN.json"


def is_archived(archive_root: Path, year: int) -> bool:
    return _frozen_marker(archive_root / str(year)).exists()


def check_and_archive_rollover(
    state: dict,
    archive_root: Path,
    current_files: dict[str, Path],
    module_name: str = "",
) -> dict:
    """
    If the league year has advanced since `state["league_year"]`, freeze
    a snapshot of `current_files` under archive_root/<old_year>/ and bump
    state["league_year"]. Returns the (possibly updated) state dict —
    caller is responsible for persisting it.

    Idempotent: if the target archive already has a _FROZEN.json marker,
    re-running this is a no-op for that year (state is still advanced).
    """
    last_year = state.get("league_year")
    new_year = current_league_year()

    if last_year is None:
        # First time this module has ever run this check — nothing to
        # roll over FROM, just start tracking.
        state["league_year"] = new_year
        return state

    if not has_rolled_over(last_year):
        return state

    archive_dir = archive_root / str(last_year)
    if not _frozen_marker(archive_dir).exists():
        archive_dir.mkdir(parents=True, exist_ok=True)
        archived = []
        for label, path in current_files.items():
            path = Path(path)
            if path.exists():
                dest = archive_dir / path.name
                shutil.copy2(path, dest)
                archived.append(label)

        _frozen_marker(archive_dir).write_text(json.dumps({
            "league_year": last_year,
            "archived_at": datetime.now().isoformat(),
            "files": archived,
            "note": (
                f"Frozen snapshot of league year {last_year}"
                + (f" ({module_name})" if module_name else "")
                + ". This data is no longer updated — the live cache now "
                  f"represents league year {new_year}."
            ),
        }, indent=2))
        print(f"[LeagueYear] Rolled over {last_year} -> {new_year}"
              + (f" [{module_name}]" if module_name else "")
              + f". Archived snapshot -> {archive_dir}")

    state["league_year"] = new_year
    return state


def load_archived_year(
    archive_root: Path,
    year: int,
    filename_stem: str,
) -> pd.DataFrame:
    """
    Load a frozen file from an archived league year, e.g.
    load_archived_year(root, 2026, "all") -> archive_root/2026/all.csv
    """
    archive_dir = archive_root / str(year)
    matches = list(archive_dir.glob(f"{filename_stem}*.csv"))
    if not matches:
        raise FileNotFoundError(
            f"No archived '{filename_stem}' data for league year {year} "
            f"under {archive_dir}. Available years: "
            f"{sorted(p.name for p in archive_root.glob('*') if p.is_dir())}"
        )
    return pd.read_csv(matches[0])


def list_archived_years(archive_root: Path) -> list[int]:
    if not archive_root.exists():
        return []
    years = []
    for p in archive_root.iterdir():
        if p.is_dir() and _frozen_marker(p).exists():
            try:
                years.append(int(p.name))
            except ValueError:
                continue
    return sorted(years)
