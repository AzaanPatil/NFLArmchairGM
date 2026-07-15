import pandas as pd
import pytest

from Coach_IQ.systems.tree import add_tree_eligibility, all_descendants, composite_score, tree_success_index


@pytest.fixture
def multi_gen_edges():
    # root -> a, b (direct disciples); a -> c (grandchild via a);
    # d has two mentors across their career (root AND a separate root2).
    return pd.DataFrame([
        {"protege_id": "a", "mentor_id": "root"},
        {"protege_id": "b", "mentor_id": "root"},
        {"protege_id": "c", "mentor_id": "a"},
        {"protege_id": "d", "mentor_id": "root"},
        {"protege_id": "d", "mentor_id": "root2"},
    ])


def test_all_descendants_is_multi_generational(multi_gen_edges):
    descendants = all_descendants("root", multi_gen_edges)
    assert descendants == {"a", "b", "c", "d"}   # c reached transitively via a


def test_all_descendants_handles_a_coach_with_two_mentors(multi_gen_edges):
    assert "d" in all_descendants("root", multi_gen_edges)
    assert "d" in all_descendants("root2", multi_gen_edges)


def test_all_descendants_guards_against_cycles():
    cyclic_edges = pd.DataFrame([
        {"protege_id": "x", "mentor_id": "root"},
        {"protege_id": "root", "mentor_id": "x"},   # cycle back to root
    ])
    # Must terminate and not include the root itself.
    descendants = all_descendants("root", cyclic_edges)
    assert "root" not in descendants
    assert descendants == {"x"}


def test_all_descendants_of_a_leaf_with_no_proteges_is_empty(multi_gen_edges):
    assert all_descendants("c", multi_gen_edges) == set()


@pytest.fixture
def records_df():
    return pd.DataFrame([
        {"coach_id": "a", "games_coached": 100, "wins": 60, "losses": 40, "ties": 0,
         "playoff_wins": 5, "playoff_losses": 2, "championships": 1},
        {"coach_id": "b", "games_coached": 50, "wins": 10, "losses": 40, "ties": 0,
         "playoff_wins": 0, "playoff_losses": 0, "championships": 0},
        {"coach_id": "c", "games_coached": 32, "wins": 20, "losses": 12, "ties": 0,
         "playoff_wins": 2, "playoff_losses": 1, "championships": 0},
    ])


def test_tree_success_index_pools_all_transitive_disciples(multi_gen_edges, records_df):
    index = tree_success_index(multi_gen_edges, records_df).set_index("coach_id")
    root = index.loc["root"]
    # root's disciples (a, b, c, d) -- d has no record row, contributes 0.
    assert root["num_disciples"] == 4
    assert root["disciples_wins"] == 60 + 10 + 20         # a + b + c
    assert root["disciples_losses"] == 40 + 40 + 12
    total_games = 100 + 50 + 32
    assert root["disciples_weighted_win_pct"] == pytest.approx((60 + 10 + 20) / total_games)
    assert root["disciples_championships"] == 1            # only a's


def test_tree_success_index_excludes_the_roots_own_record(multi_gen_edges, records_df):
    # "a" is itself a mentor (of c) -- a's OWN record must not appear
    # in a's own tree row, only c's.
    records_with_root = pd.concat([records_df, pd.DataFrame([
        {"coach_id": "root", "games_coached": 999, "wins": 999, "losses": 0, "ties": 0,
         "playoff_wins": 0, "playoff_losses": 0, "championships": 0},
    ])], ignore_index=True)
    index = tree_success_index(multi_gen_edges, records_with_root).set_index("coach_id")
    a_row = index.loc["a"]
    assert a_row["num_disciples"] == 1   # just c
    assert a_row["disciples_wins"] == 20   # c's wins only, not a's own 60


def test_add_tree_eligibility_floor():
    index = pd.DataFrame([
        {"coach_id": "big-tree", "num_disciples": 5},
        {"coach_id": "small-tree", "num_disciples": 1},
    ])
    result = add_tree_eligibility(index, min_disciples=3).set_index("coach_id")
    assert result.loc["big-tree", "eligible"] == True
    assert result.loc["small-tree", "eligible"] == False
    assert "3" in result.loc["small-tree", "ineligible_reason"]


def test_composite_score_ranks_a_clearly_stronger_tree_higher():
    index = pd.DataFrame([
        {"coach_id": "strong", "eligible": True, "disciples_weighted_win_pct": 0.65,
         "disciples_championships": 5, "num_disciples": 10},
        {"coach_id": "weak", "eligible": True, "disciples_weighted_win_pct": 0.35,
         "disciples_championships": 0, "num_disciples": 3},
        {"coach_id": "ineligible", "eligible": False, "disciples_weighted_win_pct": 0.99,
         "disciples_championships": 10, "num_disciples": 1},
    ])
    scores = composite_score(index)
    index = index.assign(composite=scores)
    assert index.set_index("coach_id").loc["strong", "composite"] > index.set_index("coach_id").loc["weak", "composite"]
    # An ineligible tree gets a neutral 0, regardless of its raw (unreliable, tiny-sample) numbers.
    assert index.set_index("coach_id").loc["ineligible", "composite"] == 0.0
