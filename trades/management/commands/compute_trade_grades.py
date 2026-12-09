"""
compute_trade_grades — grade every trade in the nflverse trades file
(Market_IQ.systems.trade_grades) and store it in the trades.* tables.

Rebuilds the tables from scratch each run (inside one transaction), so
a regrade after a model change never leaves stale rows behind.

Usage:
    python manage.py compute_trade_grades
    python manage.py compute_trade_grades --since 2015
"""

from __future__ import annotations

import datetime as dt
import math

import pandas as pd
from django.core.management.base import BaseCommand
from django.db import transaction

from Market_IQ.data_scraping.scrape_trades import load_trades
from Market_IQ.systems.trade_grades import (
    grade_sides,
    load_grade_inputs,
    outcome_summary,
    team_outcomes,
    value_assets,
    verdict,
)
from trades.models import GradedTrade, GradedTradeAsset, GradedTradeSide


def _num(v):
    return None if v is None or (isinstance(v, float) and math.isnan(v)) else float(v)


def _int(v):
    v = _num(v)
    return None if v is None else int(v)


def _str(v) -> str:
    return v if isinstance(v, str) else ""


def _guess(v):
    return None if v is None or pd.isna(v) else bool(v)


def _disagrees(got_their_guy, grade_now: str) -> bool:
    """Starter seasons and the hindsight grade point opposite ways: a person should look."""
    return ((got_their_guy is True and grade_now in ("D", "F"))
            or (got_their_guy is False and grade_now in ("A+", "A")))


def _date(v):
    try:
        return dt.date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


class Command(BaseCommand):
    help = "Grade every NFL trade (Who Won the Trade?) into the trades.* tables"

    def add_arguments(self, parser):
        parser.add_argument("--since", type=int, default=None, help="Only trades from this season on")

    def handle(self, *args, since=None, **options):
        trades_df = load_trades()
        if since:
            trades_df = trades_df[trades_df["season"] >= since]
        inputs = load_grade_inputs()
        assets = value_assets(trades_df, inputs)
        sides = grade_sides(assets)
        outcomes = team_outcomes(assets, inputs)
        sides = sides.merge(outcomes.rename(columns={"team": "_received"}),
                            left_on=["trade_id", "team"], right_on=["trade_id", "_received"], how="left")
        saved = self._save(assets, sides)
        self.stdout.write(self.style.SUCCESS(f"Graded {saved} trades ({len(assets)} assets)."))

    @transaction.atomic
    def _save(self, assets: pd.DataFrame, sides: pd.DataFrame) -> int:
        GradedTrade.objects.all().delete()
        side_groups = dict(tuple(sides.groupby("trade_id")))
        trades = []
        for trade_id, grp in assets.groupby("trade_id", sort=False):
            s = side_groups[trade_id]
            names = grp.loc[grp["asset_kind"] == "player", "label"].dropna().unique()
            reason = s["not_graded_reason"].dropna()
            trades.append(GradedTrade(
                trade_id=int(trade_id),
                season=int(grp["season"].iloc[0]),
                trade_date=_date(grp["trade_date"].iloc[0]),
                teams=",".join(sorted(s["team"])),
                verdict_then=verdict(s, "then"),
                verdict_now=verdict(s, "now"),
                hindsight_ready=bool(s["hindsight_ready"].any()),
                minor=bool(s["minor"].any()),
                not_graded_reason=reason.iloc[0] if len(reason) else "",
                suggested_summary=outcome_summary(s) or "",
                players=" | ".join(names),
            ))
        GradedTrade.objects.bulk_create(trades, batch_size=500)
        by_id = {t.trade_id: t for t in GradedTrade.objects.all()}

        GradedTradeSide.objects.bulk_create([
            GradedTradeSide(
                trade=by_id[int(r.trade_id)], team=r.team, got=r.got, gave=r.gave,
                received_then=r.received_then, given_then=r.given_then, net_then=r.net_then,
                grade_then=_str(r.grade_then),
                received_now=r.received_now, given_now=r.given_now, net_now=r.net_now,
                grade_now=_str(r.grade_now), estimated=int(r.estimated),
                outcome=_str(r.outcome),
                suggested_got_their_guy=_guess(r.got_their_guy),
                needs_review=_disagrees(_guess(r.got_their_guy), _str(r.grade_now)),
                outcome_player=_str(r.outcome_player),
                starters=r.starters if isinstance(r.starters, list) else [],
            ) for r in sides.itertuples()
        ], batch_size=500)

        GradedTradeAsset.objects.bulk_create([
            GradedTradeAsset(
                trade=by_id[int(r.trade_id)], gave=r.gave, received=r.received,
                kind=r.asset_kind, label=_str(r.label)[:160], pfr_id=_str(r.pfr_id),
                position=_str(r.position), age=_num(r.age),
                pick_season=_int(r.pick_season), pick_round=_int(r.pick_round),
                pick_number=_int(r.pick_number), conditional=bool(_num(r.conditional) or 0),
                value_then=_num(r.value_then), then_basis=_str(r.then_basis),
                value_now=_num(r.value_now), now_basis=_str(r.now_basis),
                liability_then=_num(r.liability_then), games_for_them=_num(r.games_for_them),
                unpriced_reason=_str(r.unpriced_reason),
            ) for r in assets.itertuples()
        ], batch_size=500)
        return len(trades)
