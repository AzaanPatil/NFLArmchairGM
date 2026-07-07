"""
NFL league-year calendar — Core/league_year.py

The "league year" (used for cap, free agency, and contract-signing
accounting) is NOT the calendar year: it turns over in mid-March, days
before that year's free agency opens. A contract signed on March 20,
2027 belongs to league year 2027; one signed on March 5, 2027 still
belongs to league year 2026.

The exact turnover date shifts by a day or two year to year (it's set
by the new CBA calendar, historically ~March 12-13). LEAGUE_YEAR_START_DAY
is a fixed approximation — update it if the real date drifts further.
"""

from __future__ import annotations

from datetime import date

LEAGUE_YEAR_START_MONTH = 3
LEAGUE_YEAR_START_DAY = 12


def current_league_year(today: date | None = None) -> int:
    """The league year in effect on `today` (defaults to real today)."""
    today = today or date.today()
    cutoff = date(today.year, LEAGUE_YEAR_START_MONTH, LEAGUE_YEAR_START_DAY)
    return today.year if today >= cutoff else today.year - 1


def league_year_start(year: int) -> date:
    """The calendar date league year `year` begins."""
    return date(year, LEAGUE_YEAR_START_MONTH, LEAGUE_YEAR_START_DAY)


def has_rolled_over(last_known_year: int | None, today: date | None = None) -> bool:
    """True if the current league year is newer than the last one we tracked."""
    if last_known_year is None:
        return False   # first run — nothing to roll over FROM
    return current_league_year(today) > last_known_year


def current_stats_season(today: date | None = None) -> int:
    """
    The NFL season most recently played or completed (distinct from
    league year — a season "Y" runs September(Y) through February(Y+1),
    covering playoffs/Super Bowl. Used to pick the right "end year" for
    stat scrapers, independent of the March cap/free-agency cutover.
    """
    today = today or date.today()
    return today.year if today.month >= 9 else today.year - 1


def nfl_update_interval_hours(today: date | None = None) -> int:
    """
    How often Market_IQ-style data should refresh, NFL-calendar aware.
    Shared by Market_IQ.scheduler (long-running watcher) and
    Core.startup (on-open refresh) so the two never drift apart.
    """
    today = today or date.today()
    m, d = today.month, today.day

    if m == 3 or (m == 4 and d <= 15):     # Free agency
        return 2
    if (m == 4 and d >= 20) or (m == 5 and d <= 5):   # Draft week
        return 4
    if m in (9, 10, 11, 12, 1):             # Regular season + playoffs
        return 12
    if m in (7, 8):                          # Training camp
        return 24
    return 48                                 # Dead offseason
