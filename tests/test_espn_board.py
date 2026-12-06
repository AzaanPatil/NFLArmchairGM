"""
Tests for Draft_IQ.data_scraping.scrape_espn_board — no network.

The athlete records below are hand-built in the real shape ESPN's draft
API returns (checked against live 2026/2027 records on 2026-12-06), with
only the fields we read.
"""

from datetime import datetime

import pandas as pd
import pytest

from Draft_IQ.data_scraping import scrape_espn_board as eb

_API = "http://sports.core.api.espn.com/v2"


def _athlete(espn_id, name, pos, college_id, overall=None, pos_rank=None, grade=None, speed=0.0):
    attrs = [{"name": "speed", "value": speed}]
    if pos_rank is not None:
        attrs.append({"name": "rank", "value": float(pos_rank)})
    if overall is not None:
        attrs.append({"name": "overall", "value": float(overall)})
    if grade is not None:
        attrs.append({"name": "grade", "value": float(grade)})
    return {
        "id": str(espn_id),
        "fullName": name,
        "height": 76.0,
        "weight": 222.0,
        "college": {"$ref": f"{_API}/colleges/{college_id}?lang=en&region=us"},
        "position": {"abbreviation": pos},
        "attributes": attrs,
        "analysis": [{"type": "predraft", "text": "ESPN analyst prose we must not store"}],
        "links": [
            {"rel": ["playercard", "sportscenter", "app"], "href": "sportscenter://x"},
            {"rel": ["playercard", "desktop", "athlete"],
             "href": f"https://www.espn.com/college-football/player/_/id/{espn_id}/x"},
        ],
    }


# --- position mapping -------------------------------------------------------

@pytest.mark.parametrize("espn_pos, group", [
    ("QB", "QB"), ("RB", "RB"), ("FB", "RB"), ("WR", "WR"), ("TE", "TE"),
    ("OT", "OL"), ("OG", "OL"), ("C", "OL"),
    ("DT", "DL"), ("EDGE", "EDGE"), ("LB", "LB"), ("CB", "CB"), ("S", "S"),
    ("PK", "K/P"), ("P", "K/P"), ("LS", "K/P"),
])
def test_every_espn_draft_position_maps_to_a_real_group(espn_pos, group):
    # The full list ESPN's /draft endpoint advertises for 2026 and 2027.
    assert eb.position_group(espn_pos) == group


# --- parse_athlete ----------------------------------------------------------

def test_parse_athlete_reads_factual_fields():
    row = eb.parse_athlete(_athlete(4582818, "Jeremiah Smith", "WR", 194, overall=1, pos_rank=1, grade=95), 2027)
    assert row["espn_id"] == "4582818"
    assert row["name"] == "Jeremiah Smith"
    assert row["position"] == "WR" and row["position_group"] == "WR"
    assert row["college_id"] == "194"
    assert row["overall_rank"] == 1 and row["position_rank"] == 1
    assert row["grade"] == 95.0
    assert row["height_in"] == 76.0 and row["weight_lb"] == 222.0


def test_parse_athlete_never_stores_espn_analysis_text():
    row = eb.parse_athlete(_athlete(1, "A", "QB", 1, overall=3), 2027)
    assert "analysis" not in row
    assert not any("prose" in str(v) for v in row.values())


def test_parse_athlete_uses_desktop_player_card_not_app_link():
    row = eb.parse_athlete(_athlete(77, "A", "QB", 1), 2027)
    assert row["espn_url"].startswith("https://www.espn.com/")


def test_parse_athlete_treats_zero_and_missing_as_unset():
    # ESPN sends speed=0 on every 2027 prospect and omits grade early in the
    # cycle; neither should become a fake 0 rank or grade.
    row = eb.parse_athlete(_athlete(5, "Unranked Guy", "CB", 1), 2027)
    assert row["overall_rank"] is None
    assert row["position_rank"] is None
    assert row["grade"] is None


# --- finalize_board ---------------------------------------------------------

def test_finalize_board_sorts_by_rank_with_unranked_last_and_names_colleges():
    rows = [
        eb.parse_athlete(_athlete(3, "Unranked", "S", 9), 2027),
        eb.parse_athlete(_athlete(2, "Second", "OT", 8, overall=2), 2027),
        eb.parse_athlete(_athlete(1, "First", "QB", 9, overall=1), 2027),
    ]
    board = eb.finalize_board(rows, {"8": "Alabama", "9": "Ohio State"})
    assert board["name"].tolist() == ["First", "Second", "Unranked"]
    assert board["college"].tolist() == ["Ohio State", "Alabama", "Ohio State"]
    assert list(board.columns) == eb.BOARD_COLUMNS
    assert pd.isna(board.loc[2, "overall_rank"])


def test_finalize_board_empty():
    board = eb.finalize_board([], {})
    assert board.empty and list(board.columns) == eb.BOARD_COLUMNS


# --- fetch_board with a fake session ----------------------------------------

class _FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


class _FakeSession:
    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def get(self, url, timeout=None):
        self.calls.append(url)
        for fragment, payload in self.routes.items():
            if fragment in url:
                return _FakeResponse(payload)
        raise AssertionError(f"unexpected URL {url}")


def test_fetch_board_resolves_refs_and_colleges_over_https():
    listing = {"count": 2, "pageCount": 1, "items": [
        {"$ref": f"{_API}/sports/football/leagues/nfl/seasons/2027/draft/athletes/11?lang=en"},
        {"$ref": f"{_API}/sports/football/leagues/nfl/seasons/2027/draft/athletes/22?lang=en"},
    ]}
    session = _FakeSession({
        "/draft/athletes?limit=1000&page=1": listing,
        "/draft/athletes/11": _athlete(11, "Second Guy", "EDGE", 333, overall=2),
        "/draft/athletes/22": _athlete(22, "First Guy", "QB", 333, overall=1),
        "/colleges/333": {"id": "333", "name": "Texas"},
    })
    board = eb.fetch_board(2027, session=session)

    assert board["name"].tolist() == ["First Guy", "Second Guy"]
    assert set(board["college"]) == {"Texas"}
    assert all(url.startswith("https://") for url in session.calls)
    assert sum("/colleges/333" in url for url in session.calls) == 1   # one lookup per college


def test_fetch_board_walks_every_page():
    ref = lambda i: {"$ref": f"{_API}/sports/football/leagues/nfl/seasons/2023/draft/athletes/{i}?lang=en"}
    session = _FakeSession({
        "/draft/athletes?limit=1000&page=1": {"count": 2, "pageCount": 2, "items": [ref(1)]},
        "/draft/athletes?limit=1000&page=2": {"count": 2, "pageCount": 2, "items": [ref(2)]},
        "/draft/athletes/1": _athlete(1, "Page One", "QB", 5, overall=1),
        "/draft/athletes/2": _athlete(2, "Page Two", "RB", 5, overall=2),
        "/colleges/5": {"name": "USC"},
    })
    assert eb.fetch_board(2023, session=session)["name"].tolist() == ["Page One", "Page Two"]


def test_fetch_board_refuses_to_silently_truncate():
    session = _FakeSession({"/draft/athletes?limit=1000&page=1": {"count": 1500, "pageCount": 1, "items": []}})
    with pytest.raises(RuntimeError):
        eb.fetch_board(2027, session=session)


# --- cache round-trip -------------------------------------------------------

def test_cache_round_trip_keeps_ids_as_strings_and_ranks_nullable(tmp_path, monkeypatch):
    monkeypatch.setattr(eb, "_CACHE_DIR", tmp_path)
    rows = [
        eb.parse_athlete(_athlete("0042", "Leading Zero", "QB", 1, overall=1), 2027),
        eb.parse_athlete(_athlete(7, "Unranked", "S", 1), 2027),
    ]
    board = eb.finalize_board(rows, {"1": "Georgia"})
    board.to_csv(eb._cache_path(2027), index=False)

    loaded = eb.download_board(2027)   # fresh cache -> no network
    assert loaded["espn_id"].tolist() == ["0042", "7"]
    assert loaded["overall_rank"].iloc[0] == 1
    assert pd.isna(loaded["overall_rank"].iloc[1])
    assert loaded["college"].tolist() == ["Georgia", "Georgia"]


# --- official draft order (Phase 12.2) --------------------------------------

@pytest.mark.parametrize("note, team", [
    ("From CLE", "CLE"), ("From KC through HOU", "KC"), ("", None), ("Compensatory", None),
])
def test_parse_trade_note(note, team):
    assert eb.parse_trade_note(note) == team


def test_parse_order_converts_espn_codes_and_marks_traded_picks():
    team_ref = lambda tid: {"$ref": f"{_API}/sports/football/leagues/nfl/seasons/2026/teams/{tid}?lang=en"}
    rounds = {"items": [{"number": 1, "picks": [
        {"pick": 2, "overall": 2, "round": 1, "traded": True, "tradeNote": "From WSH", "team": team_ref("14")},
        {"pick": 1, "overall": 1, "round": 1, "traded": False, "tradeNote": "", "team": team_ref("12"),
         "athlete": {"$ref": f"{_API}/sports/football/leagues/nfl/seasons/2026/draft/athletes/110770?lang=en"}},
    ]}]}
    order = eb.parse_order(rounds, {"14": "LA", "12": "KC"})
    assert order["overall"].tolist() == [1, 2]
    assert order["espn_id"].tolist() == ["110770", ""]      # pick 2 not made yet
    assert order.iloc[0][["current_team", "original_team", "is_traded"]].tolist() == ["KC", "KC", False]
    assert order.iloc[1][["current_team", "original_team", "is_traded"]].tolist() == ["LA", "WAS", True]


# --- upcoming_draft_year ----------------------------------------------------

@pytest.mark.parametrize("today, year", [
    (datetime(2026, 12, 6), 2027),   # mid-season -> next spring's draft
    (datetime(2027, 3, 1), 2027),    # pre-draft spring
    (datetime(2027, 4, 30), 2027),   # draft week
    (datetime(2027, 5, 1), 2028),    # after the draft
])
def test_upcoming_draft_year(today, year):
    assert eb.upcoming_draft_year(today) == year
