# Overpaid / Underpaid Meter

**Status:** 💡 idea

## The idea
Every player page gets a visual meter comparing predicted value to actual
contract value. The site also lists the most overpaid and most underpaid
players per team and per position, which gives fans plenty to argue about.

## Existing code it reuses
- The Player_IQ value model (predicted % of cap vs. actual)
- `/api/players/value-report/`
- The model has already been checked against a real case: Deshaun
  Watson's contract shows 17.85% predicted vs. 22.1% actual.

## Open questions
- **Player pages:** these don't exist yet, so this idea may be the reason
  to build a player hub page.
- **Bulk computation:** compute all players at once (cached, like the GM
  indices) or on request.
