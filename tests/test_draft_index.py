"""
Fixture tests for the draft value index (class_quality's new
pick_value_vs_expectation wrapper + GM_IQ.systems.draft_index).

Design trick to get an EXACT expected value for the isolated
pick_value_vs_expectation tests, despite _expectation_curve's
smoothing: put every "mature" anchor player at the SAME single pick
slot with IDENTICAL w_av, and nowhere else in that fixture. groupby
("pick").mean() then produces exactly one populated slot; interpolate
(limit_direction="both") on a single anchor point flat-fills the whole
curve to that one constant; a rolling mean of a constant series is
that same constant. So the expectation at the test pick is exactly the
anchor w_av, no smoothing artifacts to account for by hand.

That trick only works with ONE anchor pick-slot per dataframe -- two
anchor slots produce a linear interpolation BETWEEN them, which is
real, correct behavior (era-appropriate curve shape) but not something
worth hand-deriving in a test. The gm_draft_index tests below use a
draft_df with two anchor slots (needed so two different GMs' picks
both score against a realistic curve) and check draft_index's
aggregation against pick_value_vs_expectation's own output for the
same picks, rather than a hardcoded magic number -- this verifies the
join/aggregation logic in draft_index.py, which is what this module
owns; the expectation-curve math itself is class_quality's.
"""

import pandas as pd
import pytest

from Draft_IQ.systems.class_quality import pick_value_vs_expectation
from GM_IQ.systems.draft_index import gm_draft_index, gm_draft_picks


def _anchor_rows(pick: int, w_av: float, seasons=range(2005, 2013)) -> list[dict]:
    return [
        {
            "season": s, "pick": pick, "team": "ANC", "position": "WR",
            "pfr_player_name": f"Anchor{pick}-{s}", "w_av": w_av,
            "allpro": 0, "probowls": 0, "hof": False,
            "to": s,  # 1-season "career" -> _accrual_share saturates to 1.0 after 1 elapsed season
        }
        for s in seasons
    ]


def test_pick_value_vs_expectation_exact_hit():
    draft_df = pd.DataFrame(_anchor_rows(pick=15, w_av=20.0) + [
        {"season": 2013, "pick": 15, "team": "TEAMX", "position": "WR",
         "pfr_player_name": "Alice Hit Player", "w_av": 40.0,
         "allpro": 0, "probowls": 0, "hof": False},
    ])
    result = pick_value_vs_expectation(draft_df, season=2013, pick=15)
    assert result["slot_expectation"] == pytest.approx(20.0)
    assert result["contribution"] == pytest.approx(40.0)
    assert result["hit"] is True


def test_pick_value_vs_expectation_exact_miss():
    draft_df = pd.DataFrame(_anchor_rows(pick=200, w_av=5.0) + [
        {"season": 2013, "pick": 200, "team": "TEAMY", "position": "WR",
         "pfr_player_name": "Bob Miss Player", "w_av": 1.0,
         "allpro": 0, "probowls": 0, "hof": False},
    ])
    result = pick_value_vs_expectation(draft_df, season=2013, pick=200)
    assert result["slot_expectation"] == pytest.approx(5.0)
    assert result["contribution"] == pytest.approx(1.0)
    assert result["hit"] is False


def test_pick_value_vs_expectation_unknown_pick_returns_none():
    draft_df = pd.DataFrame(_anchor_rows(pick=15, w_av=20.0))
    assert pick_value_vs_expectation(draft_df, season=2013, pick=7) is None


def test_project_to_maturity_rescues_a_recent_pick_from_looking_like_a_bust():
    # Anchors here get realistic 10-year "careers" (unlike _anchor_rows'
    # default 1-year fixture careers, which saturate maturity to 100%
    # after a single season and wouldn't exercise this at all) with
    # w_av banked uniformly across those years -- so their FINAL w_av
    # is their eventual career value, and a rookie with 1 season played
    # has only a fraction of that banked so far. Comparing that raw
    # fraction against a fully-realized baseline (project_to_maturity=
    # False, the default) makes an on-pace star look like a bust purely
    # from recency. This is the exact bug a real spot-check against
    # actual draft/GM data surfaced.
    anchors = [
        {"season": s, "pick": 15, "team": "ANC", "position": "WR",
         "pfr_player_name": f"Anchor15-{s}", "w_av": 20.0,
         "allpro": 0, "probowls": 0, "hof": False, "to": s + 9}
        for s in range(2000, 2013)
    ]
    from Draft_IQ.systems.class_quality import LAST_COMPLETED_SEASON
    recent_season = LAST_COMPLETED_SEASON  # exactly 1 elapsed season
    rookie = {
        "season": recent_season, "pick": 15, "team": "TEAMX", "position": "WR",
        "pfr_player_name": "Promising Rookie", "w_av": 3.0,
        "allpro": 0, "probowls": 0, "hof": False, "to": recent_season,
    }
    draft_df = pd.DataFrame(anchors + [rookie])

    raw = pick_value_vs_expectation(draft_df, season=recent_season, pick=15)
    assert raw["hit"] is False  # 3.0 raw < 20.0 expectation -- looks like a bust

    projected = pick_value_vs_expectation(draft_df, season=recent_season, pick=15, project_to_maturity=True)
    assert projected["maturity"] < 1.0
    assert projected["contribution"] > raw["contribution"]  # scaled up toward its eventual pace


def test_project_to_maturity_excludes_zero_elapsed_season_picks():
    from Draft_IQ.systems.class_quality import LAST_COMPLETED_SEASON
    this_years_pick = {
        "season": LAST_COMPLETED_SEASON + 1, "pick": 15, "team": "TEAMX", "position": "WR",
        "pfr_player_name": "Just Drafted", "w_av": 0.0,
        "allpro": 0, "probowls": 0, "hof": False, "to": LAST_COMPLETED_SEASON + 1,
    }
    draft_df = pd.DataFrame(_anchor_rows(pick=15, w_av=20.0) + [this_years_pick])
    result = pick_value_vs_expectation(
        draft_df, season=LAST_COMPLETED_SEASON + 1, pick=15, project_to_maturity=True,
    )
    assert result is None


@pytest.fixture
def two_gm_draft_df():
    return pd.DataFrame(
        _anchor_rows(pick=15, w_av=20.0) + _anchor_rows(pick=200, w_av=5.0) + [
            {"season": 2013, "pick": 15, "team": "TEAMX", "position": "WR",
             "pfr_player_name": "Alice Hit Player", "w_av": 40.0,
             "allpro": 0, "probowls": 0, "hof": False, "to": 2013},
            {"season": 2013, "pick": 200, "team": "TEAMY", "position": "WR",
             "pfr_player_name": "Bob Miss Player", "w_av": 1.0,
             "allpro": 0, "probowls": 0, "hof": False, "to": 2013},
        ]
    )


@pytest.fixture
def two_gm_tenures_df():
    return pd.DataFrame([
        {"gm_id": "alice", "team": "TEAMX", "start_season": 2013, "end_season": 2013, "decision_weight": 1.0},
        {"gm_id": "bob", "team": "TEAMY", "start_season": 2013, "end_season": 2013, "decision_weight": 1.0},
    ])


def test_gm_draft_picks_tags_each_pick_with_owning_gm(two_gm_draft_df, two_gm_tenures_df):
    picks = gm_draft_picks(two_gm_tenures_df, two_gm_draft_df)
    assert set(picks["gm_id"]) == {"alice", "bob"}
    assert len(picks) == 2  # anchor rows aren't in any GM's tenure window
    assert picks.loc[picks["gm_id"] == "alice", "hit"].iloc[0]
    assert not picks.loc[picks["gm_id"] == "bob", "hit"].iloc[0]


def test_gm_draft_index_matches_independently_computed_per_pick_values(two_gm_draft_df, two_gm_tenures_df):
    # The ground truth for each pick comes from calling
    # pick_value_vs_expectation directly -- draft_index.py's job is to
    # aggregate that correctly, not to reproduce its math.
    alice_pick = pick_value_vs_expectation(two_gm_draft_df, season=2013, pick=15)
    bob_pick = pick_value_vs_expectation(two_gm_draft_df, season=2013, pick=200)

    index = gm_draft_index(two_gm_tenures_df, two_gm_draft_df).set_index("gm_id")

    assert index.loc["alice", "total_picks"] == 1
    assert index.loc["alice", "hits"] == 1
    assert index.loc["alice", "hit_rate"] == pytest.approx(1.0)
    assert index.loc["alice", "surplus_per_pick"] == pytest.approx(
        alice_pick["contribution"] - alice_pick["slot_expectation"]
    )

    assert index.loc["bob", "total_picks"] == 1
    assert index.loc["bob", "hits"] == 0
    assert index.loc["bob", "hit_rate"] == pytest.approx(0.0)
    assert index.loc["bob", "surplus_per_pick"] == pytest.approx(
        bob_pick["contribution"] - bob_pick["slot_expectation"]
    )


def test_gm_draft_index_applies_decision_weight():
    draft_df = pd.DataFrame(
        _anchor_rows(pick=15, w_av=20.0) + [
            {"season": 2013, "pick": 15, "team": "TEAMX", "position": "WR",
             "pfr_player_name": "Half-Credit Player", "w_av": 40.0,
             "allpro": 0, "probowls": 0, "hof": False, "to": 2013},
        ]
    )
    tenures_df = pd.DataFrame([
        {"gm_id": "co-gm", "team": "TEAMX", "start_season": 2013, "end_season": 2013, "decision_weight": 0.5},
    ])
    index = gm_draft_index(tenures_df, draft_df).set_index("gm_id")
    # raw surplus is 40-20=20 (exact, single anchor point); at half
    # decision_weight, surplus_per_pick halves too.
    assert index.loc["co-gm", "surplus_per_pick"] == pytest.approx(10.0)
