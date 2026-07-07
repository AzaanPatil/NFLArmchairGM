"""
Core/cap_engine/franchise_tag.py — franchise and transition tag salary.

Real NFLPA methodology: average the top-5 (franchise) or top-10
(transition) CAP HITS at the position over the trailing 5 LEAGUE years,
each expressed as a % of that year's cap, then apply that average % to
the CURRENT year's cap. Consecutive-year franchise tags also carry a
120%-of-prior-year floor.

APPROXIMATION USED HERE: Market_IQ only has AAV-at-signing (via
Market_IQ.systems.market_value.build_benchmarks(), specifically
top5_avg/top10_avg) — not a true year-by-year cap-hit history — so
this uses the CURRENT top-5/top-10 AAV snapshot as a proxy for the
trailing-5-year cap-hit average. Directionally correct (same shape,
reuses the project's existing correct benchmark logic unmodified) but
not an exact reproduction of the real multi-year methodology. A more
faithful version would need real year-by-year cap-hit history, which
would require scraping OTC's per-player contract detail pages rather
than its position-summary pages.
"""

from __future__ import annotations

CONSECUTIVE_TAG_FLOOR_PCT = 1.20


def franchise_tag_salary(
    position: str,
    benchmarks: dict,
    prior_year_cap_number: float | None = None,
) -> dict:
    """
    benchmarks: output of Market_IQ.systems.market_value.build_benchmarks().
    prior_year_cap_number: this player's OWN cap hit last year, if this
    is a consecutive-year tag — triggers the 120% floor.

    Returns {"position", "tag_salary", "top5_avg", "consecutive_floor"}.
    """
    pos = position.upper()
    bm = benchmarks.get(pos)
    if not bm:
        raise ValueError(f"No contract benchmark data for position {pos}")

    top5_avg = bm["top5_avg"]
    floor = round(prior_year_cap_number * CONSECUTIVE_TAG_FLOOR_PCT, 2) if prior_year_cap_number else None
    tag = round(max(top5_avg, floor or 0.0), 2)

    return {
        "position": pos,
        "tag_salary": tag,
        "top5_avg": top5_avg,
        "consecutive_floor": floor,
    }


def transition_tag_salary(position: str, benchmarks: dict) -> float:
    """Transition tag = top-10 average, no consecutive-tag floor rule."""
    pos = position.upper()
    bm = benchmarks.get(pos)
    if not bm:
        raise ValueError(f"No contract benchmark data for position {pos}")
    return bm["top10_avg"]
