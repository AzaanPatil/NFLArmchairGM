from Core.franchise import (
    abbr_from_nickname,
    abbrs_for_franchise,
    canonical_franchise_id,
    canonical_franchise_id_from_nickname,
)


def test_relocated_franchises_resolve_to_same_canonical_id():
    assert canonical_franchise_id("OAK") == canonical_franchise_id("LVR") == canonical_franchise_id("LV")
    assert canonical_franchise_id("SDG") == canonical_franchise_id("LAC") == canonical_franchise_id("SD")
    assert (canonical_franchise_id("STL") == canonical_franchise_id("RAM")
            == canonical_franchise_id("LAR") == canonical_franchise_id("LA"))
    assert canonical_franchise_id("HTX") == canonical_franchise_id("HOU")


def test_nflverse_convention_codes_resolve_to_same_canonical_id_as_pfr_codes():
    # games.csv (Phase 10, Coach_IQ) uses nflverse's own team-code
    # convention for non-relocated teams too (GB/KC/NE/NO/SF/TB), which
    # differs from PFR_TEAM_MAP's codes (GNB/KAN/NWE/NOR/SFO/TAM) --
    # confirmed by downloading games.csv directly and diffing its team
    # codes against PFR_TEAM_MAP's keys.
    assert canonical_franchise_id("GB") == canonical_franchise_id("GNB")
    assert canonical_franchise_id("KC") == canonical_franchise_id("KAN")
    assert canonical_franchise_id("NE") == canonical_franchise_id("NWE")
    assert canonical_franchise_id("NO") == canonical_franchise_id("NOR")
    assert canonical_franchise_id("SF") == canonical_franchise_id("SFO")
    assert canonical_franchise_id("TB") == canonical_franchise_id("TAM")


def test_non_relocated_team_is_its_own_canonical_id():
    assert canonical_franchise_id("DAL") == "DAL"
    assert canonical_franchise_id("dal") == "DAL"  # case-insensitive


def test_abbrs_for_franchise_is_the_inverse_lookup():
    assert abbrs_for_franchise("RAIDERS") == ["LV", "LVR", "OAK"]
    assert abbrs_for_franchise("CHARGERS") == ["LAC", "SD", "SDG"]
    assert abbrs_for_franchise("RAMS") == ["LA", "LAR", "RAM", "STL"]
    assert abbrs_for_franchise("TEXANS") == ["HOU", "HTX"]
    assert abbrs_for_franchise("GNB") == ["GB", "GNB"]
    assert abbrs_for_franchise("DAL") == ["DAL"]


def test_round_trip_every_alias_resolves_back_to_a_group_containing_itself():
    for abbr in [
        "OAK", "LVR", "LV", "SDG", "LAC", "SD", "STL", "RAM", "LAR", "LA",
        "HTX", "HOU", "WAS", "DAL", "GB", "KC", "NE", "NO", "SF", "TB",
    ]:
        group = abbrs_for_franchise(canonical_franchise_id(abbr))
        assert abbr in group


def test_unmapped_abbreviation_falls_back_to_itself_not_an_empty_list():
    # A typo'd or not-yet-taught-about abbreviation must never silently
    # resolve to zero abbreviations -- that would make every one of that
    # franchise's GM tenures match zero picks/contracts/trades.
    assert abbrs_for_franchise("ZZZ") == ["ZZZ"]
    assert abbrs_for_franchise(canonical_franchise_id("ZZZ")) == ["ZZZ"]


def test_nickname_resolves_to_the_same_canonical_id_as_its_abbreviation():
    assert canonical_franchise_id_from_nickname("Bengals") == canonical_franchise_id("CIN")
    # Relocated franchise: OTC's current nickname for the Rams still
    # resolves to the same canonical id as any of its historical abbrs.
    assert canonical_franchise_id_from_nickname("Rams") == canonical_franchise_id("STL")


def test_unrecognized_nickname_returns_none():
    assert canonical_franchise_id_from_nickname("GB/NYJ") is None
    assert canonical_franchise_id_from_nickname("Not A Team") is None


def test_abbr_from_nickname_returns_a_real_abbreviation_not_a_franchise_id():
    # Regression guard: abbr_from_nickname must return something
    # abbrs_for_franchise()'s output would actually contain -- a bug
    # here previously had "Chargers" resolving to the literal string
    # "CHARGERS" (a canonical franchise id, not a real abbreviation),
    # which silently matched zero rows in any team-abbreviation-keyed
    # source table (contract_history joined against gm tenures).
    abbr = abbr_from_nickname("Chargers")
    assert abbr in abbrs_for_franchise(canonical_franchise_id(abbr))
    assert abbr in ("LAC", "SDG")

    assert abbr_from_nickname("Bengals") == "CIN"
    assert abbr_from_nickname("GB/NYJ") is None


# --- Phase 12: current team codes ---------------------------------------------

import pytest

from Core.franchise import CURRENT_TEAM_CODES, current_team_code, current_team_info


@pytest.mark.parametrize("raw, code", [
    ("KAN", "KC"), ("KC", "KC"), ("STL", "LA"), ("LAR", "LA"), ("RAM", "LA"),
    ("OAK", "LV"), ("LVR", "LV"), ("SDG", "LAC"), ("HTX", "HOU"),
    ("WSH", "WAS"), ("GNB", "GB"), ("TAM", "TB"),
    ("Chiefs", "KC"), ("Commanders", "WAS"), ("49ers", "SF"),
])
def test_current_team_code_accepts_every_convention(raw, code):
    assert current_team_code(raw) == code


def test_current_team_code_rejects_unknown_teams():
    with pytest.raises(KeyError):
        current_team_code("XYZ")


def test_current_codes_cover_eight_four_team_divisions():
    from collections import Counter
    divisions = Counter((current_team_info(c).conference, current_team_info(c).division)
                        for c in CURRENT_TEAM_CODES)
    assert len(CURRENT_TEAM_CODES) == 32 and len(divisions) == 8
    assert set(divisions.values()) == {4}
