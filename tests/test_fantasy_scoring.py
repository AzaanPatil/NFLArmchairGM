"""
Fixture tests for Fantasy_IQ.systems.scoring — hand-computable point
totals per scoring format, independent of any real data.
"""

import pytest

from Fantasy_IQ.systems.scoring import SCORING_FORMATS, compute_fantasy_points, resolve_scoring


@pytest.fixture
def qb_row():
    return {"pass_yards": 300, "pass_tds": 3, "pass_ints": 1, "rush_yards": 20, "rush_tds": 0}


@pytest.fixture
def wr_row():
    return {"receptions": 8, "rec_yards": 100, "rec_tds": 1}


def test_qb_standard_scoring_matches_hand_calc(qb_row):
    # 300*0.04=12, 3*4=12, 1*-2=-2, 20*0.1=2 -> 24.0
    assert compute_fantasy_points(qb_row, "standard") == 24.0


def test_wr_standard_scoring_ignores_receptions(wr_row):
    # 100*0.1=10, 1*6=6, 0 for receptions -> 16.0
    assert compute_fantasy_points(wr_row, "standard") == 16.0


def test_wr_ppr_scoring_adds_one_point_per_reception(wr_row):
    standard = compute_fantasy_points(wr_row, "standard")
    ppr = compute_fantasy_points(wr_row, "ppr")
    assert ppr - standard == 8.0  # 8 receptions * 1.0


def test_wr_half_ppr_is_exactly_between_standard_and_ppr(wr_row):
    standard = compute_fantasy_points(wr_row, "standard")
    half = compute_fantasy_points(wr_row, "half_ppr")
    ppr = compute_fantasy_points(wr_row, "ppr")
    assert half == round((standard + ppr) / 2, 2)


def test_missing_stat_columns_count_as_zero():
    row = {"rec_yards": 50}  # no receptions/rec_tds keys at all
    assert compute_fantasy_points(row, "ppr") == 5.0


def test_nan_stat_values_count_as_zero():
    row = {"rec_yards": 50, "receptions": float("nan")}
    assert compute_fantasy_points(row, "ppr") == 5.0


def test_custom_scoring_dict_overrides_presets():
    row = {"rec_yards": 100, "receptions": 10}
    custom = {"rec_yard": 0.0, "reception": 2.0}  # yardage-less, 2pt PPR
    assert compute_fantasy_points(row, custom) == 20.0


def test_unknown_preset_name_raises():
    with pytest.raises(ValueError):
        resolve_scoring("not_a_real_format")


def test_all_presets_share_the_same_non_ppr_weights():
    for fmt in SCORING_FORMATS.values():
        assert fmt["pass_td"] == 4.0
        assert fmt["rush_td"] == 6.0
        assert fmt["rec_td"] == 6.0
