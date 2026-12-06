from unittest.mock import patch

import pandas as pd
from django.core.management import call_command
from django.test import TestCase

from Core.franchise import CURRENT_TEAM_CODES
from Draft_IQ.data_scraping.scrape_espn_board import BOARD_COLUMNS, ORDER_COLUMNS
from Draft_IQ.systems.draft_order import build_slots
from mockdraft.models import DraftOrderSlot, Prospect, TeamNeed


def _board(year, rows):
    df = pd.DataFrame(rows, columns=BOARD_COLUMNS)
    df["year"] = year
    df["overall_rank"] = df["overall_rank"].astype("Int64")
    df["position_rank"] = df["position_rank"].astype("Int64")
    return df


_ROW = dict(espn_id="1", name="First Guy", position="QB", position_group="QB", college="Texas",
            height_in=75.0, weight_lb=220.0, overall_rank=1, position_rank=1, grade=94.0,
            espn_url="https://www.espn.com/college-football/player/_/id/1/x")


class ImportProspectsTests(TestCase):
    """
    The command is tested against a stubbed board so the suite doesn't
    depend on ESPN being up. The live end-to-end run is done by hand
    (see the Phase 12.1 commit message).
    """

    def _run(self, year, rows):
        with patch("mockdraft.management.commands.import_prospects.download_board",
                   return_value=_board(year, rows)):
            call_command("import_prospects", year=year)

    def test_imports_board_with_nullable_ranks(self):
        self._run(2027, [
            _ROW,
            {**_ROW, "espn_id": "2", "name": "Unranked Guy", "position": "PK", "position_group": "K/P",
             "overall_rank": pd.NA, "position_rank": pd.NA, "grade": float("nan"), "college": ""},
        ])
        self.assertEqual(Prospect.objects.filter(year=2027).count(), 2)
        unranked = Prospect.objects.get(espn_id="2")
        self.assertIsNone(unranked.overall_rank)
        self.assertIsNone(unranked.grade)
        self.assertEqual(unranked.position_group, "K/P")

    def test_ordering_puts_unranked_prospects_last(self):
        self._run(2027, [
            {**_ROW, "espn_id": "9", "name": "Aaron Unranked", "overall_rank": pd.NA},
            {**_ROW, "espn_id": "2", "name": "Zed Second", "overall_rank": 2},
            _ROW,
        ])
        names = list(Prospect.objects.filter(year=2027).values_list("name", flat=True))
        self.assertEqual(names, ["First Guy", "Zed Second", "Aaron Unranked"])

    def test_reimport_replaces_only_that_year(self):
        self._run(2026, [_ROW])
        self._run(2027, [_ROW, {**_ROW, "espn_id": "2", "name": "Second", "overall_rank": 2}])
        self._run(2027, [_ROW])   # board changed between weekly refreshes
        self.assertEqual(Prospect.objects.filter(year=2027).count(), 1)
        self.assertEqual(Prospect.objects.filter(year=2026).count(), 1)


_CMD = "mockdraft.management.commands.compute_draft_order"


class ComputeDraftOrderTests(TestCase):
    """
    Uses the real cached nflverse games/trades (same real-data approach as
    coach.tests); only ESPN is stubbed so the suite never depends on ESPN.
    """

    def test_projected_order_when_espn_has_not_published(self):
        empty = pd.DataFrame(columns=ORDER_COLUMNS)   # what ESPN returns before publishing
        with patch(f"{_CMD}.load_espn_order", return_value=empty):
            call_command("compute_draft_order", year=2027)
        slots = DraftOrderSlot.objects.filter(year=2027)
        self.assertEqual(slots.count(), 224)
        self.assertEqual(set(slots.values_list("source", flat=True)), {DraftOrderSlot.PROJECTED})
        round_one = list(slots.filter(round=1).values_list("original_team", flat=True))
        self.assertEqual(sorted(round_one), sorted(CURRENT_TEAM_CODES))   # each team once

    def test_espn_order_wins_once_published(self):
        published = build_slots(list(reversed(CURRENT_TEAM_CODES)), rounds=7)
        with patch(f"{_CMD}.load_espn_order", return_value=published):
            call_command("compute_draft_order", year=2027)
        first = DraftOrderSlot.objects.get(year=2027, overall=1)
        self.assertEqual(first.source, DraftOrderSlot.ESPN)
        self.assertEqual(first.current_team, "WAS")

    def test_espn_outage_falls_back_to_projection(self):
        with patch(f"{_CMD}.load_espn_order", side_effect=ConnectionError("ESPN down")):
            call_command("compute_draft_order", year=2027)
        self.assertEqual(DraftOrderSlot.objects.filter(year=2027, source=DraftOrderSlot.PROJECTED).count(), 224)

    def test_recompute_replaces_only_that_year(self):
        empty = pd.DataFrame(columns=ORDER_COLUMNS)   # what ESPN returns before publishing
        with patch(f"{_CMD}.load_espn_order", return_value=empty):
            call_command("compute_draft_order", year=2027)
            call_command("compute_draft_order", year=2027)
        self.assertEqual(DraftOrderSlot.objects.filter(year=2027).count(), 224)


class ComputeTeamNeedsTests(TestCase):
    """Real data end to end: imports the cached contracts (as rosters.tests does), then scores all 32 teams."""

    @classmethod
    def setUpTestData(cls):
        call_command("import_teams")
        call_command("import_contracts")
        call_command("compute_team_needs")

    def test_every_team_gets_a_ranked_need_for_every_position_group(self):
        from Draft_IQ.systems.team_needs import STARTERS
        self.assertEqual(TeamNeed.objects.values("team").distinct().count(), 32)
        self.assertEqual(TeamNeed.objects.count(), 32 * len(STARTERS))
        ranks = sorted(TeamNeed.objects.filter(team="CAR").values_list("need_rank", flat=True))
        self.assertEqual(ranks, list(range(1, len(STARTERS) + 1)))

    def test_league_ranks_cover_1_to_32_per_position(self):
        qb_ranks = TeamNeed.objects.filter(position_group="QB").values_list("league_rank", flat=True)
        self.assertEqual(min(qb_ranks), 1)
        self.assertEqual(max(qb_ranks), 32)

    def test_scores_actually_separate_teams(self):
        # The old depth-chart weakness score only ever produced 4 distinct values
        # on real rosters (the reason this score exists).
        self.assertGreater(TeamNeed.objects.values("need_score").distinct().count(), 50)
