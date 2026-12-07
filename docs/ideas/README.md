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
| 5 | [Who Won the Trade?](who-won-the-trade.md) | 💡 | Grade any real or hypothetical trade, with a shareable card |
| 6 | [Overpaid / Underpaid Meter](overpaid-underpaid-meter.md) | 💡 | Player value model applied to every contract |
| 7 | [Weekly Forum Challenges](weekly-forum-challenges.md) | 💡 | Themed roster challenges with a voted leaderboard |
| 8 | [Themes (Light / Dark / Team)](themes.md) | 💡 | Team theme for signed-in users who pick a favorite team |
| 9 | [Weekly Pick'em](pick-em.md) | 🚧 building (Phase 13) | Site-wide leaderboard, leagues, 1.5× playoff points, a Lombardi badge for last season's champion; just for fun |
| 10 | [Going live: hosting](hosting.md) | 🚧 14.1 built (Phase 14) | A real address for fans: one domain, Google sign-in, managed Postgres, scheduled Pick'em scores; heavy scrapes stay on the PC |

## Standing rules for every idea

- **Credit data sources.** Show OTC (contracts) and nflverse/Lee Sharpe
  (games, drafts, trades) in the credits.
- **Start new experimental features as admin-only betas**, with attribution
  for any hand-curated facts, until they are ready for the public.
- **Reuse existing modules** (Draft_IQ, Market_IQ, Player_IQ, GM_IQ,
  Coach_IQ, Fantasy_IQ, Core/cap_engine) rather than writing new math.
