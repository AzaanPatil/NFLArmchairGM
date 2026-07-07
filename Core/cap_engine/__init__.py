"""
Cap accounting engine — Core/cap_engine/

A standalone, UI-independent salary-cap engine implementing the NFL's
actual accounting rules: signing-bonus proration, dead money on cuts
and trades (pre/post June-1), void years, the top-51 rule, contract
restructures, and franchise/transition tags.

This replaces Core.contract.Contract's flat (total_value, aav,
guaranteed) shape with a real per-year structure (ContractYear /
PlayerContract) for anything that needs to know what a move actually
costs against the cap — Core.contract.Contract and content.Contract
still exist and are unaffected; they're a different, simpler read
model for Guest browsing (Phase 2), not cap accounting.

IMPORTANT DATA CAVEAT: Market_IQ's scrapers only capture AGGREGATE
contract terms (total value, AAV, guaranteed money) from OverTheCap's
position-summary pages — not the true year-by-year base salary/bonus/
guarantee breakdown that would live on an individual player's OTC
contract page. This engine's formulas are correct and unit-tested
against hand-verified synthetic contracts; applying them to REAL
current players with fully accurate numbers would need a new scraper
for OTC's per-player contract detail pages (not built here — see
Core/cap_engine/demo.py for a clearly-labeled illustrative example
built from a player's known aggregate terms, not their true structure).

Modules:
    contract_year   — ContractYear, PlayerContract
    proration       — signing-bonus proration (5-year max spread)
    dead_money      — dead money on cut/trade, pre vs. post June-1
    restructure     — base-salary-to-bonus conversion + re-proration
    team_cap_sheet  — TeamCapSheet (top-51 vs. full-roster cap number)
    franchise_tag   — franchise/transition tag salary calculators
"""
