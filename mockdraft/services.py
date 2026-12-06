"""
mockdraft/services.py — the rules behind the mock draft API (Phase 12.5).

Views stay thin: everything about beta access, ownership, creating a
draft, replaying it and turning it into JSON lives here.
"""

from __future__ import annotations

import secrets
from dataclasses import asdict

import pandas as pd
from django.db import transaction

from Draft_IQ.systems.draft_value import get_pick_value
from Draft_IQ.systems.mock_draft import DEFAULT_CHAOS, TRADE_PREMIUM, MockDraft, future_pick_value
from mockdraft.models import DraftOrderSlot, MockDraftSession, MockDraftYear, Prospect, TeamNeed

MAX_ROUNDS = 7
MAX_ACTIVE_DRAFTS = 25          # per owner, so a Guest can't fill the database
GUEST_SESSION_KEY = "mock_drafts"


class MockDraftError(Exception):
    """A request that breaks a mock draft rule (shown to the user as a 400)."""


class BetaYearError(Exception):
    """A non-admin asked for a draft year that's still in beta (a 403)."""


# ---------------------------------------------------------------------------
# Beta access
# ---------------------------------------------------------------------------

def is_public(year: int) -> bool:
    return MockDraftYear.objects.filter(year=year, is_public=True).exists()


def require_year_access(user, year: int) -> None:
    if not (getattr(user, "is_staff", False) or is_public(year)):
        raise BetaYearError(f"The {year} mock draft is in beta and not open yet.")


def set_year_visibility(admin_user, year: int, public: bool) -> MockDraftYear:
    from sitecontrol.services import _log

    row, _ = MockDraftYear.objects.update_or_create(year=year, defaults={"is_public": public})
    _log(admin_user, "mockdraft_year", f"{year} mock draft -> {'public' if public else 'beta'}",
         {"year": year, "is_public": public})
    return row


def max_rounds(year: int) -> int:
    """As many full rounds as the board can fill: the 2027 board had 50 prospects in Dec 2026 (1 round)."""
    return min(MAX_ROUNDS, Prospect.objects.filter(year=year).count() // 32)


def year_summaries(user) -> list[dict]:
    # A year is playable only with both a board and an order (e.g. the 2026
    # board is imported for backtesting, but 2026 has no DraftOrderSlot rows).
    years = sorted(set(Prospect.objects.values_list("year", flat=True))
                   & set(DraftOrderSlot.objects.values_list("year", flat=True)), reverse=True)
    public = set(MockDraftYear.objects.filter(is_public=True).values_list("year", flat=True))
    out = []
    for year in years:
        if year not in public and not getattr(user, "is_staff", False):
            continue
        first_slot = DraftOrderSlot.objects.filter(year=year).first()
        out.append({
            "year": year,
            "is_public": year in public,
            "prospects": Prospect.objects.filter(year=year).count(),
            "ranked_prospects": Prospect.objects.filter(year=year, overall_rank__isnull=False).count(),
            "order_source": first_slot.source if first_slot else None,
            "max_rounds": max_rounds(year),
        })
    return out


# ---------------------------------------------------------------------------
# Ownership (signed-in users by account, Guests by browser session)
# ---------------------------------------------------------------------------

def _guest_ids(request) -> list[str]:
    return list(request.session.get(GUEST_SESSION_KEY, []))


def _remember_for_guest(request, draft_id) -> None:
    request.session[GUEST_SESSION_KEY] = _guest_ids(request) + [str(draft_id)]


def owned_drafts(request):
    """
    The requester's drafts. A signed-in user also claims any Guest drafts
    their session made before they logged in.
    """
    ids = _guest_ids(request)
    if request.user.is_authenticated:
        if ids:
            MockDraftSession.objects.filter(id__in=ids, owner__isnull=True).update(owner=request.user)
        return MockDraftSession.objects.filter(owner=request.user)
    return MockDraftSession.objects.filter(id__in=ids, owner__isnull=True)


def get_owned(request, draft_id) -> MockDraftSession:
    """The requester's draft, or DoesNotExist (shown as a 404 so ids can't be probed)."""
    draft = owned_drafts(request).get(id=draft_id)
    require_year_access(request.user, draft.year)
    return draft


# ---------------------------------------------------------------------------
# Creating and replaying drafts
# ---------------------------------------------------------------------------

def snapshot_inputs(year: int) -> dict:
    board = list(Prospect.objects.filter(year=year).values(
        "espn_id", "name", "position", "position_group", "college", "overall_rank", "grade", "espn_url"))
    order = list(DraftOrderSlot.objects.filter(year=year).values(
        "overall", "round", "pick_in_round", "original_team", "current_team", "is_traded", "note", "source"))
    needs: dict[str, dict[str, float]] = {}
    for n in TeamNeed.objects.all():
        needs.setdefault(n.team, {})[n.position_group] = n.need_score
    return {"board": board, "order": order, "needs": needs,
            "order_source": order[0]["source"] if order else None}


def engine(draft: MockDraftSession) -> MockDraft:
    """Rebuild the live MockDraft for a saved draft."""
    inputs = draft.inputs
    md = MockDraft(
        pd.DataFrame(inputs["board"]), pd.DataFrame(inputs["order"]), inputs["needs"],
        rounds=draft.rounds, user_teams=draft.user_teams, chaos=draft.chaos, seed=draft.seed,
    )
    md.apply_events(draft.events)
    return md


def _save(draft: MockDraftSession, md: MockDraft) -> None:
    draft.events = md.events
    draft.status = MockDraftSession.COMPLETE if md.is_complete else MockDraftSession.IN_PROGRESS
    draft.save(update_fields=["events", "status", "updated_at"])


def create_draft(request, year: int, teams: list[str], rounds: int = 1,
                 chaos: float = DEFAULT_CHAOS, seed: int | None = None) -> tuple[MockDraftSession, MockDraft]:
    require_year_access(request.user, year)

    available_rounds = max_rounds(year)
    if available_rounds < 1:
        raise MockDraftError(f"The {year} board isn't big enough for a full round yet.")
    if not 1 <= rounds <= available_rounds:
        raise MockDraftError(f"Pick 1 to {available_rounds} rounds for {year}.")
    if not 0.0 <= chaos <= 1.0:
        raise MockDraftError("Chaos must be between 0 and 1.")
    teams = sorted({str(t).upper() for t in teams})
    picking = set(DraftOrderSlot.objects.filter(year=year, round__lte=rounds).values_list("current_team", flat=True))
    if not teams:
        raise MockDraftError("Choose at least one team to draft for.")
    unknown = [t for t in teams if t not in picking]
    if unknown:
        raise MockDraftError(f"No {year} picks in rounds 1-{rounds} for: {', '.join(unknown)}.")
    if owned_drafts(request).filter(status=MockDraftSession.IN_PROGRESS).count() >= MAX_ACTIVE_DRAFTS:
        raise MockDraftError(f"You have {MAX_ACTIVE_DRAFTS} unfinished drafts. Finish or delete one first.")

    draft = MockDraftSession.objects.create(
        year=year, owner=request.user if request.user.is_authenticated else None,
        user_teams=teams, rounds=rounds, chaos=chaos,
        seed=seed if seed is not None else secrets.randbelow(10**9),
        inputs=snapshot_inputs(year),
    )
    if not request.user.is_authenticated:
        _remember_for_guest(request, draft.id)
    md = engine(draft)
    md.advance()                 # AI picks up to the first user pick
    _save(draft, md)
    return draft, md


def _mutate(request, draft_id, action):
    with transaction.atomic():
        draft = owned_drafts(request).select_for_update().get(id=draft_id)
        require_year_access(request.user, draft.year)
        md = engine(draft)
        result = action(md)
        _save(draft, md)
    return draft, md, result


def user_pick(request, draft_id, espn_id: str):
    def action(md):
        if md.is_complete:
            raise MockDraftError("This draft is already complete.")
        if not md.is_user_turn:
            raise MockDraftError("It isn't your pick.")
        try:
            pick = md.make_pick(str(espn_id))
        except ValueError as e:
            raise MockDraftError(str(e))
        md.advance()
        return pick
    return _mutate(request, draft_id, action)


def advance(request, draft_id, auto_pick: bool = False, to_end: bool = False):
    """auto_pick: let the AI make the user's current pick. to_end: the AI makes every remaining pick."""
    def action(md):
        if to_end:
            return md.sim_to_end()
        made = []
        if auto_pick and md.is_user_turn:
            made.append(md.make_pick())
        return made + md.advance()
    return _mutate(request, draft_id, action)


def propose_trade(request, draft_id, user_team, partner, give=(), receive=(), give_future=(), receive_future=()):
    def action(md):
        if md.is_complete:
            raise MockDraftError("This draft is already complete.")
        trade = md.propose_trade(str(user_team).upper(), str(partner).upper(),
                                 [int(x) for x in give], [int(x) for x in receive],
                                 [int(x) for x in give_future], [int(x) for x in receive_future])
        if trade.accepted:
            md.advance()         # if the user traded away the current pick, the AI picks on
        return trade
    return _mutate(request, draft_id, action)


# ---------------------------------------------------------------------------
# JSON
# ---------------------------------------------------------------------------

def state(draft: MockDraftSession, md: MockDraft) -> dict:
    current = md.current
    made = {p.overall for p in md.picks}
    return {
        "id": str(draft.id),
        "year": draft.year,
        "user_teams": draft.user_teams,
        "rounds": draft.rounds,
        "chaos": draft.chaos,
        "seed": draft.seed,
        "status": draft.status,
        "order_source": draft.inputs.get("order_source"),
        "created_at": draft.created_at.isoformat(),
        "updated_at": draft.updated_at.isoformat(),
        "current": None if current is None else {**current, "is_user_turn": md.is_user_turn},
        "picks": [asdict(p) for p in md.picks],
        "slots": [{**s, "made": s["overall"] in made, "value": get_pick_value(s["overall"])} for s in md.slots],
        "trades": [asdict(t) for t in md.trades if t.accepted],
        # Every team's, so the trade screen only offers picks a partner still owns.
        # A list of rounds: [1, 1, 2, ...] means two 1sts.
        "future_picks": {t: sorted(c.elements()) for t, c in md.future_picks.items()},
        # Lets the trade screen show both sides' JJ values live, before proposing.
        "future_pick_values": {r: future_pick_value(r) for r in range(1, 8)},
        "trade_premium": TRADE_PREMIUM,
        "needs": {t: md.initial_needs.get(t, {}) for t in draft.user_teams},
    }


def grades(draft: MockDraftSession, md: MockDraft, teams: list[str] | None = None) -> dict:
    teams = teams or draft.user_teams
    return {t: md.grade(t) for t in teams}
