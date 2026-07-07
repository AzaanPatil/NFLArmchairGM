"""
rosters/cap_adapter.py — the only place Core.cap_engine's dataclasses
touch Django. Keeps the engine itself completely framework-agnostic
(per Phase 3's design), while giving RosterEntry.contract a clean
JSON<->PlayerContract round trip.
"""

from __future__ import annotations

from dataclasses import asdict

from Core.cap_engine.contract_year import ContractYear, PlayerContract
from Core.cap_engine.proration import prorate_signing_bonus


def contract_to_json(contract: PlayerContract) -> dict:
    return {
        "player_name": contract.player_name,
        "team": contract.team,
        "position": contract.position,
        "signed_year": contract.signed_year,
        "years": [asdict(y) for y in contract.years],
    }


def contract_from_json(data: dict) -> PlayerContract:
    return PlayerContract(
        player_name=data["player_name"],
        team=data["team"],
        position=data["position"],
        signed_year=data["signed_year"],
        years=[ContractYear(**y) for y in data["years"]],
    )


def synth_contract_from_aggregate(
    player_name: str,
    team: str,
    position: str,
    aav: float,
    years_remaining: int,
    signed_year: int,
    start_year: int,
    guaranteed: float = 0.0,
) -> PlayerContract:
    """
    Build a PlayerContract from Market_IQ's AGGREGATE current-contract
    data (content.Contract: total_value/aav/guaranteed/years_remaining,
    no true per-year breakdown).

    Every year's cap_hit is kept equal to `aav` (matching the real
    aggregate data), but each year is SPLIT into base_salary +
    signing_bonus_proration by treating the contract's total guaranteed
    money as if it were a signing bonus, prorated over min(years, 5).
    Without this, dead-money-on-cut would always be exactly zero for
    every seeded player (nothing to accelerate), which would make the
    release mechanic meaningless for anyone with real guaranteed money
    on their deal — e.g. a $64M-AAV, $182.8M-guaranteed QB should be
    expensive to cut, not free.

    Still a documented approximation, not the real contract structure
    — see Core/cap_engine/__init__.py's package docstring for why real
    per-year terms aren't available from the scraped data. Restructuring
    within a build works correctly going forward from this starting
    point regardless.
    """
    n = max(1, int(years_remaining or 1))
    total_value = round(float(aav) * n, 2)
    bonus_years = min(n, 5)
    guaranteed = min(max(float(guaranteed or 0), 0.0), total_value)
    proration = prorate_signing_bonus(guaranteed, bonus_years) if guaranteed > 0 else []

    years = []
    for i in range(n):
        this_proration = proration[i] if i < len(proration) else 0.0
        years.append(ContractYear(
            year=start_year + i,
            base_salary=round(float(aav) - this_proration, 4),
            signing_bonus_proration=this_proration,
        ))

    return PlayerContract(
        player_name=player_name, team=team, position=position,
        signed_year=int(signed_year or start_year), years=years,
    )
