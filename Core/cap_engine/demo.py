"""
Core/cap_engine/demo.py — worked example over a realistic synthetic
contract, proving the engine end-to-end the same way Phase 0's
import_teams and Phase 2's endpoint tests proved theirs.

IMPORTANT: the contract below is ILLUSTRATIVE, built from a real
player's known AGGREGATE terms (total value, guaranteed money) to be
realistic in scale — it is NOT that player's actual year-by-year
contract structure, which OTC doesn't expose on the position-summary
pages Market_IQ scrapes (see the package docstring in
Core/cap_engine/__init__.py). Franchise tag figures below ARE real,
pulled from the live current-contracts cache.

Usage:
    python -m Core.cap_engine.demo
"""

from __future__ import annotations

from Core.cap_engine.contract_year import ContractYear, PlayerContract
from Core.cap_engine.dead_money import dead_money_if_cut, cap_savings_if_cut
from Core.cap_engine.restructure import restructure_contract
from Core.cap_engine.team_cap_sheet import TeamCapSheet
from Core.cap_engine.franchise_tag import franchise_tag_salary, transition_tag_salary


def _header(title: str) -> None:
    print(f"\n{'-' * 64}\n  {title}\n{'-' * 64}")


def _illustrative_qb_contract() -> PlayerContract:
    """
    Loosely modeled on a real 5-year, ~$210M-guaranteed QB megadeal —
    the SHAPE (heavy signing bonus, escalating base salary, void years
    at the back end) is realistic; the exact split is invented since we
    don't have the real one. $60M signing bonus, prorated over 5 years
    ($12M/yr), plus 2 void years tacked on to extend proration further
    on a later section of the deal (common on real megadeals).
    """
    return PlayerContract(
        player_name="Illustrative QB", team="KAN", position="QB", signed_year=2023,
        years=[
            ContractYear(year=2023, base_salary=1.0, signing_bonus_proration=12.0, guarantee_type="full"),
            ContractYear(year=2024, base_salary=15.0, signing_bonus_proration=12.0, guarantee_type="full"),
            ContractYear(year=2025, base_salary=30.0, signing_bonus_proration=12.0, guarantee_type="full"),
            ContractYear(year=2026, base_salary=42.0, signing_bonus_proration=12.0),
            ContractYear(year=2027, base_salary=55.0, signing_bonus_proration=12.0),
            ContractYear(year=2028, base_salary=0.0, is_void_year=True),
            ContractYear(year=2029, base_salary=0.0, is_void_year=True),
        ],
    )


def run() -> None:
    contract = _illustrative_qb_contract()

    _header("Illustrative QB Megadeal — Year-by-Year Cap Hit")
    for y in contract.years:
        tag = " (void)" if y.is_void_year else ""
        print(f"  {y.year}: ${y.cap_hit:6.2f}M{tag}")
    print(f"  Total (real years only): ${contract.total_value():.2f}M")

    _header("Dead Money If Cut Before 2026")
    pre = dead_money_if_cut(contract, 2026, post_june_1=False)
    post = dead_money_if_cut(contract, 2026, post_june_1=True)
    print(f"  Pre-June-1  : {pre}  (2026 cap savings: ${cap_savings_if_cut(contract, 2026, False):.2f}M)")
    print(f"  Post-June-1 : {post}  (2026 cap savings: ${cap_savings_if_cut(contract, 2026, True):.2f}M)")

    _header("Restructure: Convert $12M of 2024 Base Into Bonus")
    restructured = restructure_contract(contract, 2024, 12.0)
    print(f"  2024 cap hit: ${contract.cap_hit(2024):.2f}M -> ${restructured.cap_hit(2024):.2f}M")
    print(f"  2025 cap hit: ${contract.cap_hit(2025):.2f}M -> ${restructured.cap_hit(2025):.2f}M "
          f"(future years absorb the deferred cost)")

    _header("Real Franchise/Transition Tag Numbers (live contract data)")
    try:
        from Market_IQ.data_scraping.scrape_contracts import load_contracts_cache
        from Market_IQ.systems.market_value import build_benchmarks

        df = load_contracts_cache()
        benchmarks = build_benchmarks(df)
        for pos in ("QB", "WR", "EDGE", "CB"):
            if pos not in benchmarks:
                continue
            tag = franchise_tag_salary(pos, benchmarks)
            trans = transition_tag_salary(pos, benchmarks)
            print(f"  {pos:5s} franchise: ${tag['tag_salary']:6.2f}M   transition: ${trans:6.2f}M")
    except FileNotFoundError as e:
        print(f"  (skipped — {e})")

    _header("TeamCapSheet: Illustrative Roster")
    roster = [contract] + [
        PlayerContract(
            player_name=f"Depth Player {i}", team="KAN", position="OL", signed_year=2025,
            years=[ContractYear(year=2026, base_salary=1.2)],
        )
        for i in range(52)
    ]
    sheet = TeamCapSheet(team="KAN", year=2026, league_cap=303.0, contracts=roster)
    print(f"  Top-51 cap number : ${sheet.top51_number():.2f}M")
    print(f"  Full roster number: ${sheet.full_roster_number():.2f}M")
    print(f"  Cap space (offseason, top-51): ${sheet.cap_space(offseason=True):.2f}M")
    print(f"  Cap space (in-season, full)  : ${sheet.cap_space(offseason=False):.2f}M")


if __name__ == "__main__":
    run()
