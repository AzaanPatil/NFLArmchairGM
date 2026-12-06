# Weekly Pick'em

**Status:** 💡 idea (the user's own idea, 2026-12-06)

## The idea
Pick the winner of every NFL game each week, with **bonus points for
predicting the final score closely**. This is purely for fun: no money,
no prizes, no odds. It has weekly and season leaderboards.

## Why it's fun
It's a reason to come back every week of the season, and the
score-prediction bonus gives every game something to sweat, even
blowouts.

## Existing code it reuses
- **Schedule, kickoff times and final scores:** nflverse `games.csv`
  (`Coach_IQ/data_scraping/scrape_games.py`) has `gameday`, `gametime`,
  `home_team`/`away_team` and `home_score`/`away_score`. No new data
  source is needed.
- **Team codes:** `Core.franchise.current_team_code()` (Phase 12.2).
- **Accounts:** Guest/User tiers. Picks need a signed-in user for a
  leaderboard; Guests could try a week without saving.
- **Scheduled jobs:** Celery Beat, used to score finished games.

## Scoring (first draft, to tune)
- **Correct winner:** 10 points.
- **Score bonus, up to 10 points:** based on how far off the predicted
  score was, for example `max(0, 10 - (|home diff| + |away diff|) / 2)`.
  An exact score gets the full 10; being off by 20 combined points gets
  0. The bonus only counts when the winner is right, so nobody farms
  points by predicting close scores for the wrong team.
- **Ties:** a correct tie pick gets a large bonus.

## Open questions
- **Locking:** picks lock at each game's kickoff (`gameday` +
  `gametime`, Eastern time). Is a pick saved one minute before kickoff
  fine?
- **Result freshness:** the games cache refreshes every 7 days, which is
  too slow for results. Game days need an hourly (or more frequent)
  refresh on Sundays, Mondays and Thursdays.
- **Private leagues** (friends compete in their own group): v1 or later?
- **Playoffs:** keep going with a double-points round?
- **Public vs. beta:** like other new features, start as an admin beta,
  or open it to everyone right away?
