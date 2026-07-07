"""
tests/test_cap_engine.py

Every expected value below is hand-computed in the comment above its
assertion, not just "whatever the code currently returns" — this is
the authoritative correctness check for Core/cap_engine (see that
package's module docstring for why real-world validation data turned
out too disputed to rely on for exact figures).
"""

from Core.cap_engine.contract_year import ContractYear, PlayerContract
from Core.cap_engine.proration import prorate_signing_bonus
from Core.cap_engine.dead_money import (
    dead_money_if_cut,
    cap_savings_if_cut,
    dead_money_if_traded,
    dead_money_if_contract_ends,
)
from Core.cap_engine.restructure import restructure_contract, restructure_with_void_years
from Core.cap_engine.team_cap_sheet import TeamCapSheet
from Core.cap_engine.franchise_tag import franchise_tag_salary, transition_tag_salary

import pytest


# ---------------------------------------------------------------------------
# Proration
# ---------------------------------------------------------------------------

def test_proration_even_5_year_split():
    assert prorate_signing_bonus(25.0, 5) == [5.0, 5.0, 5.0, 5.0, 5.0]


def test_proration_uneven_split_absorbs_rounding_in_last_year():
    # 25/3 = 8.3333...; first two years round to 8.3333, last year takes
    # the remainder so the total still sums to exactly 25.0.
    result = prorate_signing_bonus(25.0, 3)
    assert result == [8.3333, 8.3333, 8.3334]
    assert round(sum(result), 4) == 25.0


def test_proration_capped_at_5_years_even_on_a_longer_deal():
    # A 7-year contract still only prorates over 5 years by rule.
    assert prorate_signing_bonus(30.0, 7) == [6.0, 6.0, 6.0, 6.0, 6.0]


def test_proration_zero_or_negative_inputs_return_empty():
    assert prorate_signing_bonus(0, 5) == []
    assert prorate_signing_bonus(10, 0) == []


# ---------------------------------------------------------------------------
# Test fixtures
# ---------------------------------------------------------------------------

def _clean_contract() -> PlayerContract:
    """5-year deal, $25M bonus @ $5M/yr proration, no guarantees — isolates proration math."""
    base = [3.0, 5.0, 7.0, 9.0, 11.0]
    return PlayerContract(
        player_name="Test Player", team="TST", position="WR", signed_year=2020,
        years=[
            ContractYear(year=2020 + i, base_salary=base[i], signing_bonus_proration=5.0)
            for i in range(5)
        ],
    )


def _guaranteed_contract() -> PlayerContract:
    """3-year deal, $12M bonus @ $4M/yr, years 2 and 3 fully guaranteed base."""
    return PlayerContract(
        player_name="Guaranteed Guy", team="TST", position="QB", signed_year=2020,
        years=[
            ContractYear(year=2020, base_salary=2.0, signing_bonus_proration=4.0, guarantee_type="none"),
            ContractYear(year=2021, base_salary=3.0, signing_bonus_proration=4.0, guarantee_type="full"),
            ContractYear(year=2022, base_salary=4.0, signing_bonus_proration=4.0, guarantee_type="full"),
        ],
    )


# ---------------------------------------------------------------------------
# ContractYear / PlayerContract basics
# ---------------------------------------------------------------------------

def test_cap_hit_and_remaining_proration():
    c = _clean_contract()
    # 2022: base 7.0 + proration 5.0
    assert c.cap_hit(2022) == 12.0
    # remaining proration from 2022 = 2022+2023+2024 = 5+5+5
    assert c.remaining_proration_from(2022) == 15.0


# ---------------------------------------------------------------------------
# Dead money: proration-only contract (no guarantees)
# ---------------------------------------------------------------------------

def test_dead_money_pre_june_1_all_hits_cut_year():
    c = _clean_contract()
    dead = dead_money_if_cut(c, 2022, post_june_1=False)
    assert dead == {2022: 15.0}
    # cap_hit(2022)=12.0, dead=15.0 -> cutting COSTS 3.0 of cap space here,
    # a real (if counter-intuitive) outcome when unamortized bonus exceeds
    # the current year's own cap hit.
    assert cap_savings_if_cut(c, 2022, post_june_1=False) == -3.0


def test_dead_money_post_june_1_splits_across_two_years():
    c = _clean_contract()
    dead = dead_money_if_cut(c, 2022, post_june_1=True)
    # 2022 keeps only its own 5.0 proration; 2023+2024's 5.0 each (10.0
    # total) push entirely into 2023.
    assert dead == {2022: 5.0, 2023: 10.0}
    # Real savings this year: 12.0 - 5.0 = 7.0 — strictly better than the
    # pre-June-1 case's -3.0, which is exactly the real-world incentive
    # for using the designation.
    assert cap_savings_if_cut(c, 2022, post_june_1=True) == 7.0


def test_trade_matches_pre_june_1_cut():
    c = _clean_contract()
    assert dead_money_if_traded(c, 2022) == dead_money_if_cut(c, 2022, post_june_1=False)


# ---------------------------------------------------------------------------
# Dead money: guaranteed base salary (doesn't accelerate, stays in its own year)
# ---------------------------------------------------------------------------

def test_guaranteed_base_stays_in_original_year_pre_june_1():
    c = _guaranteed_contract()
    dead = dead_money_if_cut(c, 2021, post_june_1=False)
    # 2021: guaranteed base 3.0 + ALL remaining proration (2021+2022 = 4+4=8.0) = 11.0
    # 2022: guaranteed base 4.0 stays put in its own year (not accelerated)
    assert dead == {2021: 11.0, 2022: 4.0}
    assert cap_savings_if_cut(c, 2021, post_june_1=False) == pytest.approx(-4.0)


def test_guaranteed_base_stays_in_original_year_post_june_1():
    c = _guaranteed_contract()
    dead = dead_money_if_cut(c, 2021, post_june_1=True)
    # 2021: guaranteed base 3.0 + its own proration 4.0 = 7.0
    # 2022: guaranteed base 4.0 (unaffected by designation) + pushed proration 4.0 = 8.0
    assert dead == {2021: 7.0, 2022: 8.0}
    # cap_hit(2021) = 3+4 = 7.0; dead this year = 7.0 -> exactly zero savings,
    # since everything in 2021 was either guaranteed or that year's own proration.
    assert cap_savings_if_cut(c, 2021, post_june_1=True) == 0.0


# ---------------------------------------------------------------------------
# Void years: the "phantom dead money" mechanic
# ---------------------------------------------------------------------------

def test_void_years_create_dead_money_when_deal_ends():
    # 3 real years (2020-2022) + 2 void years (2023-2024); $25M bonus
    # spread over all 5 for proration purposes.
    c = PlayerContract(
        player_name="Void Guy", team="TST", position="OL", signed_year=2020,
        years=[
            ContractYear(year=2020, base_salary=2.0, signing_bonus_proration=5.0),
            ContractYear(year=2021, base_salary=3.0, signing_bonus_proration=5.0),
            ContractYear(year=2022, base_salary=4.0, signing_bonus_proration=5.0),
            ContractYear(year=2023, base_salary=0.0, signing_bonus_proration=5.0, is_void_year=True),
            ContractYear(year=2024, base_salary=0.0, signing_bonus_proration=5.0, is_void_year=True),
        ],
    )
    assert c.last_real_year() == 2022
    dead = dead_money_if_contract_ends(c)
    # 2022's own proration (5.0) + the two void years' proration (5.0 each) = 15.0
    assert dead == {2022: 15.0}


# ---------------------------------------------------------------------------
# Restructure
# ---------------------------------------------------------------------------

def test_restructure_lowers_current_year_raises_future_years():
    c = PlayerContract(
        player_name="Restructure Guy", team="TST", position="EDGE", signed_year=2023,
        years=[ContractYear(year=2023 + i, base_salary=20.0) for i in range(4)],
    )
    new_c = restructure_contract(c, 2023, 16.0)

    # 16.0 / 4 years = 4.0/year proration
    assert new_c.cap_hit(2023) == 8.0    # 4.0 base + 4.0 proration (was 20.0)
    assert new_c.cap_hit(2024) == 24.0   # 20.0 base + 4.0 proration (was 20.0)
    assert new_c.cap_hit(2025) == 24.0
    assert new_c.cap_hit(2026) == 24.0

    # Total value across the deal is conserved — restructuring only moves
    # WHEN money hits the cap, never how much.
    assert sum(new_c.cap_hit(y) for y in (2023, 2024, 2025, 2026)) == 80.0

    # Original contract object is untouched (restructure_contract is pure).
    assert c.cap_hit(2023) == 20.0


def test_restructure_rejects_converting_more_than_base_salary():
    c = PlayerContract(
        player_name="X", team="TST", position="WR", signed_year=2023,
        years=[ContractYear(year=2023, base_salary=5.0)],
    )
    with pytest.raises(ValueError):
        restructure_contract(c, 2023, 10.0)


def test_restructure_with_void_years_spreads_over_5_even_on_a_short_deal():
    c = PlayerContract(
        player_name="Short Deal Guy", team="TST", position="CB", signed_year=2024,
        years=[
            ContractYear(year=2024, base_salary=10.0),
            ContractYear(year=2025, base_salary=10.0),
        ],
    )
    new_c = restructure_with_void_years(c, 2024, 10.0, added_void_years=3)

    # 10.0 / 5 years (2 real + 3 void) = 2.0/year proration
    assert new_c.cap_hit(2024) == 2.0    # 0.0 base (all 10 converted) + 2.0 proration
    assert new_c.cap_hit(2025) == 12.0   # 10.0 base (unchanged) + 2.0 proration
    assert new_c.year(2026).cap_hit == 2.0   # void year, proration only
    assert new_c.year(2028).cap_hit == 2.0   # void year, proration only

    # The phantom dead-money bomb: when the REAL deal ends after 2025,
    # 2025's own proration (2.0) plus all 3 void years' (2.0 each = 6.0)
    # crash down at once.
    dead = dead_money_if_contract_ends(new_c)
    assert dead == {2025: 8.0}


# ---------------------------------------------------------------------------
# TeamCapSheet: top-51 vs. full roster
# ---------------------------------------------------------------------------

def _team_contract(name: str, cap_hit: float, year: int = 2025) -> PlayerContract:
    return PlayerContract(
        player_name=name, team="TST", position="WR", signed_year=year,
        years=[ContractYear(year=year, base_salary=cap_hit)],
    )


def test_top51_vs_full_roster():
    # 5 big contracts at $10M, 50 small ones at $1M = 55 total.
    contracts = (
        [_team_contract(f"Star{i}", 10.0) for i in range(5)]
        + [_team_contract(f"Depth{i}", 1.0) for i in range(50)]
    )
    sheet = TeamCapSheet(team="TST", year=2025, league_cap=224.8, contracts=contracts)

    # Top 51 = 5x$10M + 46x$1M = 50 + 46 = 96.0 (excludes 4 of the 50 depth deals)
    assert sheet.top51_number() == 96.0
    # Full roster = all 55 = 5x10 + 50x1 = 100.0
    assert sheet.full_roster_number() == 100.0

    assert sheet.cap_space(offseason=True) == pytest.approx(224.8 - 96.0)
    assert sheet.cap_space(offseason=False) == pytest.approx(224.8 - 100.0)


def test_dead_money_and_carryover_reduce_cap_space():
    contracts = [_team_contract("Only Guy", 50.0)]
    sheet = TeamCapSheet(
        team="TST", year=2025, league_cap=224.8, contracts=contracts,
        dead_money_total=20.0, cap_carryover=5.0,
    )
    assert sheet.cap_used(offseason=True) == 70.0   # 50.0 roster + 20.0 dead money
    assert sheet.cap_space(offseason=True) == pytest.approx(224.8 + 5.0 - 70.0)


# ---------------------------------------------------------------------------
# Franchise / transition tag
# ---------------------------------------------------------------------------

_BENCHMARKS = {"QB": {"top5_avg": 55.75, "top10_avg": 45.0}}


def test_franchise_tag_uses_top5_average_when_no_prior_year():
    result = franchise_tag_salary("QB", _BENCHMARKS)
    assert result["tag_salary"] == 55.75
    assert result["consecutive_floor"] is None


def test_franchise_tag_120pct_floor_wins_when_higher():
    # Prior year cap number 50.0 -> floor = 60.0, beats the 55.75 average.
    result = franchise_tag_salary("QB", _BENCHMARKS, prior_year_cap_number=50.0)
    assert result["consecutive_floor"] == 60.0
    assert result["tag_salary"] == 60.0


def test_franchise_tag_average_wins_when_floor_is_lower():
    # Prior year cap number 30.0 -> floor = 36.0, below the 55.75 average.
    result = franchise_tag_salary("QB", _BENCHMARKS, prior_year_cap_number=30.0)
    assert result["consecutive_floor"] == 36.0
    assert result["tag_salary"] == 55.75


def test_transition_tag_uses_top10_average():
    assert transition_tag_salary("QB", _BENCHMARKS) == 45.0


def test_unknown_position_raises():
    with pytest.raises(ValueError):
        franchise_tag_salary("ZZZ", _BENCHMARKS)
