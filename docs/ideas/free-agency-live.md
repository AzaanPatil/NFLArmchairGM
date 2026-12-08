# Free Agency Live (with fan polls)

**Status:** 💡 idea (the user's, 2026-12-08). Proposed as Phase 17, ready
before free agency opens in March 2027.

## The idea
During free agency, plus the trade deadline and draft week, the site
posts the major moves as they happen:
- **Signings**, each with our value verdict: was it good value, by the
  Player_IQ model's predicted price against the real contract. This is
  the Overpaid / Underpaid engine from Phase 16.
- **Trades**, each with our "at the time" grade (Phase 15) and, once
  published, the media's grades (Phase 15.3b).

Every move gets a **fan poll**: "Who won the trade?" or "Good value?".
Results show after you vote, next to our verdict, so fans can see where
they and the model disagree.

## How it could work
- **Finding the moves:**
  - Signings: the OTC contract refresh already detects new deals. A diff
    against the last refresh gives "new contract" events. During free
    agency the refresh runs on your PC every hour, as today.
  - Trades: nflverse's trades file, plus an admin "post this trade"
    button for speed. The ESPN transactions scraper is broken (empty
    since July), so it can't be relied on.
  - **"Major" moves:** pay above a threshold (for example 5% of the cap
    a year), any trade with a 1st- or 2nd-round pick, or an admin's
    pick. An admin can feature or hide any post.
- **Polls:** a small reusable `polls` app:
  - One vote per account. Guests can vote too, kept with their session
    the way Pick'em keeps a Guest's picks, and the vote carries over on
    sign-up.
  - Results show after voting. Votes can be changed until the poll
    closes.
  - The Phase 15 trade cards can reuse the same polls ("Fans say...").
- **Where it lives:** a "Free Agency" tab, or a feed at the top of the
  site during those windows.
- **Admin beta first,** as with every new feature.

## Open questions
- Will the heavy scrapes keep running on your PC (the Phase 14 plan),
  with pushes during free agency? That would mean posts arrive within
  about an hour. Fully automatic posting would need the server to
  scrape.
- Should fans be able to comment, or only vote? (Voting only is simpler
  to moderate.)

## Existing code it reuses
- Contract refresh and OTC data (Market_IQ), the value model (Player_IQ)
- Trade grades (Phase 15), the Overpaid / Underpaid meter (Phase 16)
- Guest sessions that carry over on sign-up, and public display names
  (Pick'em, Phase 13)
- Admin beta switches (15.5)
