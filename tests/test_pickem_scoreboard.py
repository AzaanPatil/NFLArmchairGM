"""Tests for pickem.scoreboard (Phase 13.1): ESPN scoreboard parsing, no network."""

from datetime import date, datetime, timezone

import pytest

from pickem import scoreboard as sb


def _event(home="NE", away="MIN", state="pre", completed=False, name="STATUS_SCHEDULED",
           home_score="0", away_score="0", date_str="2026-12-11T01:15Z", kind="STD", event_id="401873109"):
    return {
        "id": event_id,
        "date": date_str,
        "status": {"type": {"state": state, "completed": completed, "name": name}},
        "competitions": [{
            "type": {"abbreviation": kind},
            "competitors": [
                {"homeAway": "home", "team": {"abbreviation": home}, "score": home_score},
                {"homeAway": "away", "team": {"abbreviation": away}, "score": away_score},
            ],
        }],
    }


def test_scheduled_game_has_utc_kickoff_and_no_scores_yet():
    row = sb.parse_event(_event(), 2026, sb.REGULAR, 14)
    assert row["kickoff"] == datetime(2026, 12, 11, 1, 15, tzinfo=timezone.utc)
    assert row["status"] == sb.SCHEDULED
    assert row["home_score"] is None and row["away_score"] is None     # ESPN's 0-0 isn't a score yet
    assert (row["season"], row["season_type"], row["week"], row["round"]) == (2026, "REG", 14, "")


def test_final_and_live_games_keep_scores():
    final = sb.parse_event(_event(state="post", completed=True, name="STATUS_FINAL",
                                  home_score="10", away_score="17"), 2026, sb.REGULAR, 13)
    assert final["status"] == sb.FINAL and (final["home_score"], final["away_score"]) == (10, 17)
    live = sb.parse_event(_event(state="in", name="STATUS_IN_PROGRESS", home_score="7", away_score="3"),
                          2026, sb.REGULAR, 14)
    assert live["status"] == sb.IN_PROGRESS and live["home_score"] == 7


def test_unset_kickoff_times_are_flagged():
    event = _event(date_str="2026-12-27T05:00Z")
    assert sb.parse_event(event, 2026, sb.REGULAR, 16)["kickoff_tbd"] is False      # no flag sent: trust the time
    event["competitions"][0]["timeValid"] = False
    assert sb.parse_event(event, 2026, sb.REGULAR, 16)["kickoff_tbd"] is True


def test_espn_abbreviations_become_our_team_codes():
    row = sb.parse_event(_event(home="LAR", away="WSH"), 2026, sb.REGULAR, 14)
    assert (row["home_team"], row["away_team"]) == ("LA", "WAS")


def test_tbd_playoff_slots_and_the_pro_bowl_are_skipped():
    assert sb.parse_event(_event(home="TBD", away="TBD"), 2026, sb.POSTSEASON, 1) is None
    assert sb.parse_event(_event(home="AFC", away="NFC", kind="ALLSTAR"), 2026, sb.POSTSEASON, 4) is None


def test_playoff_rounds_are_labelled():
    assert sb.parse_event(_event(), 2026, sb.POSTSEASON, 1)["round"] == "WC"
    assert sb.parse_event(_event(), 2026, sb.POSTSEASON, 5)["round"] == "SB"


@pytest.mark.parametrize("name,expected", [("STATUS_POSTPONED", sb.POSTPONED), ("STATUS_CANCELED", sb.CANCELED)])
def test_postponed_and_canceled(name, expected):
    assert sb.parse_event(_event(name=name), 2026, sb.REGULAR, 14)["status"] == expected


def test_schedule_weeks_skip_the_pro_bowl():
    weeks = sb.schedule_weeks()
    assert len(weeks) == 18 + 4
    assert (sb.POSTSEASON, 4) not in weeks and (sb.POSTSEASON, 5) in weeks


def test_january_games_belong_to_last_years_season():
    assert sb.current_season(date(2027, 1, 16)) == 2026
    assert sb.current_season(date(2027, 2, 14)) == 2026
    assert sb.current_season(date(2026, 12, 7)) == 2026
    assert sb.current_season(date(2027, 9, 9)) == 2027


def test_fetch_week_raises_on_http_errors():
    class Resp:
        def raise_for_status(self):
            raise RuntimeError("503")

    class Session:
        def get(self, *a, **k):
            return Resp()

    with pytest.raises(RuntimeError):
        sb.fetch_week(2026, sb.REGULAR, 14, session=Session())
