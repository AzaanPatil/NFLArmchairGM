"""
rosters/services.py — Armchair GM move execution.

All state changes go through here, never directly in views/serializers,
so cap validation and move logging can't be bypassed. Each function
returns the RosterMove it created, or raises CapError/ValueError —
callers (DRF views) translate exceptions into 400 responses. Every
mutating function is wrapped in transaction.atomic: a move either
fully applies or leaves no trace, which matters most for trade() where
several models change together.

Scope note: trades only validate THIS build's team cap legality. We
don't simulate a real counterparty's own roster/cap sheet (that would
mean running two builds at once for one trade) — the "other side" of a
trade is treated abstractly via the terms the caller supplies.
"""

from __future__ import annotations

from django.db import transaction

from Core.cap_engine.contract_year import ContractYear, PlayerContract
from Core.cap_engine.dead_money import cap_savings_if_cut, dead_money_if_cut, dead_money_if_traded
from Core.cap_engine.restructure import restructure_contract
from Core.cap_engine.team_cap_sheet import TeamCapSheet

from content.models import Contract as ContentContract
from rosters.cap_adapter import contract_from_json, contract_to_json, synth_contract_from_aggregate
from rosters.models import DeadMoneyEntry, DraftPickInventory, Player, RosterEntry, RosterMove, UserRosterBuild


class CapError(Exception):
    """Raised when a move would violate the team's cap space."""


# One illustrative pick per round; approx_overall_pick is a naive
# "middle of the round" placeholder, NOT real draft order — actual
# order depends on final standings for a season that hasn't been
# played yet (see _seed_picks).
_PICK_MID_BY_ROUND = {1: 16, 2: 48, 3: 80, 4: 112, 5: 144, 6: 176, 7: 208}


def _league_cap(year: int) -> float:
    from Market_IQ.data_scraping.scrape_contract_history import load_cap_by_year
    caps = load_cap_by_year()
    return caps.get(year, caps[max(caps)])   # fall back to the latest known cap for a future year


def _next_sequence(build: UserRosterBuild) -> int:
    last = build.moves.order_by("-sequence").first()
    return (last.sequence + 1) if last else 1


def build_cap_sheet(build: UserRosterBuild) -> TeamCapSheet:
    contracts = [contract_from_json(e.contract) for e in build.roster_entries.filter(is_active=True)]
    dead_total = sum(d.amount for d in build.dead_money_entries.filter(year=build.league_year))
    return TeamCapSheet(
        team=build.team.abbreviation, year=build.league_year,
        league_cap=_league_cap(build.league_year),
        contracts=contracts, dead_money_total=dead_total,
    )


# ---------------------------------------------------------------------------
# Build creation / seeding
# ---------------------------------------------------------------------------

@transaction.atomic
def create_build(user, team, league_year: int, label: str = "My Build") -> UserRosterBuild:
    build = UserRosterBuild.objects.create(user=user, team=team, league_year=league_year, label=label)
    _seed_roster(build)
    _seed_picks(build)
    return build


def _seed_roster(build: UserRosterBuild) -> None:
    """Seed from the team's real current contracts — see cap_adapter.synth_contract_from_aggregate
    for why these are an AAV-flattened approximation, not the real per-year structure."""
    for c in ContentContract.objects.filter(team=build.team.name):
        player, _ = Player.objects.get_or_create(
            name=c.player_name, defaults={"position": c.position, "real_team": c.team, "age": c.age},
        )
        contract = synth_contract_from_aggregate(
            player_name=c.player_name, team=build.team.abbreviation, position=c.position,
            aav=c.aav, years_remaining=c.years_remaining, signed_year=c.signed_year,
            start_year=build.league_year, guaranteed=c.guaranteed,
        )
        RosterEntry.objects.create(build=build, player=player, contract=contract_to_json(contract))


def _seed_picks(build: UserRosterBuild) -> None:
    for rnd, mid in _PICK_MID_BY_ROUND.items():
        DraftPickInventory.objects.create(
            build=build, year=build.league_year, round=rnd,
            original_team=build.team.abbreviation, current_team=build.team.abbreviation,
            approx_overall_pick=mid,
        )


# ---------------------------------------------------------------------------
# Sign / release / restructure
# ---------------------------------------------------------------------------

@transaction.atomic
def sign_player(
    build: UserRosterBuild, player_name: str, position: str, age,
    aav: float, years: int, guaranteed_years: int = 0,
) -> RosterMove:
    if build.roster_entries.filter(player__name=player_name, is_active=True).exists():
        raise ValueError(f"{player_name} is already on this build's roster")

    contract = PlayerContract(
        player_name=player_name, team=build.team.abbreviation, position=position,
        signed_year=build.league_year,
        years=[
            ContractYear(
                year=build.league_year + i, base_salary=round(float(aav), 2),
                guarantee_type="full" if i < guaranteed_years else "none",
            )
            for i in range(years)
        ],
    )
    projected_hit = contract.cap_hit(build.league_year)

    space = build_cap_sheet(build).cap_space(offseason=True)
    if projected_hit > space:
        raise CapError(
            f"Signing {player_name} needs ${projected_hit:.2f}M in {build.league_year} cap space; "
            f"only ${space:.2f}M available."
        )

    player, _ = Player.objects.get_or_create(
        name=player_name, defaults={"position": position, "age": int(age) if age else None},
    )
    RosterEntry.objects.create(build=build, player=player, contract=contract_to_json(contract))

    return RosterMove.objects.create(
        build=build, sequence=_next_sequence(build), move_type="SIGN",
        summary=f"Signed {player_name} ({position}) — ${aav:.2f}M/yr x {years}yr",
        detail={
            "player": player_name, "position": position, "aav": aav, "years": years,
            "cap_hit_this_year": projected_hit, "cap_space_remaining": round(space - projected_hit, 2),
        },
    )


@transaction.atomic
def release_player(build: UserRosterBuild, player_name: str, post_june_1: bool = False) -> RosterMove:
    entry = build.roster_entries.filter(player__name=player_name, is_active=True).first()
    if not entry:
        raise ValueError(f"{player_name} is not on this build's active roster")

    contract = contract_from_json(entry.contract)
    dead = dead_money_if_cut(contract, build.league_year, post_june_1=post_june_1)
    savings = cap_savings_if_cut(contract, build.league_year, post_june_1=post_june_1)

    entry.is_active = False
    entry.save(update_fields=["is_active"])
    for yr, amt in dead.items():
        DeadMoneyEntry.objects.create(build=build, player_name=player_name, year=yr, amount=amt, reason="release")

    designation = "post-June-1" if post_june_1 else "pre-June-1"
    return RosterMove.objects.create(
        build=build, sequence=_next_sequence(build), move_type="RELEASE",
        summary=f"Released {player_name} ({designation}) — ${savings:.2f}M saved in {build.league_year}",
        detail={"player": player_name, "post_june_1": post_june_1, "dead_money": dead, "cap_savings": savings},
    )


@transaction.atomic
def restructure_player(build: UserRosterBuild, player_name: str, amount: float) -> RosterMove:
    entry = build.roster_entries.filter(player__name=player_name, is_active=True).first()
    if not entry:
        raise ValueError(f"{player_name} is not on this build's active roster")

    old_contract = contract_from_json(entry.contract)
    old_hit = old_contract.cap_hit(build.league_year)
    new_contract = restructure_contract(old_contract, build.league_year, amount)
    new_hit = new_contract.cap_hit(build.league_year)

    entry.contract = contract_to_json(new_contract)
    entry.save(update_fields=["contract"])

    return RosterMove.objects.create(
        build=build, sequence=_next_sequence(build), move_type="RESTRUCTURE",
        summary=(
            f"Restructured {player_name}: converted ${amount:.2f}M — "
            f"{build.league_year} cap hit ${old_hit:.2f}M -> ${new_hit:.2f}M"
        ),
        detail={"player": player_name, "amount_converted": amount, "old_cap_hit": old_hit, "new_cap_hit": new_hit},
    )


# ---------------------------------------------------------------------------
# Trade
# ---------------------------------------------------------------------------

def _fairness_evaluation(build, give_players, give_pick_rounds, receive_players, receive_pick_rounds) -> dict | None:
    """
    Informational only — reuses Market_IQ.systems.trade_analyzer.evaluate_trade()
    unmodified for asset-value fairness, alongside (not instead of) the
    cap-legality check trade() itself enforces. Uses each pick's
    approx_overall_pick placeholder for JJ-chart valuation.
    """
    try:
        from Market_IQ.systems.market_value import build_benchmarks
        from Market_IQ.systems.trade_analyzer import evaluate_trade

        all_contracts = ContentContract.objects.all().values(
            "player_name", "team", "position", "age", "years", "years_remaining",
            "total_value", "guaranteed", "aav", "signed_year", "contract_type",
        )
        import pandas as pd
        df = pd.DataFrame.from_records(all_contracts)
        benchmarks = build_benchmarks(df)

        def _player_spec(name: str) -> dict | None:
            entry = build.roster_entries.filter(player__name=name, is_active=True).first()
            if not entry:
                return None
            c = contract_from_json(entry.contract)
            y = c.year(build.league_year)
            return {
                "name": name, "position": c.position, "age": entry.player.age or 27,
                "aav": y.cap_hit if y else 0.0, "years_remaining": len(c.real_years()),
                "rookie_deal": False,
            }

        side_a = {
            "label": build.team.abbreviation,
            "players": [p for n in give_players if (p := _player_spec(n))],
            "picks": [_PICK_MID_BY_ROUND.get(r, 128) for r in give_pick_rounds],
        }
        side_b = {
            "label": "Opponent",
            "players": [
                {"name": s["name"], "position": s["position"], "age": s.get("age", 27),
                 "aav": s["aav"], "years_remaining": s.get("years_remaining", 3), "rookie_deal": False}
                for s in receive_players
            ],
            "picks": [_PICK_MID_BY_ROUND.get(r, 128) for r in receive_pick_rounds],
        }
        return evaluate_trade(side_a, side_b, benchmarks)
    except Exception:
        return None   # fairness read-out is a nice-to-have; never block a trade over it


@transaction.atomic
def trade(
    build: UserRosterBuild,
    give_players: list[str],
    give_pick_ids: list[int],
    receive_players: list[dict],
    receive_pick_rounds: list[int],
) -> RosterMove:
    """
    give_players: names of players currently on this build's roster.
    give_pick_ids: DraftPickInventory ids belonging to this build.
    receive_players: [{"name","position","age","aav","years_remaining"}] —
        matched against real content.Contract data by name if found
        (seeding real current terms); otherwise the given terms are
        used as-is for a synthetic/hypothetical acquisition.
    receive_pick_rounds: round numbers to add as new incoming picks.
    """
    give_pick_rounds = []
    given_player_details = []
    for name in give_players:
        entry = build.roster_entries.filter(player__name=name, is_active=True).first()
        if not entry:
            raise ValueError(f"{name} is not on this build's active roster")
        contract = contract_from_json(entry.contract)
        dead = dead_money_if_traded(contract, build.league_year)
        entry.is_active = False
        entry.save(update_fields=["is_active"])
        for yr, amt in dead.items():
            DeadMoneyEntry.objects.create(build=build, player_name=name, year=yr, amount=amt, reason="trade")
        given_player_details.append({"name": name, "dead_money": dead})

    given_picks = []
    for pick_id in give_pick_ids:
        pick = build.pick_inventory.filter(
            id=pick_id, current_team=build.team.abbreviation, is_traded_away=False,
        ).first()
        if not pick:
            raise ValueError(f"Pick id {pick_id} isn't a tradeable pick on this build")
        give_pick_rounds.append(pick.round)
        pick.is_traded_away = True
        pick.current_team = "OPPONENT"
        pick.save(update_fields=["is_traded_away", "current_team"])
        given_picks.append({"year": pick.year, "round": pick.round})

    received_player_details = []
    for spec in receive_players:
        real = ContentContract.objects.filter(player_name__iexact=spec["name"]).first()
        if real:
            contract = synth_contract_from_aggregate(
                player_name=real.player_name, team=build.team.abbreviation, position=real.position,
                aav=real.aav, years_remaining=real.years_remaining, signed_year=real.signed_year,
                start_year=build.league_year, guaranteed=real.guaranteed,
            )
        else:
            years = int(spec.get("years_remaining", 3))
            contract = PlayerContract(
                player_name=spec["name"], team=build.team.abbreviation, position=spec["position"],
                signed_year=build.league_year,
                years=[ContractYear(year=build.league_year + i, base_salary=float(spec["aav"])) for i in range(years)],
            )
        player, _ = Player.objects.get_or_create(
            name=spec["name"], defaults={"position": spec["position"], "age": spec.get("age")},
        )
        RosterEntry.objects.create(build=build, player=player, contract=contract_to_json(contract))
        received_player_details.append({"name": spec["name"], "cap_hit_this_year": contract.cap_hit(build.league_year)})

    # Cap legality (enforced): does the team survive this trade under the cap?
    sheet = build_cap_sheet(build)
    space = sheet.cap_space(offseason=True)
    if space < 0:
        raise CapError(f"This trade leaves {build.team.abbreviation} ${-space:.2f}M over the cap.")

    for rnd in receive_pick_rounds:
        DraftPickInventory.objects.create(
            build=build, year=build.league_year, round=rnd,
            original_team="OPPONENT", current_team=build.team.abbreviation,
            approx_overall_pick=_PICK_MID_BY_ROUND.get(rnd),
        )

    fairness = _fairness_evaluation(build, give_players, give_pick_rounds, receive_players, receive_pick_rounds)

    return RosterMove.objects.create(
        build=build, sequence=_next_sequence(build), move_type="TRADE",
        summary=(
            f"Traded away {', '.join(give_players) or 'no players'} + {len(give_pick_ids)} pick(s); "
            f"received {', '.join(s['name'] for s in receive_players) or 'no players'} "
            f"+ {len(receive_pick_rounds)} pick(s)"
        ),
        detail={
            "given_players": given_player_details, "given_picks": given_picks,
            "received_players": received_player_details, "received_pick_rounds": receive_pick_rounds,
            "cap_space_after": space,
            "fairness_evaluation": fairness,
        },
    )
