"""
Backtest the mock draft AI against a real draft (Phase 12.4).

Replays a past draft with ESPN's pre-draft board and the real pick order
(the team on the clock at each real pick, draft-day trades included),
lets the AI make every pick, and scores it against what actually
happened. Compares four versions of the AI to show what each ingredient
adds: board only, + positional tendencies, + team needs, and both.

Team needs come from TODAY's rosters with that draft's own rookies
removed (by name). Otherwise a team that drafted a QB would look like it
never needed one. That's still an approximation: rosters also changed
through free agency and trades since that draft.

Usage:
    python manage.py backtest_mock_draft                 # 2026, the holdout year
    python manage.py backtest_mock_draft --year 2026 --calibrate
"""

import json

from django.core.management.base import BaseCommand

from Draft_IQ.data_scraping.scrape_espn_board import load_board, load_espn_order
from Draft_IQ.systems.mock_draft import (
    POSITION_FACTORS, MockDraft, accuracy_vs_actual, calibrate_position_factors,
)
from Draft_IQ.systems.team_needs import compute_team_needs
from mockdraft.management.commands.compute_team_needs import roster_values


def needs_without_rookies(drafted_names: set[str]) -> dict[str, dict[str, float]]:
    players = roster_values()
    players = players[~players["name"].isin(drafted_names)]
    needs = compute_team_needs(players)
    return {team: dict(zip(g["position_group"], g["need_score"])) for team, g in needs.groupby("team")}


class Command(BaseCommand):
    help = "Replay a past draft with the mock draft AI and score it against reality"

    def add_arguments(self, parser):
        parser.add_argument("--year", type=int, default=2026)
        parser.add_argument("--rounds", type=int, default=7)
        parser.add_argument("--calibrate", action="store_true",
                            help="Recompute POSITION_FACTORS from every earlier ESPN board and print them")
        parser.add_argument("--chaos-runs", type=int, default=20,
                            help="How many seeds to average for the default-chaos run")

    def handle(self, *args, **options):
        year, rounds = options["year"], options["rounds"]

        if options["calibrate"]:
            years = range(2021, year)
            factors = calibrate_position_factors({y: load_board(y) for y in years},
                                                 {y: load_espn_order(y) for y in years})
            self.stdout.write(f"Calibrated on {years.start}-{years.stop - 1}: {json.dumps(factors)}")
            self.stdout.write(f"In code:          {json.dumps(POSITION_FACTORS)}")

        board, actual = load_board(year), load_espn_order(year)
        drafted_ids = set(actual["espn_id"]) - {""}
        drafted_names = set(board[board["espn_id"].isin(drafted_ids)]["name"])
        needs = needs_without_rookies(drafted_names)
        neutral = {p: 1.0 for p in POSITION_FACTORS}

        configs = {
            "board only":          dict(needs=None, position_factors=neutral, need_weight=0.0),
            "+ positions":         dict(needs=None, position_factors=POSITION_FACTORS, need_weight=0.0),
            "+ needs":             dict(needs=needs, position_factors=neutral),
            "positions + needs":   dict(needs=needs, position_factors=POSITION_FACTORS),
        }
        self.stdout.write(f"\n{year} draft, {rounds} rounds, chaos 0 (deterministic):")
        for label, kw in configs.items():
            draft = MockDraft(board, actual, rounds=rounds, chaos=0.0, **kw)
            draft.sim_to_end()
            self._report(label, accuracy_vs_actual(draft.picks, actual, board))

        runs = []
        for seed in range(options["chaos_runs"]):
            draft = MockDraft(board, actual, needs, rounds=rounds, seed=seed)
            draft.sim_to_end()
            runs.append(accuracy_vs_actual(draft.picks, actual, board))
        avg = {k: round(sum(r[k] for r in runs) / len(runs), 1) for k in runs[0]}
        self.stdout.write(f"\nDefault AI (chaos {MockDraft(board, actual).chaos}), average of {len(runs)} seeds:")
        self._report("positions + needs", avg)

    def _report(self, label, m):
        self.stdout.write(
            f"  {label:<18} mean|err| {m['mean_abs_error']:>5}  median {m['median_abs_error']:>4}  "
            f"within 10: {m['within_10_picks']:>5}/{m['players_matched']}  | R1: exact {m['round1_exact_player']}, "
            f"real-R1 players {m['round1_players_in_real_round1']}/32, mean|err| {m['round1_mean_abs_error']}, "
            f"same position as real team {m['round1_position_match']:.0%}"
        )
