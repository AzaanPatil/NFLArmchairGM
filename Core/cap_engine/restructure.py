"""
Core/cap_engine/restructure.py — the classic "kick the can down the
road" move: convert already-committed base salary into a new signing
bonus, which re-prorates it over the remaining years of the deal
(capped at 5). This lowers the CURRENT year's cap hit but raises every
future year's dead-money exposure if the player is ever cut, since
there's now more unamortized proration on the books.

Only how MUCH to restructure is a judgment call for the caller — this
module doesn't enforce that the converted amount must already be
guaranteed (real teams generally only restructure guaranteed money,
since converting non-guaranteed base into a bonus effectively
guarantees it, but that's a team decision, not a hard CBA rule).
"""

from __future__ import annotations

from dataclasses import replace

from Core.cap_engine.contract_year import ContractYear, PlayerContract
from Core.cap_engine.proration import prorate_signing_bonus


def restructure_contract(
    contract: PlayerContract,
    year: int,
    amount_to_convert: float,
) -> PlayerContract:
    """
    Return a NEW PlayerContract (the input is left untouched) with
    `amount_to_convert` moved from `year`'s base salary into a new
    signing bonus, prorated over the years from `year` through the end
    of the deal — real or void — capped at 5.
    """
    target = contract.year(year)
    if target is None:
        raise ValueError(f"{contract.player_name} has no contract year {year}")
    if amount_to_convert <= 0:
        raise ValueError("amount_to_convert must be positive")
    if amount_to_convert > target.base_salary:
        raise ValueError(
            f"Cannot convert ${amount_to_convert}M in {year} — "
            f"only ${target.base_salary}M base salary that year"
        )

    spread_years = sorted(y.year for y in contract.years if y.year >= year)[:5]
    new_proration = dict(zip(spread_years, prorate_signing_bonus(amount_to_convert, len(spread_years))))

    new_years = []
    for y in contract.years:
        added = new_proration.get(y.year, 0.0)
        if y.year == year:
            new_years.append(replace(
                y,
                base_salary=round(y.base_salary - amount_to_convert, 4),
                signing_bonus_proration=round(y.signing_bonus_proration + added, 4),
            ))
        elif added:
            new_years.append(replace(y, signing_bonus_proration=round(y.signing_bonus_proration + added, 4)))
        else:
            new_years.append(y)

    return replace(contract, years=new_years)


def restructure_with_void_years(
    contract: PlayerContract,
    year: int,
    amount_to_convert: float,
    added_void_years: int,
) -> PlayerContract:
    """
    Like restructure_contract, but first extends the deal with
    `added_void_years` empty ($0 base salary) years so the new bonus
    can spread over a full 5-year window even when fewer than 5 real
    years remain. The natural CBA cap on proration is still 5 years
    total — adding more than needed just adds years nothing prorates
    into.
    """
    last_year = max(y.year for y in contract.years)
    void_years = [
        ContractYear(year=last_year + i, base_salary=0.0, is_void_year=True)
        for i in range(1, added_void_years + 1)
    ]
    extended = replace(contract, years=[*contract.years, *void_years])
    return restructure_contract(extended, year, amount_to_convert)
