"""
Core/franchise.py — franchise identity across relocations.

Core/team.py's PFR_TEAM_MAP already carries historical abbreviations
(OAK, SDG, STL, RAM, HTX) as separate, unlinked entries, because
draft_history.csv / contract_history.csv rows correctly use the
season-appropriate abbreviation for their era. What's missing is a way
to ask "every abbreviation this franchise has ever played under," which
GM_IQ needs so a tenure curated against one convenient abbreviation
(e.g. "LVR") still matches that franchise's Oakland-era rows too.

No season-cutover logic is needed here — the map is a flat,
season-independent lookup. HTX/HOU isn't a relocation at all, just two
abbreviation conventions for the same continuous Texans franchise
across data sources; it's handled identically to the real relocations.
"""

from Core.team import PFR_TEAM_MAP

_ALIASES: dict[str, str] = {
    "OAK": "RAIDERS", "LVR": "RAIDERS",
    "SDG": "CHARGERS", "LAC": "CHARGERS",
    "STL": "RAMS", "RAM": "RAMS", "LAR": "RAMS",
    "HTX": "TEXANS", "HOU": "TEXANS",
    "WAS": "WASHINGTON",
}

FRANCHISE_ALIASES: dict[str, str] = {
    **{abbr: abbr for abbr in PFR_TEAM_MAP},
    **_ALIASES,
}


def canonical_franchise_id(abbr: str) -> str:
    """Any PFR/nflverse abbreviation -> a stable id spanning relocations."""
    return FRANCHISE_ALIASES.get(abbr.upper(), abbr.upper())


def abbrs_for_franchise(canonical_id: str) -> list[str]:
    """
    Inverse: every abbreviation this franchise has ever used. An
    abbreviation that isn't in PFR_TEAM_MAP/_ALIASES at all (e.g. a typo,
    or a team this map hasn't been taught about yet) has no entries
    mapping to it — falls back to treating it as its own single-abbreviation
    franchise rather than silently returning an empty list, which would
    make every one of that franchise's GM tenures score zero picks.
    """
    canonical_id = canonical_id.upper()
    found = sorted(a for a, c in FRANCHISE_ALIASES.items() if c == canonical_id)
    return found or [canonical_id]
