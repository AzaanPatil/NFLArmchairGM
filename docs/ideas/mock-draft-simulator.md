# Mock Draft Simulator (Phase 12)

**Status:** 🚧 built, 2027 in beta (plan written 2026-12-06; 12.1–12.6 done the same day)

## The idea
The user drafts for one team, or for several teams. AI teams make their
own picks based on their real roster needs. The user can trade picks
during the draft and gets a draft grade at the end, which they can share
or publish to the forum. Draft season (Jan–Apr) is the target launch
window.

## Decisions made
- **Prospect rankings come from ESPN's draft board**, credited visibly on
  the page ("Prospect rankings: ESPN") with a link back to each player's
  ESPN card. (Decided 2026-12-06.)
- **Plan lives in this file** (in the repo) rather than only in a chat
  session, so it can't be lost the way the Phase 11 plan was.
- **Anyone can play, Guests included** (no login needed to draft). The
  **2027 draft stays in beta until the playoffs/offseason**, when more
  draft information comes in. Implemented as an admin-controlled
  public/beta switch (12.5), so launching takes no code change.
  (Decided 2026-12-06.)

## Progress
- ✅ **12.1 done (2026-12-06).** Live imports: the 2027 board has 50
  prospects (all ranked) and took 5s; the 2026 board has 689 prospects
  (400 ranked, enough for all 257 picks of a backtest) and took 9s. Every
  ESPN position code maps to a real position group.
- ✅ **12.2 done (2026-12-06).** `Draft_IQ/systems/draft_order.py` +
  `DraftOrderSlot` + `manage.py compute_draft_order`, plus a new helper in
  `Core.franchise.current_team_code()` that converts every team-code
  style (nflverse, ESPN, PFR, OTC nicknames) to one.
  - **Backtest on the 2026 draft:** the projected round 1 order was
    **32/32 exact**. Traded-pick tracking is reliable in rounds 1–2:
    every pick it marked as traded really was. Rounds 3–7 are rough
    because compensatory picks get traded too, and nflverse doesn't say
    whose pick moved. Also, nflverse's trades data has no draft-day
    trades.
  - **The "which pick did they trade?" guess:** of the three rules
    tested (own pick first, most recently acquired, earliest acquired),
    own pick first was best.
  - **First live run (2027, through week 13):** projected order with 33
    traded picks, including all three real 2027 first-rounders already
    traded (IND→NYJ, DAL→NYJ, GB→DAL).
  - **Still to do:** scheduled weekly refreshes of the board and order.
    The Celery Beat schedule exists, so add both tasks in 12.5.
- ✅ **12.3 done (2026-12-06).**
  - **Refactor:** `rosters/depth_chart.py` now has `grade_roster(players)`
    plus `real_team_depth_chart(team)`, with a shared `ValueContext` so the
    value model loads once for all 32 teams. Armchair GM behavior is
    unchanged; all 17 roster tests pass.
  - **Why the old score couldn't be reused:** measured on real ~90-man
    rosters, it only ever produced the values 0/12/15/30. Depth never
    triggered, and in practice only the aging flag moved it.
  - **New draft-needs score:** `Draft_IQ/systems/team_needs.py` scores
    70% starter quality ranked against the league, 15% aging starters,
    and 15% expiring starter contracts. Positional importance is left to
    the AI (12.4).
  - **Live run:** 21s, scores spread 0–98 with 162 distinct values.
    Sanity checks: the weakest QB situations are CLE, ATL and MIN; the
    best are KC, DAL and LA; the Jets' #1 need is QB.
  - **Storage:** results go in `TeamNeed` via `manage.py
    compute_team_needs`. Needs are only as current as the last
    `import_contracts`.
- ✅ **12.4 done (2026-12-06).** `Draft_IQ/systems/mock_draft.py`
  (`MockDraft`).
  - **AI pick score** (log-rank space):
    `-ln(rank × position_factor) + 0.35 × (need − 50)/50 + noise(chaos)`,
    with a reach limit (rank ≤ 1.5×pick + 10) and need decay after
    drafting a position.
  - **Reproducible:** each AI pick has its own seed, so a saved draft =
    seed + `events` list, rebuilt with `apply_events`.
  - **Trades:** JJ chart; a future pick counts as the middle of the next
    round; the AI wants a 5% premium.
  - **Grades:** JJ-weighted per-pick value vs. slot, plus need, plus a
    trade bonus. Letters calibrated on 320 AI team drafts: the AI median
    is B-, a best-player-available user gets B+, constant reaching gets F.
  - **Position factors are measured, not guessed**, from ESPN's
    2021–2025 boards against the actual picks:

    | Position | Factor | Meaning |
    |---|---|---|
    | OL, QB | ≈1.0 | Drafted at their board rank |
    | RB, CB, S | 1.14–1.16 | Drafted ~15% later than rank |
    | LB, TE | 1.25–1.28 | Drafted ~25% later than rank |

    New ESPN data: boards 2021–2025 (the 2023 board needed paging, at
    1,230 prospects) and the actual picks for 2021–2026.
  - **Honest backtest on the 2026 holdout** (`manage.py
    backtest_mock_draft`): accuracy is about the same as ESPN's board
    order. Round-1 exact picks went from 2 to 4, and mean error went from
    37.5 to 36.8. "Same position as the real team" sits at 9–20% for
    every version: 32 picks in one draft is too few to tell them apart,
    and needs use today's rosters minus that draft's rookies. So the need
    weight was **not** tuned on 2026. Needs mainly add team believability.
  - **Spot check of a 2027 run:** NYJ take a QB at 4 (their #1 need),
    CLE and MIN take QBs, DEN and CIN take TEs.
  - **Small refactor:** `time_capsule.accuracy_stats()` split out so the
    simulator scores itself the same way the Time Capsule scores expert
    mocks.
- ✅ **12.5 done (2026-12-06).** `mockdraft` API under `/api/mockdraft/`
  (all rules live in `mockdraft/services.py`):
  - **Beta switch:** `MockDraftYear`, set with `PATCH years/<year>/` or
    Django admin. Admin-only, and every flip is written to
    `AdminActionLog`. 2027 is beta, so Guests get a 403 everywhere,
    share links included.
  - **Ownership:** Guests own drafts through their browser session (the
    draft ids are stored in session data). Django keeps that data on
    login, so a Guest's drafts move to their account when they sign in.
    Someone else's draft returns a 404. There's a cap of 25 unfinished
    drafts per owner, and Guest drafts untouched for 14 days are deleted
    (`cleanup_mock_drafts`).
  - **Reproducibility:** each draft freezes its board, order and needs at
    creation, so weekly refreshes can't break a draft in progress. State
    is seed + events, replayed per request: about 30ms on real 2027 data.
  - **Endpoints:**

    | Endpoint | What it does |
    |---|---|
    | `years/` | playable years (both a board and an order) |
    | `board/` | the prospect board |
    | `order/` | the draft order |
    | `needs/` | team needs |
    | `drafts/` | list your drafts, or start one |
    | `drafts/<id>/` | current state, or delete |
    | `drafts/<id>/board/` | the board frozen into this draft |
    | `drafts/<id>/pick/` | make your pick |
    | `drafts/<id>/advance/` | let the AI pick (`auto_pick`, `to_end`) |
    | `drafts/<id>/trade/` | propose a trade |
    | `drafts/<id>/grade/` | grades |
    | `shared/<id>/` | read-only share link for finished drafts |

    Board responses carry ESPN credit.
  - **Scheduled jobs:** Celery Beat runs `mockdraft.refresh_draft_data`
    weekly (board + order + needs) and `cleanup_guest_drafts` daily.
    Both task bodies were verified by calling them directly (the full
    refresh took 21s); Beat dispatch itself is still unverified (no
    broker).
  - **Live check** on real 2027 data, inside a rolled-back transaction:
    the Guest is blocked; the admin drafts as CAR at #19 (top need TE),
    takes Jamari Johnson, and gets "Fair, fills a top need", a B overall.
  - **Decision: forum publishing is deferred.** `forum.BuildPost`
    requires a roster build and one team, so mock drafts need a forum
    schema change. The share link covers sharing for now. Follow-up:
    generalize BuildPost with a post kind.
  - **Idea:** "Redo the 2026 draft" works as soon as someone runs
    `compute_draft_order --year 2026` (ESPN's real order). Admin-only
    until the year is made public.
- ✅ **12.6 done (2026-12-06).** `frontend/src/pages/MockDraft.jsx`, a
  "Mock Draft" tab that everyone can see:
  - **Setup:** pick a year, then one or more teams from a 32-team grid.
    Choose rounds (capped by the size of the board) and a Chalk ↔ Wild
    chaos slider. Below that is a "Your drafts" list (resume/view,
    delete). Admins get the beta/public toggle on each year card. With no
    public year, Guests see "opens closer to the draft".
  - **Draft room:**
    - On-the-clock banner with Trade picks, Auto-pick and Sim to end.
    - Searchable board with position filters, NEED badges and ESPN links.
    - Needs panel with bars and notes (contracts ending, past-peak starters).
    - Upcoming picks and a pick ticker.
  - **Trades:** both sides' current picks and next year's picks, with
    live Jimmy Johnson totals and an "about N more pts" hint against the
    5% premium. The server's reason appears after each proposal.
  - **Results:** a letter grade per team, with Steal/Reach labels and a
    reason for each pick. There's a full-draft list and a "Copy share
    link" button (`/?tab=mockdraft&shared=<id>`, a read-only view with a
    "Run your own" button).
  - **Site-wide credits footer:** OverTheCap, nflverse/Lee Sharpe and
    ESPN, plus a "not affiliated with the NFL" note. A `?tab=` URL picks
    the starting tab.
  - **Bug found and fixed in the engine:** next year's picks were stored
    as a *set* of rounds, so trading for a round you already owned lost
    a pick. They're now counted per round (`Counter`), and the API sends
    every team's future picks, so the trade screen only offers picks a
    partner really owns. A new test covers holding and trading two 1sts.
  - **Verified** on a *copy* of the dev DB with 2027 made public in the
    copy only, using headless Chromium screenshots of setup, room, trade,
    results and share link. The run made two accepted trades, ending with
    CAR holding two future 2nds, with no console errors. Tests: 192
    pytest and 26 Django tests pass.
  - **Contracts refreshed (2026-12-06):** OTC was re-scraped and
    `import_contracts` + `compute_team_needs` were run. The count is now
    2,452 contracts, down from 2,827 in July. That's expected in season:
    81% of the dropped deals were near-minimum (mostly cut undrafted
    rookies), and the added deals are practice-squad contracts. Teams now
    carry 71–84 contracts each. Extensions and late rookie signings
    since July are now in. Mock drafts already in progress keep the needs
    frozen into them at creation.
  - **To launch:** flip 2027 public from the setup screen.

## Research findings (2026-12-06)

### ESPN has a structured JSON draft API (no HTML scraping, no Playwright)
- `sports.core.api.espn.com/v2/sports/football/leagues/nfl/seasons/{year}/draft`
  — draft metadata, 7 rounds, ESPN's position list.
- `.../draft/athletes?limit=N` — the prospect board. Each athlete record has:
  name, height, weight, college (a link to another record), position,
  `attributes` → `overall` (overall rank), `rank` (position rank), and
  sometimes `grade`. There is also `analysis`: scouting text written by
  ESPN analysts.
- `.../draft/rounds` — the real draft order with `traded` flags. It's
  **empty for 2027 until ESPN publishes the order**; for past drafts it
  holds every actual pick.
- **Board size:** the 2027 board has only **50 prospects right now**
  (December). The 2026 board finished with **689**, so it fills in as the
  draft approaches.
- **Past boards keep their pre-draft rankings** alongside the actual
  picks. Checked on 2026: Arvell Reese, overall rank 1, grade 92, with his
  actual pick attached. This makes a real backtest possible (see 12.4).

### Existing code to reuse
| Need | Existing code |
|---|---|
| Trade values | `Draft_IQ.systems.draft_value` — JJ chart, `get_pick_value()`, `trade_summary()` |
| Where positions usually go | `Draft_IQ.systems.positional_value.positional_avg_pick()` (2010–2024 history) |
| Position groups | `class_quality.canonical_position_group()` / depth_chart's 11 groups |
| Team needs | `rosters/depth_chart.py` — but **it only works on a user's build**, so it needs refactoring (12.3) |
| Draft order inputs | `Coach_IQ...load_games()` (nflverse games, refreshes every 7 days) for standings |
| Traded future picks | `Market_IQ` trades.csv: `pick_season`/`pick_round`/`gave`/`received` (46 rows for 2027+ as of July) |
| Scoring the AI against reality | `Draft_IQ.systems.time_capsule` — `compare_mock_to_actual()`, `mock_accuracy_summary()` |
| Sharing | Forum snapshot-at-publish (`forum.services.publish_build` pattern) |

## Build plan — six sub-phases, each committed separately

### 12.1 — ESPN prospect board
- **Scraper:** `Draft_IQ/data_scraping/scrape_espn_board.py` uses the
  JSON API with plain `requests`, caches to
  `Draft_IQ/data/raw/prospects/{year}.csv`, and refreshes weekly, since
  the board grows over time.
- **Data kept:** factual fields only: name, position, college, height,
  weight, overall rank, position rank, grade, and the ESPN player-card URL.
  **ESPN's written scouting analysis is not copied**, because it's ESPN's
  copyrighted writing; link to ESPN instead.
- **Position mapping:** map ESPN position codes to our 11 groups (e.g.
  OT/G/C→OL, DE/OLB-rusher→EDGE).
- **Database:** `mockdraft.Prospect` model plus `manage.py
  import_prospects --year 2027`.
- **Tests:** run against a saved JSON fixture, not live ESPN.

### 12.2 — Draft order
- **Source:** when ESPN's `rounds` endpoint is populated, use it, since it
  already reflects traded picks.
- **Until then, compute a projected order** from nflverse standings:
  - Non-playoff teams by win% ascending, with strength of schedule as
    the tiebreaker.
  - Playoff teams by the round they were eliminated in.
  - Mid-season, use "if the season ended today", labeled **projected**.
    The first version uses record + SOS only; it doesn't compute playoff
    seeding.
- **Pick ownership:** apply traded future picks from trades.csv,
  following each pick's chain of trades in date order. Conditional picks
  are marked as conditional.
- **No compensatory picks** in the first version; they aren't announced
  until March.
- **Database:** `mockdraft.DraftOrderSlot` (year, overall, round,
  original_team, current_team, source = espn|projected) plus a management
  command.

### 12.3 — Team needs for all 32 real teams
- **Refactor:** split `build_depth_chart(build)` so the grading logic
  runs on a plain player list. The existing build version wraps it, with
  no change in behavior; `rosters` tests must still pass unchanged.
- **New function:** `real_team_needs(team)` takes the player list from
  `content.Contract` rows.
- **Cache:** results go in a `mockdraft.TeamNeed` table, filled by
  `manage.py compute_team_needs`. This is the same approach as the GM
  indices, and it takes about 2s per team, about a minute for the league.

### 12.4 — Simulation engine (pure Python, no Django)
`Draft_IQ/systems/mock_draft.py`:
- **AI pick score** for each available prospect:
  `board_value(rank) × need_boost(team weakness at that position) ×
  positional_adjust(historical avg pick for the position) × random noise`
  - Board value uses the JJ chart, treating rank N like pick N.
  - Need boost ranges from 1.0 to about 1.35, scaled by weakness_score.
- **Guard against unrealistic picks:** don't take a prospect ranked far
  below the current pick (e.g. rank > 1.5×pick + 10) unless the board is
  thin.
- **"Chaos" setting:** 0 = chalk (AI follows the board closely),
  1 = wild. It controls how much randomness the AI applies. A seed makes
  every run reproducible for tests.
- **Trade acceptance:** an AI team accepts if the JJ value it receives is
  at least what it gives × 1.05. Future picks are valued the standard way,
  as the middle of the next round down.
- **Grading:** each user pick is graded on value vs. slot (steal or
  reach), plus how well it fills the team's top needs, plus the JJ net of
  any trades. The total becomes a letter grade (A+…F) with a one-line
  reason per pick.
- **Backtest against real history:** run the engine on the **2026**
  ESPN pre-draft board with the real 2026 order, then score it against the
  actual 2026 draft using the Time Capsule accuracy metrics. Compare
  against plain board order (no AI) to show the need and position
  adjustments actually help. A gotcha to note: team needs come from
  current rosters, not pre-draft 2026 rosters, a small leak to document.

### 12.5 — `mockdraft` Django app + API
- **Saving a draft:** `MockDraftSession` (owner, year, user-controlled
  teams, number of rounds, chaos, seed, status) and `MockPick` (session,
  overall, team, prospect, by_user, via_trade).
- **Endpoints** under `/api/mockdraft/`:

  | Endpoint | What it does |
  |---|---|
  | `board/` | the prospect board |
  | `order/` | the draft order |
  | `sessions/` | create a mock draft |
  | `sessions/<id>/` | current state |
  | `.../advance/` | AI picks until it's the user's turn |
  | `.../pick/` | the user makes a pick |
  | `.../trade/` | the user proposes a trade |
  | `.../grade/` | the final grade |
  | `.../publish/` | post the result to the forum |

- **Rounds:** the number of rounds offered is capped by board size
  (`len(board) // 32`). That's 1 round today; more become available as
  ESPN's board grows.
- **Access:** built for **Guests**: anonymous drafts are owned through
  the browser session; signing in is needed only to save or publish. A
  per-draft-year **beta switch** (admin-controlled, e.g. in
  `sitecontrol`) limits a year to admins until the user flips it public.
  2027 stays in beta until the playoffs/offseason.

### 12.6 — Frontend `MockDraft.jsx`
- **Setup:** pick team(s), rounds and chaos level.
- **Draft room:** an "on the clock" banner, a searchable/filterable board
  (by position), the team's needs panel, a live pick ticker, a trade
  modal showing JJ values for both sides, and a final grade card with a
  Publish to Forum button.
- **Credits:** "Prospect rankings: ESPN" and "Draft order data: nflverse".

## Open questions (later, not blocking)
- AI teams proposing trades to the user ("Team X wants to trade up").
  Fun, but planned for v2.
- Full playoff-seeding logic for mid-season projected order (v2).
- Compensatory picks once they're announced in March.
