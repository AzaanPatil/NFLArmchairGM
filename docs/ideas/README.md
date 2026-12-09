# Feature Ideas Backlog

Ideas for making NFLArmchairGM fun for fans, not only useful as a reference
tool. The guiding idea is that a fan makes a call, the site reacts, the fan
gets a grade, and the fan can share the result.

Status key: 💡 idea · 📐 planning · 🚧 in progress · ✅ shipped

| # | Idea | Status | Notes |
|---|------|--------|-------|
| 1 | [Mock Draft Simulator](mock-draft-simulator.md) | 🚧 built (Phase 12), 2027 in beta | Chosen first because draft season (Jan–Apr) is the biggest traffic window. Flip 2027 public from the setup screen when ready. |
| 2 | [Reactive Armchair GM](reactive-armchair-gm.md) | 💡 | AI teams push back on trades and FA offers; ends with a projected win total |
| 3 | [Daily Guessing Game](daily-guessing-game.md) | 💡 | Wordle-style daily puzzle with streaks |
| 4 | [Hindsight Redraft](hindsight-redraft.md) | 💡 | Re-run any past draft with hindsight |
| 5 | [Who Won the Trade?](who-won-the-trade.md) | 🚧 building (Phase 15: 15.1–15.3b done, private beta) | Grade any real or hypothetical trade, with a shareable card, media grades and a "did they get their guy?" outcome |
| 6 | [Overpaid / Underpaid Meter](overpaid-underpaid-meter.md) | 💡 | Player value model applied to every contract |
| 7 | [Weekly Forum Challenges](weekly-forum-challenges.md) | 💡 | Themed roster challenges with a voted leaderboard |
| 8 | [Themes (Light / Dark / Team)](themes.md) | 💡 | Team theme for signed-in users who pick a favorite team |
| 9 | [Weekly Pick'em](pick-em.md) | 🚧 building (Phase 13) | Site-wide leaderboard, leagues, 1.5× playoff points, a Lombardi badge for last season's champion; just for fun |
| 10 | [Going live: hosting](hosting.md) | 🚧 14.1 built (Phase 14) | A real address for fans: one domain, Google sign-in, managed Postgres, scheduled Pick'em scores; heavy scrapes stay on the PC |
| 11 | [Free Agency Live](free-agency-live.md) | 💡 (proposed Phase 17) | Major signings and trades posted as they happen, with our verdict and fan polls |

## Build order (proposed 2026-12-08)
The user asked to build the remaining ideas. The order below is timed
around the NFL calendar: the playoffs in January, free agency in March
and the draft in April. Hosting (Phase 14) carries on alongside.

| Phase | Idea | Why this spot |
|---|---|---|
| 15 | Who Won the Trade? | The valuing already exists. Shareable grades bring visitors at launch. It fixes the missing player ages (see its plan). |
| 16 | Overpaid / Underpaid Meter + player pages | Ready before free agency in March. Contracts already carry ages. |
| 17 | Free Agency Live (added 2026-12-08) | Must be ready when free agency opens in March. Uses Phase 15's grades and Phase 16's value engine, and adds fan polls. |
| 18 | Daily Guessing Game | A daily reason to come back. Cheap, since all the data exists. |
| 19 | Hindsight Redraft | Ready before the April draft. Reuses `redraft_ranks()` from 15.2. |
| 20 | Themes | Touches every page, so it goes after the new tabs settle. Desktop must stay the same in the default theme. |
| 21 | Reactive Armchair GM | The biggest: finish the tab's sign, restructure and trade screens, then teams that push back and a win projection. Needs a new model. |
| 22 | Weekly Forum Challenges | Needs Phase 21's complete Armchair GM. |

## Standing rules for every idea

- **Credit data sources.** Show OTC (contracts) and nflverse/Lee Sharpe
  (games, drafts, trades) in the credits.
- **Start new experimental features as admin-only betas**, with attribution
  for any hand-curated facts, until they are ready for the public.
- **Reuse existing modules** (Draft_IQ, Market_IQ, Player_IQ, GM_IQ,
  Coach_IQ, Fantasy_IQ, Core/cap_engine) rather than writing new math.
