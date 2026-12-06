# Daily Guessing Game

**Status:** 💡 idea

## The idea
One puzzle a day, the same for everyone, with a streak counter and a
shareable emoji result (like Wordle). Possible modes:
- **Guess the player:** guess from contract clues (position, cap %,
  draft round and pick, team history), with more clues revealed on each
  wrong guess.
- **Higher or lower:** guess whether the next contract's value is higher
  or lower than the current one.
- **Guess the draft slot:** given a player, guess where they were drafted.

## Why it's fun
It's cheap to build, since all the data already exists, and it gives
people a reason to come back every day.

## Existing code it reuses
- Contract data in `content.Contract` / `content.ContractHistory`
- Draft data in `content.DraftPick`

## Open questions
- **Puzzle selection:** deterministic seed by date, or hand-picked by an
  admin.
- **Streaks:** stored on the account for signed-in users; guests use
  localStorage.
