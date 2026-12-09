# Who Won the Trade?

**Status:** 🚧 building (Phase 15). Approved 2026-12-08 (order, both views,
famous trades list, admin-only beta first). 15.1 to 15.3b done; 15.4
(the Trades tab) is next.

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
| 15.3 | **Stored grades and API.** A `compute_trade_grades` command saves every trade's grades to the database (part of `load_site_data`). It also adds the **"Did they get their guy?"** outcome for each team (see below). API: browse real trades by team, season or player; one page per trade; grade a hypothetical trade. |
| 15.3b | **Famous trades and media grades.** A hand-picked list of about 20 famous trades. For each, the grades ESPN, PFF, Fox Sports and other outlets gave at the time, if published: outlet, writer, date, the letter grade, and a link. Only the grade itself is copied, never article text, so the card can show "our grade vs the media" with credit. Kept in a reviewed file in the repo, like the GM tenures, with a `verified` flag; admins can add more in Django admin. Every grade is checked against its source; nothing is filled in from memory. |
| 15.4 | **Trades tab** (built for phones first). Search and browse real trades, view a trade's grade card, and build your own trade to grade. Each graded trade gets a share link, and the card is laid out to look good in a screenshot. A share image for link previews can come later. |
| 15.5 | **Beta switch.** (The reviewer-group part was built early, in the 15.3 follow-up.) A reusable on/off switch for whole features, so this tab and the later phases start admin-only and an admin can make them public from the dashboard. Changes are audit-logged, like the mock draft years. |

## Decisions (✅ all approved by the user, 2026-12-08)
1. ✅ Show both views, "At the time" and "With hindsight".
2. ✅ A hand-picked famous trades list, about 20 trades, each with a
   source link.
3. ✅ Admin-only beta first, until the user has looked over the grades.

## Added by the user (2026-12-08)
- **Salary dumps:** a bad contract has negative trade value (Brock
  Osweiler). Applied in 15.2 as the contract liability rule.
- **Compare with the media:** show grades from ESPN, PFF, Fox Sports and
  others next to ours (15.3b).
- **"Both teams won":** in the Bryce Young trade, Carolina got fleeced
  on value, but both teams got their franchise QB (Bryce Young, and
  Caleb Williams with the 2024 #1). A value grade alone can't say that,
  so each card adds an outcome lens:
  - **"Did they get their guy?"** For each team's centerpiece (the main
    player, or the player drafted with the main pick): did he become a
    multi-season starter for them? Measured from games started by team
    and season (stats cache, 2015 on, and the draft data). It's stated
    as a plain fact ("became their starting QB for 3 seasons"), not a
    judgment of how good he was.
  - The card then reads, for example: "Chicago won on value. Both
    teams got their starting QB."
- **"Got their guy" is a judgment, not a formula** (later the same
  day). Deshaun Watson is widely seen as one of the worst trades ever,
  but his starts and surface stats in Cleveland could make a
  starter-seasons rule say the Browns got their guy. So the algorithm
  only writes the facts and a suggestion; the verdict fans see is one a
  person reviewed (see the 15.3 follow-up in Progress).
- **Private until others have evaluated it:** the grades stay private,
  open to admins and a reviewer group, not the public.
- **Free agency with fan polls:** a new idea, planned separately in
  [free-agency-live.md](free-agency-live.md).

## How a trade is graded (15.2)
Code: `Market_IQ/systems/trade_grades.py`; its docstring has the full
rules. Everything is in Jimmy Johnson chart points, the currency teams
trade picks in.

**At the time** (what each side was worth on the trade date):
- **Picks:** the real slot if that draft's order was set by the trade
  date. Otherwise the middle of the round, since nobody knew the slot yet.
- **Players:** the price teams actually pay in picks for a player of his
  worth (value model), age and position. The price curve was fitted on
  352 real trades of one player for picks. It prices those trades to a
  median of 17 points. What the data showed:
  - Teams pay for talent. A fairly paid player's salary doesn't move the
    price.
  - The price is steep, like the pick chart. A star costs far more than
    two good starters.
  - Age matters as much as talent. Each year past his prime cuts the
    price by about 40%, because a trade buys the years he has left.
    Prime means his position's peak age + 1, from Player_IQ's age
    curves: QB 31, WR 27, RB 25. So a 33-year-old QB is still near his
    prime, and old veterans at other positions go for 3rd-round picks.
- **Bad contracts** (the user's rule, from Brock Osweiler): pay well
  above a player's worth is a liability, so his value can go negative.
  The liability is 0.14 × the yearly overpay × up to 2 years left.
  Houston paid a 2nd-round pick to move Osweiler. Only 3 dumps are in
  the data, too few to fit, so this rule is anchored on that trade.

**With hindsight** (what each side turned out to be):
- **Picks:** where the player taken with the pick would go in a redraft
  of his class (`redraft_ranks()` in Draft_IQ, which Phase 18 will reuse).
  A pick the team traded away again counts at its chart value that day.
  (Example: San Francisco's 2020 #13, which became Tristan Wirfs for
  Tampa Bay.)
- **Players:** the same price for what he showed while playing for the
  team that got him. It's scaled by his share of two full seasons of
  games for them, minus his contract's liability against what he
  actually gave them. Osweiler never played for Cleveland, so they ate
  all of his.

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
- ✅ **GM Tracker switched (2026-12-08, the user's OK).** Its trade score
  now uses the grader's "at the time" values: future picks at the round
  middle, players at their market price, bad contracts as liabilities.
  The dev database was recomputed.
- **Changes after the user's review (2026-12-08):**
  - **Bad-contract liability.** The data had missed salary dumps: the
    log-scale fit can only use trades where picks went to the team
    giving up the player, so the 3 dumps were left out. Osweiler now
    reads "about even" on the day (a 2nd-round pick to move a bad
    contract) and a Cleveland win with hindsight.
  - **Age measured from each position's prime** instead of 27 for
    everyone. Goff and Stafford now price about evenly at the time
    (4,509 and 4,740), as that swap was seen.
  - **Checked against the 18 verdict trades again:** 11 of 18, and 10 of
    the 14 with a clear winner (12 before these changes).
    - Fitzpatrick moved to "about even".
    - Wentz flips to Indianapolis with hindsight: prime-based pricing
      values his 2021 QB season highly. Also, a player his new team
      traded on again (Indianapolis sent Wentz to Washington for picks)
      isn't credited with that return, unlike a re-traded pick. Fixing
      this is a 15.3 follow-up.
    - The 4 "both teams won" trades are left for the outcome lens in
      15.3.
- **15.3 done (2026-12-08): stored grades, the outcome lens, and the API.**
  - **New `trades` app** with three tables: `GradedTrade` (verdicts for
    both views, the outcome line, the player names for search),
    `GradedTradeSide` (each team's values, grades and outcome) and
    `GradedTradeAsset` (every pick and player with how it was valued).
  - **`manage.py compute_trade_grades`** (`--since` for a quicker
    partial run) rebuilds the tables in one transaction. It takes
    about 30 seconds for all 1,675 trades and runs in `load_site_data`
    right after the GM indices.
  - **"Did they get their guy?"** (`team_outcomes` in
    `Market_IQ/systems/trade_grades.py`). For each team it checks every
    player it got, and the player drafted with every pick it got and
    used itself. A season counts if he started 9 or more games for that
    team. The window is 5 seasons from the trade (or the draft).
    - **Got their guy:** 3 starter seasons, or every season so far if
      fewer have been played. No verdict until 2 seasons have been
      played.
    - **The headline** is a QB if they got one; otherwise whoever
      started most. The line also adds "+N more starters".
    - **Picks before 2015** use the draft data's career starter seasons
      (the stats cache starts in 2015), and the text says "in his
      career".
    - **Trade summary line:** "Both teams got their starting QB", "Both
      teams got their guy" or "SEA got their guy".
    - **Checks:**
      - Bryce Young trade: "CHI won", and "Both teams got their starting
        QB".
      - Russell Wilson trade: Denver gets "Russell Wilson was their
        starting QB for 2 seasons, not a long-term answer". The summary
        is "SEA got their guy".
      - Stafford for Goff: "Both teams got their starting QB".
  - **API** (admin only while in beta), at `/api/trades/`:
    - `GET /api/trades/?team=&season=&player=&graded=true`: the team
      filter follows relocations (LAR finds LA and STL).
    - `GET /api/trades/<trade_id>/`: sides with the winner first, every
      asset, and source credits.
    - `POST /api/trades/grade/`: grades a trade that hasn't happened
      (at-the-time view only).
  - **On the dev DB:**
    - At the time: 193 trades have a winner and 460 are about even.
    - 531 are too small to grade and 491 aren't graded yet.
    - 120 read "Both teams got their guy".
  - **Tests:**
    - 3 new outcome tests in `tests/test_trade_grades.py`, on the Bryce
      Young trade, the Wilson trade and the wording.
    - 9 tests in `trades/tests.py`: the real compute run on 2023 on,
      admin-only access, filters, the detail page, the hypothetical
      grader and its input checks.
  - **Still open:** a player his new team traded on again (Wentz) isn't
    credited with that return yet.
- **15.3 follow-up (2026-12-08): the outcome is reviewed by a person,
  and the beta is private with reviewers.**
  - **Why:** the user pointed out that "did they get their guy?" is too
    nuanced for a formula. The Watson trade showed it on our own data:
    the algorithm said "HOU got their guy" because of Dameon Pierce (a
    4th-round pick). It skips picks a team traded on, so it misses Will
    Anderson, whom Houston moved up for with the Watson pick. The
    Rodgers trade credits the Jets' "guy" as Will McDonald.
  - **Now:**
    - The algorithm keeps the facts (`outcome`: who started, for how
      long) and only a suggestion (`suggested_got_their_guy`,
      `suggested_summary`).
    - What the API shows as `got_their_guy`, `review_note` and
      `outcome_summary` comes only from a verified `OutcomeReview`.
      Every team in the trade must be reviewed before the summary line
      appears.
  - **Reviews:**
    - They live in `Market_IQ/data/raw/trade_outcome_reviews.csv`
      (imported by `import_trade_outcome_reviews`, in load_site_data)
      and in Django admin.
    - They're kept in their own table, so regrading never erases them.
    - Seeded with the user's three calls: the Bryce Young trade (both
      teams yes, both QBs) and the Watson trade (Cleveland no).
      Houston's side of the Watson trade is still unreviewed.
  - **Review queue:** `needs_review` flags the 78 of 3,356 team sides
    where the suggestion and the hindsight grade disagree (for example
    "got their guy" but an F). There's a filter for it in admin.
  - **Private beta:**
    - `sitecontrol/permissions.py` adds `beta_access(feature)`, which
      lets in staff plus a "Reviewers: <feature>" group.
    - The trades API uses it with the "Reviewers: trade grades" group,
      created by migration.
    - Evaluators get access in Django admin (Users → the user → Groups)
      without being made admins. The public gets nothing.
  - **Tests:** 12 in `trades/tests.py`, adding reviewer access, verdicts
    shown only after review, the summary wording and the review import.
- **Houston's side of the Watson trade reviewed (2026-12-08).** The user
  grades it A+ (a "grand slam"): for what Houston drafted and traded for
  with the picks, and for moving on from a player with significant
  off-field problems. It's recorded as "got their guy" with that note.
  Our hindsight grade agrees: Houston A+, Cleveland F.
- **Fix: duplicated pick numbers in the nflverse trades file.**
  - **The problem:** 23 trades list two different picks under one pick
    number. For example, Philadelphia's #16 and #19 to New Orleans in
    2022 are both written as #19.
  - **The fix:** `fix_pick_numbers` takes the real slot from the draft
    data when the row names the player drafted. That fixes 17 of the 23;
    the 6 with no player named are left as they are.
  - Trades and GM indices re-run.
- **Reviewer spreadsheet: `manage.py export_trade_review`.**
  - **Output:** `exports/` (git-ignored); needs `openpyxl`, which is in
    the `dev` extras.
  - **Tabs:**
    - **Read me:** how grades work, what to fill in, an example row and
      sources.
    - **Trades to review:** one row per team in all 654 graded trades,
      with "check first" rows on top, then the biggest trades. Yellow
      columns for the reviewer: is the hindsight grade fair, their own
      grade, got their guy, notes.
    - **Summary:** formulas that count the answers.
    - **Media grades.**
    - **Not graded.**
  - LibreOffice can't recalculate on this Windows machine, so the file
    asks Excel to recalculate on open. The formulas were checked in code
    instead.
- **15.3b done (2026-12-08): famous trades and media grades.**
  - **Famous trades:** `FamousTrade` holds 21 trades (2004 Manning/Rivers
    to 2025 Parsons). Each has a link to a report of the trade, and
    every link was opened and checked.
    - Endpoint: `GET /api/trades/famous/`, in curated order.
    - Each trade's detail page also shows its title.
  - **Media grades:** `MediaGrade` holds 65 grades from SI, ESPN,
    NFL.com, theScore, Bleacher Report and CBS. Each row keeps only the
    outlet, writer, date, the letter grade (plus the grade as printed,
    like NFL.com's "A+++") and a link.
    - **40 are verified:** the grade line was read on the page itself.
    - **25 CBS grades are not verified:** CBS pages are too long for the
      page reader, so those grades came from a summary. They aren't
      shown until a person confirms them (the spreadsheet's Media grades
      tab, or Django admin).
    - **Fox Sports and PFF:** none of the pages checked had a letter
      grade. PFF uses its 0–100 player grades, and Fox's "draft grades"
      page is a syndicated piece with no grade in it. So neither appears
      yet.
  - **API:**
    - Each team side carries `media_grade`, the average of the verified
      grades, to compare with our `grade_then` (both are "at the time").
    - The trade detail lists every verified grade.
    - Unverified grades are never served.
  - **What the comparison shows:** the model is much harsher than the
    media on teams that traded for a star. Examples:
    - Rams for Stafford: us F, media B+.
    - 49ers for McCaffrey: us D, media A-.
    - Rams for Ramsey: us F, media C.
    - Beckham: we had the Giants winning on the day; the media gave
      Cleveland an A.

    This is the known "underrates stars" limit, now visible next to an
    outside check. Don't tune the model against these grades: they're
    what writers thought on the day, not the truth.
  - `import_trade_curation` runs in load_site_data after the outcome
    reviews.
  - **Tests:** 5 more in `trades/tests.py`: the import, every row
    matching a real trade and team, only verified grades served, the
    famous order and access, and the grade averaging.

