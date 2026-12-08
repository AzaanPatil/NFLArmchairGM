# Who Won the Trade?

**Status:** 🚧 building (Phase 15). Approved 2026-12-08 (order, both views,
famous trades list, admin-only beta first). 15.1 done.

## The idea
Grade any real trade (from history) or hypothetical trade with a letter
grade per side and a short explanation, and produce a shareable result
card. Also add a browsable history of famous trades, such as the RG3 trade,
where the Rams come out +2890 JJ points.

## Why it's first
- The hardest part, putting a value on every pick and player, already
  exists in GM_IQ (Phase 9.4).
- A shareable grade gives people a reason to send the site to their
  friends, which matters most right after launch.
- Trade season is coming: the offseason (March) and draft-day pick
  trades (April).
- Building it fixes a real data gap that also makes the GM Tracker more
  accurate (next section).

## Found while planning (2026-12-08)
**No player in a real trade has ever been priced.** The trade valuer
(`GM_IQ/systems/trades.py`) needs each player's age, and it looks that
up in the ESPN stats file. But the `age` column there is empty in all
9,939 rows, a known scraper gap found in Phase 11. So every one of the
1,377 player assets in the trade data is skipped, and only draft picks
count. This means the GM Tracker's trade score is really a "picks
traded" score today. It's admin-only, so no visitor has seen it.

**The fix:** nflverse publishes a players file (`players.csv`, about
26,500 players). It has birth dates for 25,065 of them, plus each
player's PFR, ESPN and OTC ids. The trade data already carries PFR ids
for 1,206 of the 1,377 player assets, so most players can be matched by
id instead of by name.

**A limit that stays:** the value model works from player stats, and
the stats file starts in 2015. Players traded before then may still not
be priceable. 15.1 measures how many trades this affects, and the site
will say when a grade is picks-only.

## Plan
| Step | What |
|---|---|
| 15.1 | **Player ages and ids.** Download and cache nflverse's players file (credited to nflverse). Add a small lookup in `Core/` that gives a birth date and position from a PFR, ESPN or OTC id. The trade valuer uses it, matching by PFR id first and by name as a fallback. Measure how many player assets get priced before and after. Re-run `compute_gm_indices` and report how the GM Tracker changes. The value model's training data is left alone. |
| 15.2 | **Grading.** A pure-Python grader (no Django) that gives each side of a trade a value, a letter grade and a one-line reason. It has two views: **At the time** (picks priced by the JJ chart, players by the value model as of the trade) and **With hindsight** (what each pick and player turned out to be). Grade cut-offs are set once from all real trades, then checked against trades with a clear public verdict (see the validation list below). |
| 15.3 | **API.** Browse real trades by team, season or player. Each trade has its own page with both grades. Grade a hypothetical trade (wraps the existing `/api/trade/evaluate/`). A short hand-picked "famous trades" list, each with a source link. |
| 15.4 | **Trades tab** (built for phones first). Search and browse real trades, view a trade's grade card, and build your own trade to grade. Each graded trade gets a share link, and the card is laid out to look good in a screenshot. A share image for link previews can come later. |
| 15.5 | **Beta switch.** A reusable on/off switch for whole features, so this tab and the later phases start admin-only and an admin can make them public from the dashboard. Changes are audit-logged, like the mock draft years. |

### Validation list for 15.2
Trades with a clear public verdict, which the grades should agree with:
- 2012 RG3 trade: Rams won.
- 2018 Khalil Mack to the Bears.
- 2019 Minkah Fitzpatrick to the Steelers: Steelers won.
- 2019 Laremy Tunsil to the Texans.
- 2020 Jamal Adams to Seattle: Jets won.
- 2021 Stafford–Goff swap: Rams won the Super Bowl that season.
- 2022 Russell Wilson to Denver: Seattle won.
- 2022 Tyreek Hill to Miami.
- 2022 Deshaun Watson to Cleveland: Houston won.

## Decisions (✅ all approved by the user, 2026-12-08)
1. ✅ Show both views, "At the time" and "With hindsight".
2. ✅ A hand-picked famous trades list, about 20 trades, each with a
   source link.
3. ✅ Admin-only beta first, until the user has looked over the grades.

## Design notes for 15.2 (found in 15.1)
- **Future picks "at the time":** nflverse fills in each pick's final
  slot, even for picks traded a year ahead. At the time of the trade
  nobody knew it. So "At the time" values a pick whose draft hadn't been
  set yet (pick year later than the trade date's year) at its round's
  midpoint. "With hindsight" uses the real slot. (The GM Tracker still
  uses the real slot; revisit when its grades are reviewed.)
- **Players the model can't value** (mostly offensive linemen, whom
  ESPN's stats don't cover, and kickers): fall back to what the market
  paid. Use the player's latest contract before the trade (OTC history),
  or his draft slot if he was still on his rookie deal. The card labels
  these values as estimates.
- **Picks with hindsight:** each pick row names the player drafted with
  it. Rank that player's career value within his draft class, and value
  the pick at the slot he'd go in a redraft (with the maturity
  adjustment for young classes). The same idea powers Hindsight Redraft
  (Phase 18).

## Existing code it reuses
- **Historical trades:** `content.Trade` (nflverse, 2002–present)
- **Grading:** the GM_IQ trades leg (Phase 9.4), which values picks with
  the JJ chart and players with the value model
- **Hindsight for picks:** `content.DraftPick` career values and
  `pick_value_vs_expectation()` (Draft_IQ)
- **Hypothetical trades:** `/api/trade/evaluate/`

## Progress
- 2026-12-08: planned. Found the missing player ages (above).
- ✅ **15.1 done (2026-12-08): players in real trades now get a value.**
  - **`Core/players.py`:** nflverse's players file, trimmed to the
    columns used (2.1 MB in `Core/data/players.csv`). It looks players
    up by PFR, ESPN, OTC or GSIS id and gives an age on any date.
    Refreshed after 30 days like the other nflverse files; if the
    download fails, the old copy is used.
  - **A second hidden bug** turned up once players reached the pricing
    line: the valuer read `current_jj` from the value report, but the
    key is `current_jj_value`. Fixed.
  - **`price_trade_assets()`** prices every asset once and says why a
    player couldn't be priced. The 15.2 grader reuses it. All 4,975
    assets take 7.6 s.
  - **Coverage:** 486 of 1,377 players are now priced, up from 0. That's
    467 of 647 (72%) since 2016. The rest:
    - 785 have no stats before the trade (the stats start in 2015, and
      ESPN doesn't cover linemen). Since 2016, about half of these are
      offensive linemen.
    - 106 have no name in nflverse's data, mostly 2002–2010.
  - **Spot checks** (at the time, JJ points; the right direction except
    where hindsight disagrees, which is 15.2's job):
    - Russell Wilson: Seattle got 5,264, Denver 2,850.
    - Jamal Adams: the Jets got 2,481, Seattle 692.
    - Stafford–Goff: Detroit got 4,243 for Stafford's 2,828.
    - Minkah Fitzpatrick: Miami got 909 for 416. That's the "at the time"
      view; with hindsight Pittsburgh won.
  - **GM Tracker change** (admin beta). Recomputed on copies of the
    database with the old and new code, so only this fix differs:
    - Free agency index before vs after: correlation 0.75. The median
      GM moved 5 percentile points.
    - FA specialists: Brad Holmes and Joe Hortiz drop out; John Lynch
      and Steve Keim come in. The other five stay: Belichick, DeCosta,
      Reese, Khan, McCloughan.
    - Biggest moves: Eliot Wolf 55→23, Dan Morgan 67→35, Steve Keim
      80→95, George Paton 23→48.
    - The dev database still has the old numbers until
      `compute_gm_indices` (or `load_site_data`) runs there.
  - **Tests:** 10 new in `tests/test_players.py`; the 15 existing trade
    and FA index tests still pass.
