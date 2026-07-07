"""
Core/cap_engine/contract_year.py — the per-year contract structure
everything else in cap_engine operates on.

ContractYear is one season's cap accounting line. PlayerContract is an
ordered sequence of them (including any void years) plus identity
fields. All dollar amounts are in $M, matching the rest of the project.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

GuaranteeType = Literal["full", "injury", "none"]


@dataclass
class ContractYear:
    """
    One season of a contract. `is_void_year=True` marks a year added
    purely to spread signing-bonus proration further — the player is
    never actually on the roster in that year; see PlayerContract's
    docstring for how void years generate dead money.
    """

    year: int
    base_salary: float = 0.0             # $M, real cash paid this year
    signing_bonus_proration: float = 0.0  # $M, this year's share of ALL bonuses ever prorated
    roster_bonus: float = 0.0
    workout_bonus: float = 0.0
    option_bonus_proration: float = 0.0
    guarantee_type: GuaranteeType = "none"
    is_void_year: bool = False

    @property
    def cap_hit(self) -> float:
        """Total cap charge for this year if the player is on the roster."""
        return round(
            self.base_salary
            + self.signing_bonus_proration
            + self.roster_bonus
            + self.workout_bonus
            + self.option_bonus_proration,
            4,
        )

    @property
    def unamortized_bonus(self) -> float:
        """The piece of this year's cap hit that would accelerate as dead money if cut/voided."""
        return round(self.signing_bonus_proration + self.option_bonus_proration, 4)


@dataclass
class PlayerContract:
    """
    A full contract as a sequence of ContractYears, including any void
    years tacked on purely to spread proration further.

    Void years mechanic: a team can prorate a signing bonus over up to
    5 years even if the player is realistically only going to play 2-3
    of them, by adding "void years" — contract years with $0 real
    salary that exist on paper only. When the contract ends (the player
    is cut, or the deal simply reaches its last REAL year and the void
    years trigger), all proration allocated to years at/after that
    point accelerates onto the cap at once — there's no post-June-1
    option for a contract voiding on its own terms, only for an active
    release decision. See dead_money.dead_money_if_contract_ends().
    """

    player_name: str
    team: str
    position: str
    signed_year: int
    years: list[ContractYear] = field(default_factory=list)

    def year(self, year: int) -> ContractYear | None:
        return next((y for y in self.years if y.year == year), None)

    def cap_hit(self, year: int) -> float:
        y = self.year(year)
        return y.cap_hit if y else 0.0

    def real_years(self) -> list[ContractYear]:
        """Years the player could actually be on the roster for (excludes void years)."""
        return [y for y in self.years if not y.is_void_year]

    def last_real_year(self) -> int | None:
        real = self.real_years()
        return max(y.year for y in real) if real else None

    def remaining_proration_from(self, year: int) -> float:
        """
        Sum of unamortized (signing + option) bonus proration for `year`
        and every later year on the deal, including void years. This is
        exactly what accelerates as dead money on a pre-June-1 cut, or
        when the contract voids at its natural end.
        """
        return round(sum(y.unamortized_bonus for y in self.years if y.year >= year), 4)

    def total_value(self) -> float:
        """Sum of real-year cap hits — a rough 'what this deal is worth' figure, not cash paid."""
        return round(sum(y.cap_hit for y in self.real_years()), 2)
