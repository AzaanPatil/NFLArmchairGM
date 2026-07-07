"""
Core/cap_engine/team_cap_sheet.py — aggregates individual contracts
into one team's cap picture for a given year.

The "top-51 rule": during the offseason (roughly the start of the
league year through the last preseason cutdown), a team's cap number
only counts its 51 highest cap hits, even though the roster carries
more players. Once the regular-season 53-man roster is set, every
contract counts. This matters for roster construction: an offseason
minimum-salary signing can be nearly free against the cap if the team
already has 51+ higher cap hits, while the same signing during the
season counts in full.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from Core.cap_engine.contract_year import PlayerContract

TOP_51_COUNT = 51


@dataclass
class TeamCapSheet:
    """
    `contracts` should be ACTIVE roster contracts only (players still
    on the team). Dead money from players who've already been cut or
    traded away doesn't come from a PlayerContract in this list — the
    player isn't on the roster, so there's no "roster cap hit" to sum —
    it comes from calling dead_money.dead_money_if_cut()/
    dead_money_if_traded() for each departed player and summing the
    results for `year` into `dead_money_total`.
    """

    team: str
    year: int
    league_cap: float                # $M, this year's league-wide cap ceiling
    contracts: list[PlayerContract] = field(default_factory=list)
    dead_money_total: float = 0.0    # $M, sum of this year's dead money from departed players
    cap_carryover: float = 0.0        # $M, unused cap space rolled over from the prior league year

    def top51_number(self) -> float:
        """Offseason cap number: sum of the 51 highest active-roster cap hits."""
        hits = sorted((c.cap_hit(self.year) for c in self.contracts), reverse=True)
        return round(sum(hits[:TOP_51_COUNT]), 4)

    def full_roster_number(self) -> float:
        """In-season cap number: every active contract counts."""
        return round(sum(c.cap_hit(self.year) for c in self.contracts), 4)

    def cap_used(self, offseason: bool = True) -> float:
        base = self.top51_number() if offseason else self.full_roster_number()
        return round(base + self.dead_money_total, 4)

    def cap_space(self, offseason: bool = True) -> float:
        return round(self.league_cap + self.cap_carryover - self.cap_used(offseason), 4)
