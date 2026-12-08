"""
Draft Class Quality Index — Draft_IQ/systems/class_quality.py

Ranks every draft class of the modern era (1980-present) by the career
value it produced, overall and per position group, with projections for
classes too young to be judged on accrued value alone.

Methodology
-----------
Player score  = w_av + 10*allpro + 3*probowls + 25*hof
  w_av is PFR's weighted career Approximate Value — the standard
  cross-era, cross-position career value metric. All-Pro/Pro Bowl/HOF
  bonuses weight star power above compiler value.

Slot expectation
  expected(pick) = mean player score at that pick across MATURE classes
  (1980-2012), smoothed. A class is judged on what it returned vs what
  its draft slots were expected to return, so a class isn't rewarded
  merely for having more picks.

Quality index = 100 * adjusted_class_score / expected_class_score
  100 = an exactly average class; >115 great; <85 weak.

Era fairness
  Only picks 1-224 count (7-round equivalent). Drafts had 12 rounds
  until 1993; uncapping would credit old classes for extra lottery
  tickets modern classes don't get.

Adjustments (curated CSVs in Draft_IQ/data/adjustments/)
  deceased_in_career.csv — players who passed away during their careers
    are EXEMPT: removed from both the class score and the expectation,
    so the class is judged as if the pick never happened.
  off_field_exits.csv — players removed from the league (or materially
    diminished) by suspensions/arrests count NEGATIVELY:
      contribution = score - 2 * severity * max(score, expected(pick))
    A severity-1.0 case wipes out the player's own value and subtracts
    the larger of (his value, his slot's expectation) again.

Maturity / projection
  Career AV accrues over ~13 seasons. Classes younger than that are
  scaled by the estimated share of career value already banked
  (_MATURITY_SHARE), and reported as projections with a rank range
  (+-20% at low maturity) rather than a final rank.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

_ADJUST_DIR = Path(__file__).parent.parent / "data" / "adjustments"

# Last season with completed stats (career AV through this year)
LAST_COMPLETED_SEASON = 2025

_MAX_PICK = 224          # 7-round-equivalent cutoff for era fairness
_MATURE_THROUGH = 2012   # classes used to build the slot-expectation curve

# Share of a class's eventual career AV banked after N seasons is derived
# EMPIRICALLY at runtime (see _accrual_share): for mature classes we know
# each player's career length, so assuming AV accrues uniformly across a
# player's seasons, share(N) = sum(w_av * min(N, career_len)/career_len)
# / sum(w_av). Front-loaded: ~12% after 1 season, ~55% after 5.
_FINAL_SHARE = 0.95   # treat classes at/above this share as final

# nflverse/PFR position labels → canonical groups.
# EDGE cannot be separated historically (4-3 DE vs 3-4 OLB), so edge
# rushers live under DL/LB according to their listed position.
_POS_GROUP: dict[str, str] = {
    "QB": "QB",
    "RB": "RB", "FB": "RB", "KR": "RB",
    "WR": "WR",
    "TE": "TE",
    "T": "OL", "OT": "OL", "G": "OL", "OG": "OL", "C": "OL", "OL": "OL",
    "DE": "DL", "DT": "DL", "NT": "DL", "DL": "DL",
    "LB": "LB", "OLB": "LB", "ILB": "LB",
    "CB": "CB",
    "S": "S", "FS": "S", "SAF": "S", "DB": "S",
    "K": "K/P", "P": "K/P", "LS": "K/P",
}

POSITION_GROUPS = ["QB", "RB", "WR", "TE", "OL", "DL", "LB", "CB", "S", "K/P"]

def canonical_position_group(position: str) -> str:
    """
    Any raw position abbreviation (QB, OT, OLB, FS, ...) -> one of the
    10 POSITION_GROUPS above, or 'OTHER'. Public wrapper around the
    _POS_GROUP mapping already used internally by _prepare() — GM_IQ
    reuses this so a GM's draft-niche and FA-niche positions land on
    the same axis (Market_IQ/Player_IQ use a different, EDGE-split
    11-group scheme for contract-market analysis, a deliberately
    different purpose from this cross-domain GM comparison).
    """
    return _POS_GROUP.get(position.upper(), "OTHER")

def _normalise_name(name: str) -> str:
    n = re.sub(r"[^a-z ]", "", str(name).lower().strip())
    # Strip generational suffixes so "Henry Ruggs III" matches "Henry Ruggs"
    return re.sub(r"\s+(jr|sr|ii|iii|iv|v)$", "", n).strip()

def _load_adjustments() -> tuple[dict, dict]:
    """Return ({(norm_name, year): notes}, {(norm_name, year): severity})."""
    deceased: dict[tuple[str, int], str] = {}
    p = _ADJUST_DIR / "deceased_in_career.csv"
    if p.exists():
        for _, r in pd.read_csv(p).iterrows():
            deceased[(_normalise_name(r.player_name), int(r.draft_year))] = str(r.notes)

    penalties: dict[tuple[str, int], float] = {}
    p = _ADJUST_DIR / "off_field_exits.csv"
    if p.exists():
        for _, r in pd.read_csv(p).iterrows():
            penalties[(_normalise_name(r.player_name), int(r.draft_year))] = float(r.severity)

    return deceased, penalties

# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------

def _prepare(draft_df: pd.DataFrame, max_pick: Optional[int] = _MAX_PICK) -> pd.DataFrame:
    """Add player_score, pos_group, adjustment flags to the raw picks (max_pick=None keeps every pick)."""
    df = draft_df.copy()
    if max_pick is not None:
        df = df[df["pick"] <= max_pick]

    for col in ("w_av", "allpro", "probowls"):
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)
    df["hof"] = df["hof"].fillna(False).astype(bool)

    df["player_score"] = (
        df["w_av"] + 10 * df["allpro"] + 3 * df["probowls"] + 25 * df["hof"]
    )
    df["pos_group"] = df["position"].map(_POS_GROUP).fillna("OTHER")

    deceased, penalties = _load_adjustments()
    keys = list(zip(df["pfr_player_name"].map(_normalise_name), df["season"].astype(int)))
    df["is_deceased_exempt"] = [k in deceased for k in keys]
    df["off_field_severity"] = [penalties.get(k, 0.0) for k in keys]
    return df

def _expectation_curve(
    prepared: pd.DataFrame,
    center_year: Optional[int] = None,
) -> np.ndarray:
    """
    expected[pick-1] = smoothed mean player_score at that pick across
    mature classes. Deceased-exempt players are excluded here too.

    center_year: judge against mature classes near that era (+-10 years,
    expanded to at least 8 classes). League-wide AV grew with expansion
    (28 -> 32 teams) and longer seasons, so a single 1980-2012 bar would
    systematically flatter modern classes.
    """
    mature = prepared[
        (prepared["season"] <= _MATURE_THROUGH) & (~prepared["is_deceased_exempt"])
    ]
    if center_year is not None:
        years = sorted(mature["season"].unique())
        sel = [y for y in years if abs(y - center_year) <= 10]
        if len(sel) < 8:
            sel = sorted(years, key=lambda y: abs(y - center_year))[:8]
        mature = mature[mature["season"].isin(sel)]

    by_pick = mature.groupby("pick")["player_score"].mean()
    raw = np.array([by_pick.get(p, np.nan) for p in range(1, _MAX_PICK + 1)])
    # Fill any gap, smooth with a rolling window, floor at 1
    raw = pd.Series(raw).interpolate(limit_direction="both")
    smooth = raw.rolling(15, center=True, min_periods=1).mean()
    return np.maximum(smooth.to_numpy(), 1.0)

def _accrual_share(prepared: pd.DataFrame, elapsed: int) -> float:
    """
    Empirical share of eventual class AV banked after `elapsed` seasons,
    from mature classes' career lengths (uniform per-season accrual).
    """
    if elapsed <= 0:
        return 0.0
    mature = prepared[
        (prepared["season"] <= _MATURE_THROUGH)
        & (prepared["w_av"] > 0)
        & prepared["to"].notna()
    ]
    career_len = (pd.to_numeric(mature["to"], errors="coerce")
                  - mature["season"] + 1).clip(lower=1)
    total = float(mature["w_av"].sum())
    if total <= 0:
        return 1.0
    banked = float((mature["w_av"] * np.minimum(elapsed, career_len) / career_len).sum())
    return banked / total

def _contribution(row: pd.Series, expected: np.ndarray) -> float:
    """One player's (possibly penalized) contribution to his class."""
    score = float(row["player_score"])
    sev = float(row["off_field_severity"])
    if sev > 0:
        slot_exp = float(expected[int(row["pick"]) - 1])
        score = score - 2.0 * sev * max(score, slot_exp)
    return score

# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def pick_value_vs_expectation(
    draft_df: pd.DataFrame,
    season: int,
    pick: int,
    center_year: Optional[int] = None,
    project_to_maturity: bool = False,
    _prepared: Optional[pd.DataFrame] = None,
    _expected: Optional[np.ndarray] = None,
) -> Optional[dict]:
    """
    Per-pick value vs. slot expectation, for callers outside this module
    (GM_IQ's draft value index) that need pick-level results instead of
    class_rankings()'s per-season aggregates. Thin wrapper around the
    existing _prepare/_expectation_curve/_contribution — no new math.

    Returns {'player_name', 'pos_group', 'score', 'slot_expectation',
    'contribution', 'hit', 'maturity'}, or None if that pick isn't in
    draft_df, is deceased-exempt, or (project_to_maturity=True only) has
    zero elapsed seasons to project from.

    hit = contribution >= slot_expectation.

    project_to_maturity: slot_expectation is built from FULLY MATURE
    classes (season <= _MATURE_THROUGH) — comparing a recent pick's raw,
    not-yet-accrued contribution against that baseline unfairly penalizes
    every recent pick regardless of how good it turns out to be, the same
    problem class_rankings() solves for whole classes via maturity-scaling
    (see _accrual_share). When True, contribution is divided by this
    pick's empirical maturity share (elapsed = LAST_COMPLETED_SEASON -
    season + 1) to estimate its eventual value before comparing to
    slot_expectation — matching class_rankings()'s own `raw_index /
    maturity` treatment, not new math. Off by default so existing
    class_detail()-style callers are unaffected.

    _prepared/_expected are an optional memoization passthrough for bulk
    callers scoring many picks (e.g. every pick in a GM's tenure) so the
    whole-dataset prepare + per-season expectation curve isn't recomputed
    once per pick — pass the outputs of _prepare()/_expectation_curve()
    straight through if you already have them.
    """
    prepared = _prepared if _prepared is not None else _prepare(draft_df)
    row = prepared[(prepared["season"] == season) & (prepared["pick"] == pick)]
    if row.empty or bool(row.iloc[0]["is_deceased_exempt"]):
        return None
    r = row.iloc[0]

    expected = _expected if _expected is not None else _expectation_curve(
        prepared, center_year=center_year if center_year is not None else season
    )
    slot_exp = float(expected[int(pick) - 1])
    contribution = _contribution(r, expected)

    maturity = 1.0
    if project_to_maturity:
        elapsed = LAST_COMPLETED_SEASON - int(season) + 1
        maturity = min(_accrual_share(prepared, elapsed), 1.0)
        if maturity <= 0.0:
            return None
        contribution = contribution / maturity

    return {
        "player_name": r["pfr_player_name"],
        "pos_group": r["pos_group"],
        "score": float(r["player_score"]),
        "slot_expectation": slot_exp,
        "contribution": contribution,
        "hit": contribution >= slot_exp,
        "maturity": maturity,
    }

REDRAFT_EARLY_SEASONS = 3   # a class with fewer completed seasons is an "early read"


def redraft_ranks(draft_df: pd.DataFrame, season: int, _prepared_all: Optional[pd.DataFrame] = None) -> pd.DataFrame:
    """
    Phase 15.2 (and Phase 18's Hindsight Redraft): one class, every pick
    (comp picks past #224 included), re-ranked by what the player became.

    The score is this module's existing player contribution (weighted AV
    plus All-Pro, Pro Bowl and Hall of Fame credit, with the curated
    off-field penalties). Every pick in a class has the same maturity, so
    ranking raw contributions within the class is the same as ranking
    projected ones: no new math.

    Returns one row per pick: pick, player_name, pos_group, contribution,
    redraft_slot (1 = best player in the class), and status:
      FINAL    at least REDRAFT_EARLY_SEASONS completed seasons
      EARLY    played, but fewer seasons than that (a rough read)
      NO DATA  not played yet (or not drafted yet)
    """
    prepared = _prepared_all if _prepared_all is not None else _prepare(draft_df, max_pick=None)
    cls = prepared[prepared["season"] == season]
    cols = ["pick", "player_name", "pos_group", "contribution", "redraft_slot", "status"]
    if cls.empty:
        return pd.DataFrame(columns=cols)

    expected = _expectation_curve(prepared[prepared["pick"] <= _MAX_PICK], center_year=season)
    # Picks past the curve's end use its last slot for the off-field penalty.
    capped = cls.assign(pick=cls["pick"].clip(upper=_MAX_PICK))
    contribution = [_contribution(r, expected) for _, r in capped.iterrows()]
    out = pd.DataFrame({
        "pick": cls["pick"].astype(int).to_numpy(),
        "player_name": cls["pfr_player_name"].to_numpy(),
        "pos_group": cls["pos_group"].to_numpy(),
        "contribution": contribution,
    }).sort_values(["contribution", "pick"], ascending=[False, True]).reset_index(drop=True)
    out["redraft_slot"] = out.index + 1

    elapsed = LAST_COMPLETED_SEASON - int(season) + 1
    out["status"] = "NO DATA" if elapsed <= 0 else ("EARLY" if elapsed < REDRAFT_EARLY_SEASONS else "FINAL")
    return out.sort_values("pick").reset_index(drop=True)[cols]


def class_rankings(
    draft_df: pd.DataFrame,
    position: Optional[str] = None,
    start: int = 1980,
    end: Optional[int] = None,
) -> pd.DataFrame:
    """
    Rank draft classes by quality index.

    position: canonical group (QB, WR, ...) to rank positional class
    quality; None ranks whole classes.

    Returns a DataFrame sorted best-first with columns:
      season, index (final or projected), raw_index, maturity, status,
      rank_low/rank_high (projection uncertainty), n_picks, top_players
    """
    prepared_all = _prepare(draft_df)

    # Era-windowed slot expectations, cached per class year
    curve_cache: dict[int, np.ndarray] = {}

    def _expected_for(year: int) -> np.ndarray:
        if year not in curve_cache:
            curve_cache[year] = _expectation_curve(prepared_all, center_year=year)
        return curve_cache[year]

    # Maturity curve comes from ALL positions (career-length behaviour is
    # universal); cache per elapsed-N so we compute each value once.
    share_cache: dict[int, float] = {}

    def _maturity(elapsed: int) -> float:
        if elapsed not in share_cache:
            share_cache[elapsed] = min(_accrual_share(prepared_all, elapsed), 1.0)
        return share_cache[elapsed]

    prepared = prepared_all
    if position:
        pos = position.upper()
        if pos not in POSITION_GROUPS:
            raise ValueError(f"Unknown position group {position!r}; use one of {POSITION_GROUPS}")
        prepared = prepared_all[prepared_all["pos_group"] == pos]

    end = end or int(prepared["season"].max())
    rows = []
    for season, grp in prepared.groupby("season"):
        season = int(season)
        if season < start or season > end:
            continue

        scored = grp[~grp["is_deceased_exempt"]]
        if scored.empty:
            continue

        expected = _expected_for(season)
        adjusted = sum(_contribution(r, expected) for _, r in scored.iterrows())
        exp_total = float(sum(expected[int(p) - 1] for p in scored["pick"]))
        if exp_total <= 0:
            continue
        raw_index = 100.0 * adjusted / exp_total

        elapsed = LAST_COMPLETED_SEASON - season + 1
        maturity = _maturity(elapsed)

        if maturity <= 0.0:
            # Drafted but no seasons played — nothing to project from
            index, status, spread = float("nan"), "NO DATA", 0.0
        elif maturity >= _FINAL_SHARE:
            index, status, spread = raw_index / maturity, "FINAL", 0.0
        else:
            index = raw_index / maturity
            status = "PROJECTED"
            spread = index * 0.20 * (1.0 - maturity)  # wider when younger

        top = (scored.assign(c=[_contribution(r, expected) for _, r in scored.iterrows()])
                      .nlargest(3, "c")["pfr_player_name"].tolist())

        rows.append({
            "season": season,
            "index": round(index, 1) if index == index else None,
            "raw_index": round(raw_index, 1),
            "maturity": round(maturity, 2),
            "status": status,
            "spread": round(spread, 1),
            "n_picks": len(scored),
            "n_exempt": int(grp["is_deceased_exempt"].sum()),
            "n_penalized": int((grp["off_field_severity"] > 0).sum()),
            "top_players": ", ".join(top),
        })

    out = pd.DataFrame(rows)
    ranked = out[out["index"].notna()].sort_values("index", ascending=False).reset_index(drop=True)
    ranked["rank"] = ranked.index + 1

    # Projection rank range: where index +- spread would land
    finals = ranked[ranked["status"] == "FINAL"]["index"].to_numpy()
    lo_ranks, hi_ranks = [], []
    for _, r in ranked.iterrows():
        if r["status"] == "PROJECTED" and r["spread"] > 0:
            hi = 1 + int((finals > r["index"] + r["spread"]).sum())
            lo = 1 + int((finals > r["index"] - r["spread"]).sum())
            hi_ranks.append(hi)
            lo_ranks.append(lo)
        else:
            hi_ranks.append(int(r["rank"]))
            lo_ranks.append(int(r["rank"]))
    ranked["rank_best"] = hi_ranks
    ranked["rank_worst"] = lo_ranks

    no_data = out[out["index"].isna()]
    if not no_data.empty:
        no_data = no_data.assign(rank=None, rank_best=None, rank_worst=None)
        ranked = pd.concat([ranked, no_data], ignore_index=True)
    return ranked

def class_detail(
    draft_df: pd.DataFrame,
    season: int,
    position: Optional[str] = None,
    top_n: int = 15,
) -> pd.DataFrame:
    """Per-player breakdown of one class: score, slot expectation, delta."""
    prepared = _prepare(draft_df)
    expected = _expectation_curve(prepared, center_year=season)

    grp = prepared[prepared["season"] == season]
    if position:
        grp = grp[grp["pos_group"] == position.upper()]

    rows = []
    for _, r in grp.iterrows():
        slot_exp = float(expected[int(r["pick"]) - 1])
        if r["is_deceased_exempt"]:
            contrib, note = None, "EXEMPT (deceased in career)"
        else:
            contrib = _contribution(r, expected)
            note = (f"OFF-FIELD PENALTY (sev {r['off_field_severity']:.2f})"
                    if r["off_field_severity"] > 0 else "")
        rows.append({
            "pick": int(r["pick"]),
            "player": r["pfr_player_name"],
            "pos": r["pos_group"],
            "team": r["team"],
            "score": round(float(r["player_score"]), 1),
            "slot_exp": round(slot_exp, 1),
            "contribution": round(contrib, 1) if contrib is not None else None,
            "note": note,
        })
    df = pd.DataFrame(rows)
    df["_sort"] = df["contribution"].fillna(-9999)
    return (df.sort_values("_sort", ascending=False)
              .drop(columns="_sort").head(top_n).reset_index(drop=True))
