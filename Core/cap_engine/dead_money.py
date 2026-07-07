"""
Core/cap_engine/dead_money.py — dead money on cuts, trades, and void
years triggering.

Two independent components make up dead money, and they behave
differently under a cut:

  Bonus/option proration — the team already banked the cash-flow
    benefit of paying it up front, so whatever hasn't hit the cap yet
    ("unamortized") ACCELERATES when the player leaves. WHERE it lands
    depends on cut timing (see below).

  Guaranteed base salary — simply still owed in whatever year it was
    originally guaranteed for. It does NOT accelerate into the cut
    year; a 2027 guaranteed salary stays a 2027 cap charge whether or
    not the player is on the roster. Pre/post June-1 designation has
    no effect on this piece at all — only on proration timing.

Pre/post June-1 governs ONLY where proration acceleration lands:
  Pre-June-1 cut  : all unamortized proration hits `cut_year` immediately.
  Post-June-1 cut : `cut_year` keeps only its own year's proration (so
                     the team recognizes the full base-salary savings
                     right away); every later year's proration is
                     pushed entirely into `cut_year + 1` instead of
                     being spread further. Teams are limited to a small
                     number of these designations per year (a roster-
                     construction rule for the caller, not a property
                     of one contract — not enforced here).
  Trade           : modeled the same as a pre-June-1 cut (the common
                     case). Real CBA rules allow post-June-1
                     designations on some trades since 2012 — treated
                     as an edge case out of scope for this engine.
  Contract voids  : always full acceleration (like pre-June-1) — a
                     contract simply ending has no "release" to
                     designate, the charge lands in the last real year.
"""

from __future__ import annotations

from Core.cap_engine.contract_year import PlayerContract


def dead_money_if_cut(
    contract: PlayerContract,
    cut_year: int,
    post_june_1: bool = False,
) -> dict[int, float]:
    """Return {year: dead_money_amount} for releasing this player before `cut_year`'s season."""
    result: dict[int, float] = {}

    # Guaranteed base salary: stays in its own original year, unaffected
    # by pre/post June-1 — see module docstring.
    for y in contract.years:
        if y.year >= cut_year and y.guarantee_type == "full":
            result[y.year] = result.get(y.year, 0.0) + y.base_salary

    # Bonus/option proration: acceleration timing depends on designation.
    cut_year_entry = contract.year(cut_year)
    this_year_proration = cut_year_entry.unamortized_bonus if cut_year_entry else 0.0

    if not post_june_1:
        total_proration = contract.remaining_proration_from(cut_year)
        if total_proration > 0:
            result[cut_year] = result.get(cut_year, 0.0) + total_proration
    else:
        later_proration = round(contract.remaining_proration_from(cut_year) - this_year_proration, 4)
        if this_year_proration > 0:
            result[cut_year] = result.get(cut_year, 0.0) + this_year_proration
        if later_proration > 0:
            result[cut_year + 1] = result.get(cut_year + 1, 0.0) + later_proration

    return {y: round(v, 4) for y, v in result.items() if v > 0}


def cap_savings_if_cut(
    contract: PlayerContract,
    cut_year: int,
    post_june_1: bool = False,
) -> float:
    """How much cap space this move frees up in `cut_year` specifically (not later years)."""
    original = contract.cap_hit(cut_year)
    dead = dead_money_if_cut(contract, cut_year, post_june_1)
    return round(original - dead.get(cut_year, 0.0), 4)


def dead_money_if_traded(contract: PlayerContract, trade_year: int) -> dict[int, float]:
    """Trades are modeled as a pre-June-1 cut — see module docstring."""
    return dead_money_if_cut(contract, trade_year, post_june_1=False)


def dead_money_if_contract_ends(contract: PlayerContract) -> dict[int, float]:
    """
    Dead money when a contract simply reaches the end of its real
    years and any void years trigger — full proration acceleration in
    the last real year, no post-June-1 option (see module docstring).
    Guaranteed-base handling doesn't apply here: a contract that runs
    its course has no unpaid future-year guarantees left to trigger.
    """
    last = contract.last_real_year()
    if last is None:
        return {}
    total = contract.remaining_proration_from(last)
    return {last: total} if total > 0 else {}
