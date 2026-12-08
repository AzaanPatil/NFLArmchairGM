# Who Won the Trade?

**Status:** 🚧 building (Phase 15). Approved 2026-12-08 (order, both views,
famous trades list, admin-only beta first). 15.1 and 15.2 done.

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

## Decisions (✅ all approved by the user, 2026-12-08)
1. ✅ Show both views, "At the time" and "With hindsight".
2. ✅ A hand-picked famous trades list, about 20 trades, each with a
   source link.
3. ✅ Admin-only beta first, until the user has looked over the grades.

## How a trade is graded (15.2)
Code: `Market_IQ/systems/trade_grades.py`; its docstring has the full
rules. Everything is in Jimmy Johnson chart points, the currency teams
trade picks in.

**At the time** (what each side was worth on the trade date):
- **Picks:** the real slot if that draft's order was set by the trade
  date. Otherwise the middle of the round, since nobody knew the slot yet.
- **Players:** the price teams actually pay in picks for a player of his
  worth (value model) and age. The price curve was fitted on 352 real
  trades of one player for picks. It prices those trades to a median of
  18 points. What the data showed:
  - Teams pay for talent. Salary didn't explain prices: neither worth
    minus contract nor a penalty for overpay fit.
  - The price is steep, like the pick chart. A star costs far more than
    two good starters.
  - Each year past 27 cuts the price by about a third, because a trade
    buys the years a player has left. That's why 33-year-old QBs go for
    3rd-round picks.

**With hindsight** (what each side turned out to be):
- **Picks:** where the player taken with the pick would go in a redraft
  of his class (`redraft_ranks()` in Draft_IQ, which Phase 18 will reuse).
  A pick the team traded away again counts at its chart value that day.
  (Example: San Francisco's 2020 #13, which became Tristan Wirfs for
  Tampa Bay.)
- **Players:** the same price for what he showed while playing for the
  team that got him. It's scaled by his share of two full seasons of
  games for them.

**Grade:** each team's net gain. Near zero is a B for both teams; then
B+/B- from 150 points, A-/C from 350, A/D from 700, and A+/F from
1,200. Trades moving under 100 points are "too small to grade".

**Not graded:** a trade that includes a player the model can't value.
That means no stats: offensive linemen, kickers, and anyone traded
before 2015. Depth players count as 0 instead of blocking the grade:
veterans paid under 1.5% of the cap, and rookies drafted after round 3.
Contract and draft-slot estimates were tried and rejected: Favre and
Carson Palmer came out worth about 4,700 points, and Greg Robinson was
priced as a #2 pick.

**Known limits:**
- The value model underrates stars, running backs and defensive
  tackles. Sharpening it is on the roadmap.
- A big contract dumped on another team counts in full, since salary
  doesn't enter the price. Example: Goff in the Stafford trade.
- A "both teams won" trade still gets one winner, because championships
  aren't counted.

## Existing code it reuses
- **Historical trades:** `content.Trade` (nflverse, 2002–present)
- **Grading:** the GM_IQ trades leg (Phase 9.4), which values picks with
  the JJ chart and players with the value model
- **Hindsight for picks:** the class-quality player scores in Draft_IQ
  (`redraft_ranks()`, new in 15.2)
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
- ✅ **15.2 done (2026-12-08): the grader.**
  - **Code:** `Market_IQ/systems/trade_grades.py` (pure Python), plus
    `redraft_ranks()` in `Draft_IQ/systems/class_quality.py`.
    `price_trade_assets()` now also returns each player's stats name and
    birth date.
  - **Coverage (all 1,675 real trades):**
    - Every pick-only trade since 2002 can be graded.
    - Since 2015, 80% of all trades can be graded.
    - The rest say "Not graded yet" and name the player we can't value.
  - **Grade spread:** at the time, 74% of graded sides are a B, because
    most trades are pick swaps priced by the chart. With hindsight, 35%
    are. A+ or F: 2% at the time, 5% with hindsight.
  - **How it was calibrated (in order):**
    1. Pricing players at the value model's points gave about 22% A+
       and 22% F.
    2. Surplus value (worth minus contract) made every star trade a loss.
    3. The real price data showed what matters: talent, a steep curve
       and age, but not salary.
  - **Checked against 18 trades with a public verdict.** Of the 14 with
    a clear winner, 12 agree on the hindsight winner: RG3, Minkah
    Fitzpatrick, Jamal Adams, Russell Wilson, Deshaun Watson, Brock
    Osweiler, Christian McCaffrey, Amari Cooper, A.J. Brown, Frank
    Clark, Aaron Rodgers and Sam Bradford.
    - **Misses:** DeForest Buckner (the model underrates DTs) and Carson
      Wentz.
    - **The 4 "both teams won" trades:** Diggs and Ramsey come out
      nearly even. Stafford (the Goff contract) and Tyreek Hill each get
      one winner.
  - **Disagreements between the views, the fun part:**
    - Denver and Cleveland look fine on the day of the Wilson and
      Watson trades, and lose badly with hindsight.
    - Fitzpatrick: a Miami win at the time, a Pittsburgh win with
      hindsight.
  - **Tests:** 14 new in `tests/test_trade_grades.py`. Four of them
    check real trades against their verdicts. pytest: 243 pass.
  - **Follow-up for the GM Tracker (admin beta, not changed yet):** its
    trade score still prices players at the value model's raw points
    and future picks at their final slot. 15.2 showed raw points run
    several times what teams pay in picks, which favors GMs who trade
    for players. Switching it to the grader's "at the time" values is a
    small change plus a recompute.
  - **Speed:** grading all trades takes about a minute, so 15.3 stores
    the results in the database with a compute command, as the GM
    indices do.
