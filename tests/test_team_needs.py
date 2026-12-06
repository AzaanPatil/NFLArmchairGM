"""Tests for Draft_IQ.systems.team_needs (Phase 12.3) — synthetic rosters."""

import pandas as pd
import pytest

from Draft_IQ.systems.team_needs import STARTERS, compute_team_needs


def _roster(team, value=10.0, age=25, years_remaining=3, overrides=None):
    """A full-strength roster: exactly the starters at every position, all the same value."""
    rows = []
    for pos, n in STARTERS.items():
        for i in range(n):
            rows.append({"team": team, "position_group": pos, "name": f"{team}-{pos}-{i}",
                         "age": age, "value": value, "years_remaining": years_remaining})
    df = pd.DataFrame(rows)
    for (pos, col), val in (overrides or {}).items():
        df.loc[df["position_group"] == pos, col] = val
    return df


def _need(needs, team, pos):
    return needs[(needs["team"] == team) & (needs["position_group"] == pos)].iloc[0]


def test_worst_starters_in_league_get_the_highest_quality_need():
    players = pd.concat([
        _roster("AAA", overrides={("QB", "value"): 40.0}),
        _roster("BBB", overrides={("QB", "value"): 20.0}),
        _roster("CCC", overrides={("QB", "value"): 2.0}),
    ])
    needs = compute_team_needs(players)
    assert _need(needs, "CCC", "QB").league_rank == 3
    assert _need(needs, "CCC", "QB").need_score == pytest.approx(70.0)   # worst, no aging/expiring
    assert _need(needs, "AAA", "QB").need_score == pytest.approx(0.0)    # best
    assert _need(needs, "BBB", "QB").need_score == pytest.approx(35.0)   # middle


def test_score_hits_100_for_worst_aging_and_expiring_starters():
    players = pd.concat([
        _roster("AAA"),
        _roster("BBB", overrides={("CB", "value"): 1.0, ("CB", "age"): 40, ("CB", "years_remaining"): 1}),
    ])
    need = _need(compute_team_needs(players), "BBB", "CB")
    assert need.need_score == pytest.approx(100.0)
    assert len(need.aging) == len(need.expiring) == STARTERS["CB"]
    assert any("Past peak age" in n for n in need.notes)
    assert any("Contract ending" in n for n in need.notes)


def test_missing_starters_count_as_zero_value():
    full = _roster("AAA")
    thin = _roster("BBB")
    thin = thin.drop(thin[(thin["position_group"] == "WR")].index[:2])   # 1 of 3 WR starters left
    needs = compute_team_needs(pd.concat([full, thin]))
    wr = _need(needs, "BBB", "WR")
    assert wr.missing_starters == 2
    assert wr.starter_value == pytest.approx(10.0 / 3, abs=0.01)
    assert wr.league_rank == 2
    assert any("Only 1 of 3" in n for n in wr.notes)


def test_starters_are_the_highest_valued_players_and_backups_dont_dilute():
    players = _roster("AAA")
    backups = pd.DataFrame([{"team": "AAA", "position_group": "QB", "name": f"backup{i}",
                             "age": 25, "value": 0.5, "years_remaining": 1} for i in range(3)])
    needs = compute_team_needs(pd.concat([players, backups]))
    qb = _need(needs, "AAA", "QB")
    assert qb.starters == ["AAA-QB-0"]
    assert qb.starter_value == pytest.approx(10.0)
    assert qb.expiring == []          # the expiring backups aren't starters


def test_need_rank_orders_each_teams_needs():
    players = pd.concat([
        _roster("AAA"),
        _roster("BBB", overrides={("TE", "value"): 1.0, ("S", "age"): 40}),
    ])
    needs = compute_team_needs(players)
    bbb = needs[needs["team"] == "BBB"].sort_values("need_rank")
    # TE: worst starters (70). S: tied for best but both aging (15). Everything else ties at 35.
    assert bbb["position_group"].iloc[0] == "TE"
    assert _need(needs, "BBB", "S").need_score == pytest.approx(15.0)
    assert sorted(bbb["need_rank"]) == list(range(1, len(STARTERS) + 1))
    assert set(needs["position_group"]) == set(STARTERS)
