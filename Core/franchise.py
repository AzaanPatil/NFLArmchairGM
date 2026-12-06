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

Phase 10 addition: nflverse's games.csv (Coach_IQ's source of truth for
head-coach identity/record) uses nflverse's OWN team-code convention
(GB, KC, LA, LV, NE, NO, SD, SF, TB, ...), which is DIFFERENT from
PFR_TEAM_MAP's codes (GNB, KAN, LAR, LVR, NWE, NOR, SDG, SFO, TAM) —
confirmed by downloading games.csv directly and diffing its team-code
set against PFR_TEAM_MAP's keys. Left unmapped, 9 franchises' games
would silently resolve to zero coaching data. LA (post-2020 nflverse
convention) means the Rams specifically, not the Chargers — LAC is
already its own unambiguous code in both conventions.
"""

from typing import Optional

from Core.team import PFR_TEAM_MAP

_ALIASES: dict[str, str] = {
    "OAK": "RAIDERS", "LVR": "RAIDERS", "LV": "RAIDERS",
    "SDG": "CHARGERS", "LAC": "CHARGERS", "SD": "CHARGERS",
    "STL": "RAMS", "RAM": "RAMS", "LAR": "RAMS", "LA": "RAMS",
    "HTX": "TEXANS", "HOU": "TEXANS",
    "WAS": "WASHINGTON", "WSH": "WASHINGTON",   # WSH = ESPN's code (Phase 12)
    # nflverse-convention codes for non-relocated teams: map straight to
    # the existing PFR_TEAM_MAP code (already its own canonical id via
    # the base comprehension below) rather than inventing a new string —
    # there's no ambiguity here the way there is for a real relocation.
    "GB": "GNB", "KC": "KAN", "NE": "NWE", "NO": "NOR", "SF": "SFO", "TB": "TAM",
}

FRANCHISE_ALIASES: dict[str, str] = {
    **{abbr: abbr for abbr in PFR_TEAM_MAP},
    **_ALIASES,
}

# OTC's contract-history/contracts CSVs use team NICKNAMES ("Bengals"),
# not PFR abbreviations, unlike draft_history.csv/trades.csv. Build the
# reverse lookup from the same PFR_TEAM_MAP source of truth rather than
# a second hand-maintained table. Duplicate nicknames across relocated
# franchises (e.g. "Raiders" for both OAK and LVR) resolve to whichever
# abbreviation the dict comprehension writes last — harmless, since
# canonical_franchise_id() maps either alias to the same franchise id.
_NICKNAME_TO_ABBR: dict[str, str] = {t.name: abbr for abbr, t in PFR_TEAM_MAP.items()}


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


def abbr_from_nickname(nickname: str) -> Optional[str]:
    """
    'Bengals' -> 'CIN', or None if the nickname isn't recognized (e.g. a
    "/"-joined multi-team string — callers should split and resolve
    those themselves, or skip the row; a full name has no sensible
    single-abbreviation fallback the way an unknown abbreviation does
    in abbrs_for_franchise()).

    Returns a real PFR abbreviation, NOT a canonical franchise id — use
    this (not canonical_franchise_id_from_nickname) wherever the result
    feeds into tenure_rows()/abbrs_for_franchise(), which both operate
    on abbreviations. A relocated franchise's current nickname resolves
    to whichever of its abbreviations PFR_TEAM_MAP lists last (e.g.
    "Rams" -> one of LAR/RAM/STL) — any of them is equally correct,
    since canonical_franchise_id() treats them as interchangeable.
    """
    return _NICKNAME_TO_ABBR.get(nickname.strip())


def canonical_franchise_id_from_nickname(nickname: str) -> Optional[str]:
    """'Bengals' -> 'CIN' -> canonical id spanning relocations, or None if unrecognized."""
    abbr = abbr_from_nickname(nickname)
    return canonical_franchise_id(abbr) if abbr else None


# ---------------------------------------------------------------------------
# Phase 12: one storage convention for the 32 CURRENT franchises
# ---------------------------------------------------------------------------
# The mock draft joins nflverse games/trades (KC, LA, LV ...), ESPN
# (KC, LAR, WSH ...), OTC nicknames ("Chiefs") and PFR codes (KAN, LAR ...).
# It stores nflverse's codes, since two of the four sources already use
# them, and converts everything else on the way in.

CURRENT_TEAM_CODES: tuple[str, ...] = (
    "ARI", "ATL", "BAL", "BUF", "CAR", "CHI", "CIN", "CLE",
    "DAL", "DEN", "DET", "GB", "HOU", "IND", "JAX", "KC",
    "LA", "LAC", "LV", "MIA", "MIN", "NE", "NO", "NYG",
    "NYJ", "PHI", "PIT", "SEA", "SF", "TB", "TEN", "WAS",
)
_CURRENT_BY_FRANCHISE: dict[str, str] = {canonical_franchise_id(c): c for c in CURRENT_TEAM_CODES}


def current_team_code(abbr_or_nickname: str) -> str:
    """
    Any PFR / nflverse / ESPN abbreviation, or an OTC nickname, -> the
    franchise's current nflverse code ('KAN' -> 'KC', 'STL' -> 'LA',
    'WSH' -> 'WAS', 'Chiefs' -> 'KC'). Raises KeyError when it's not
    recognized, rather than letting an unmatched team silently drop out.
    """
    value = abbr_or_nickname.strip()
    abbr = abbr_from_nickname(value) or value
    franchise = canonical_franchise_id(abbr)
    if franchise not in _CURRENT_BY_FRANCHISE:
        raise KeyError(f"Unrecognized team: {abbr_or_nickname!r}")
    return _CURRENT_BY_FRANCHISE[franchise]


def current_team_info(code: str):
    """Conference/division/name for a current team code, via PFR_TEAM_MAP."""
    franchise = canonical_franchise_id(current_team_code(code))
    for abbr, team in PFR_TEAM_MAP.items():
        if canonical_franchise_id(abbr) == franchise:
            return team
    raise KeyError(f"No PFR_TEAM_MAP entry for {code!r}")
