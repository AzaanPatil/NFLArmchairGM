from Core.franchise import abbrs_for_franchise, canonical_franchise_id


def test_relocated_franchises_resolve_to_same_canonical_id():
    assert canonical_franchise_id("OAK") == canonical_franchise_id("LVR")
    assert canonical_franchise_id("SDG") == canonical_franchise_id("LAC")
    assert canonical_franchise_id("STL") == canonical_franchise_id("RAM") == canonical_franchise_id("LAR")
    assert canonical_franchise_id("HTX") == canonical_franchise_id("HOU")


def test_non_relocated_team_is_its_own_canonical_id():
    assert canonical_franchise_id("DAL") == "DAL"
    assert canonical_franchise_id("dal") == "DAL"  # case-insensitive


def test_abbrs_for_franchise_is_the_inverse_lookup():
    assert abbrs_for_franchise("RAIDERS") == ["LVR", "OAK"]
    assert abbrs_for_franchise("CHARGERS") == ["LAC", "SDG"]
    assert abbrs_for_franchise("RAMS") == ["LAR", "RAM", "STL"]
    assert abbrs_for_franchise("TEXANS") == ["HOU", "HTX"]
    assert abbrs_for_franchise("DAL") == ["DAL"]


def test_round_trip_every_alias_resolves_back_to_a_group_containing_itself():
    for abbr in ["OAK", "LVR", "SDG", "LAC", "STL", "RAM", "LAR", "HTX", "HOU", "WAS", "DAL"]:
        group = abbrs_for_franchise(canonical_franchise_id(abbr))
        assert abbr in group


def test_unmapped_abbreviation_falls_back_to_itself_not_an_empty_list():
    # A typo'd or not-yet-taught-about abbreviation must never silently
    # resolve to zero abbreviations -- that would make every one of that
    # franchise's GM tenures match zero picks/contracts/trades.
    assert abbrs_for_franchise("ZZZ") == ["ZZZ"]
    assert abbrs_for_franchise(canonical_franchise_id("ZZZ")) == ["ZZZ"]
