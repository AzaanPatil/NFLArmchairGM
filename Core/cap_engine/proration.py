"""
Core/cap_engine/proration.py — signing/option bonus proration.

The CBA's core mechanic: a signing bonus is cash paid up front (usually
year 1) but its CAP charge is spread evenly across the contract —
capped at 5 years even if the deal is longer. A team can only exceed a
5-year spread by adding void years (see contract_year.py), which don't
change this function's rule, they just mean more contract years exist
for it to spread across.
"""

from __future__ import annotations

MAX_PRORATION_YEARS = 5


def prorate_signing_bonus(amount: float, contract_years: int) -> list[float]:
    """
    Spread `amount` evenly over min(contract_years, 5) years.

    Returns a list of per-year amounts, length = min(contract_years, 5).
    The last year absorbs any rounding remainder so the list sums back
    to exactly `amount`.

    >>> prorate_signing_bonus(25.0, 5)
    [5.0, 5.0, 5.0, 5.0, 5.0]
    >>> prorate_signing_bonus(25.0, 3)
    [8.3333, 8.3333, 8.3334]
    >>> prorate_signing_bonus(30.0, 7)   # capped at 5 years regardless of a 7-year deal
    [6.0, 6.0, 6.0, 6.0, 6.0]
    """
    if amount <= 0 or contract_years <= 0:
        return []

    n = min(contract_years, MAX_PRORATION_YEARS)
    per_year = round(amount / n, 4)
    amounts = [per_year] * n
    amounts[-1] = round(amount - per_year * (n - 1), 4)
    return amounts
