# Weekly Pick'em (Phase 13)

**Status:** 🚧 building (the user's idea, 2026-12-06; plan approved 2026-12-07)

## The idea
Pick the winner of every NFL game each week, with **bonus points for
predicting the final score closely**. This is purely for fun: no money,
no prizes, no odds.

## Why it's fun, and why now
It's a reason to come back every week. The score bonus gives every game
something to sweat, even blowouts. **Timing:** building it now (Week 14
of 2026) catches the last regular-season weeks and the playoffs as a
real test run, so it's polished for a full launch in September 2027.

## Decisions made (by the user, 2026-12-07)
- **One website-wide Pick'em that anyone can join at any time.** Your
  record and points go on a **public leaderboard** in its own tab.
- **Guests can try it.** Their leaderboard spot is kept once they sign
  up, which is meant as a hook to attract sign-ups.
- **Playoffs count the same toward your record but are worth 1.5×
  points**, through the Super Bowl.
- **Seasons reset.** Past seasons are archived and carry no weight into
  the next one, with one exception: **last season's champion gets a
  little Lombardi Trophy badge** next to their name.
- **Leagues:** users can create **private** leagues (for friends) and
  **public** leagues.
- **The score-accuracy bonus scale gets decided when we get there**
  (13.2). The engine takes the scale as a swappable function, so
  choosing one is a one-line change.

## Defaults I've assumed (change any of them)
- **One set of picks per user, used everywhere.** The same picks score
  the site-wide board and every league you're in (the standard Pick'em
  model), so nobody re-picks per league.
- **Joining mid-season:** you score from the week you join. Past games
  can't be picked. A weekly leaderboard sits beside the season one, so
  a late joiner can still win a week.
- **Locking:** each game locks at its own kickoff, enforced
  server-side. The kickoff comes from ESPN's live feed, so flexed games
  lock at the right time.
- **Score guess is optional** and has to agree with the team you
  picked. The bonus counts only when the winner is right.
- **Ties:** a tied game is a push for everyone (no win or loss). It
  scores 0 winner points, though the score bonus can still apply, by
  the scale we pick.
- **Champion = most points through the Super Bowl.** Tiebreakers: more
  correct picks, then the closest Super Bowl score guess.
- **Display names:** the leaderboard is public, so it shows a display
  name you choose, **never your email**. Names are unique and can be
  moderated with the existing admin tools.
- **Leagues need an account** (Guests can't create or join them). A
  private league is joined by invite code or link, and a public league
  is listed for anyone signed in to join. The owner can remove members.
  Cap: 200 members per league and 20 leagues per user.
- **Launch path:** an admin-only beta switch per season (like the mock
  draft), flipped public once tested. Target: an admin test during
  Week 14, public for Week 15 (games from Thu Dec 17).

## Data
- **ESPN's public scoreboard JSON**
  (`site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard?seasontype={2|3}&week={n}&dates={season}`)
  gives exact kickoff times (including flexed games), live status and
  final scores. We store only those facts, credited "Scores and
  schedule: ESPN". Postseason weeks: 1 Wild Card, 2 Divisional, 3
  Conference, 5 Super Bowl (week 4 is the Pro Bowl, which we skip).
  Playoff games show up as "TBD at TBD" until the bracket is set, so we
  import a game once both teams are known.
- **nflverse `games.csv`** stays the historical source for Coach_IQ
  and is the fallback if ESPN's feed ever changes. Its `espn` column
  holds ESPN's game id, so the two match one-to-one.
- **Team codes:** `Core.franchise.current_team_code()` handles ESPN's
  abbreviations (verified on the 2026 schedule; LAR→LA, WSH→WAS).

## Phases
| Phase | What |
|---|---|
| 13.1 | `pickem` app: `Game` + `PickemSeason` (beta switch) models; ESPN scoreboard parser; `sync_games` command; Celery jobs: a daily schedule sync, plus a live-score sync every 10 min that only calls ESPN while a game is in progress |
| 13.2 | Picks + scoring: `Pick` model, kickoff locks, the scoring engine (10 pts for the winner, the score bonus scale, 1.5× in the playoffs, record W-L-push), Guest picks claimed on sign-up |
| 13.3 | Profiles + leaderboards: display names, season and weekly boards, past-season archives, the champion and the Lombardi badge |
| 13.4 | Leagues: private (invite code) and public, with standings |
| 13.5 | Frontend Pick'em tab: this week's game cards (pick + score guess, lock countdown), leaderboards, leagues, archives, and a "sign in to keep your spot" hook for Guests |
| 13.6 | Admin test in Week 14, then flip public |

## Progress
- ✅ **13.1 done (2026-12-07).** `pickem` app:
  - **Models:** `Game` (keyed by ESPN event id) and `PickemSeason`
    (beta switch; flips are audit-logged as `pickem_season`).
  - **Code:** `pickem/scoreboard.py` (ESPN parser) and `manage.py
    sync_games` (`--season`, `--week`, `--postseason`, `--live`).
  - **Celery Beat jobs:** a daily schedule sync, plus a live sync every
    10 minutes that makes no network calls unless a game has kicked off
    and isn't final.
  - **Live run:** 272 regular-season games for 2026 in 15s, 192 of them
    already final. Playoff games are skipped while ESPN still shows
    TBD teams.
  - **Cross-check against nflverse:** all 272 ESPN ids, weeks and
    matchups match. All 180 games final in both agree on the score.
  - **Found and handled: unset kickoff times.** 24 games in Weeks 16–18
    have no time yet. ESPN sends `timeValid: false` with midnight Eastern
    as a placeholder. They're stored with `kickoff_tbd=True` so the page
    can show "Time TBD". The placeholder locks picks early rather than
    late, and the daily sync swaps in the real time once the NFL sets it.
  - **Tests:** 11 parser tests (pytest, 203 total) and 6 Django tests.
    The live sync was tested with a fake ESPN response; it hasn't been
    run during a real game yet (MNF tonight is the first chance).
- ✅ **13.2 done (2026-12-07).** Picks and scoring:
  - **Scoring** (`pickem/scoring.py`, the user's rules):
    - Right winner: 10 points.
    - Score bonus, Option B tiers: exact score 10, combined miss ≤3
      7, ≤7 5, ≤14 2, more 0. It never costs points.
    - Wrong winner: everything is void.
    - Tie: a push with 0 points (nobody can pick a tie).
    - Playoffs: 1.5× points, bonus included. The record counts the same.
  - **`Pick` model:** one per user (or Guest) per game. Results and
    points are stored when the game goes final, so leaderboards are
    plain sums. The sync now saves only games that changed and
    re-scores just those.
  - **Rules enforced server-side:**
    - Picks lock at kickoff, and on any game that's started or been
      postponed.
    - A score guess is optional: give both scores or neither, 0–99, no
      ties, and it must agree with the team picked.
    - A pick can be changed or cleared until kickoff.
  - **Guests:** picks live on a session token. At sign-in **everything
    carries over** (decided 2026-12-07). If the account already picked
    the same game, the account's pick wins.
  - **API** under `/api/pickem/`:

    | Endpoint | What it does |
    |---|---|
    | `rules/` | the scoring rules |
    | `seasons/` (+ admin `PATCH seasons/<year>/`) | seasons you can play; the beta switch |
    | `week/` | games plus your picks (defaults to the current week) |
    | `picks/` (POST) / `picks/<game>/` (DELETE) | make, change or clear a pick |
    | `me/` | your record and points |

  - **Tests:** 16 new scoring tests (pytest, 219 total) and 13 Django
    tests (7 of them API).
  - **Live check on the dev DB** (rolled back): a Guest picked NO @ CAR
    for Week 14, and the pick moved to the account at sign-in. A pick
    on a real Week 13 final (KC 17–10 at LA, guessed 2 points off)
    scored a win worth 17.
  - **Changed by the user after 13.2:** a tied game is a push worth **5
    points** (7.5 in the playoffs), still with no bonus. Picking a tie
    shouldn't score the same as not picking.
- ✅ **13.3 done (2026-12-07).** Profiles, leaderboards, champions:
  - **Display names** (`User.display_name`, 3–24 characters, unique
    ignoring case, no emails, reserved names blocked). Set with `PATCH
    /api/accounts/me/`. Without one, a fan shows as "Fan #<id>". It's
    the only name ever shown publicly.
  - **Privacy fix found on the way:** the public forum exposed every
    poster's email (`author_email`, readable by Guests). It now sends
    `author_name` and `author_badges` instead, and Forum.jsx uses a
    shared `FanName` component.
  - **Leaderboards:** `GET /api/pickem/leaderboard/` for the season, or
    one week with `week=`; past seasons serve as the archive.
    - Ranked by points, then wins; a tie on both shares a rank.
    - Banned accounts drop off.
    - Guests aren't listed, but `me` tells them where they *would*
      rank: the "sign in to keep your spot" hook.
  - **Champions:** the Super Bowl going final crowns the season
    automatically, and `manage.py crown_champions --season` re-checks it.
    Most points wins; tiebreakers are wins, then the closest Super Bowl
    score guess. Anyone still tied is a co-champion. Beta seasons never
    crown.
  - **Lombardi badge:** the latest crowned season's champion(s) wear it
    on leaderboards, the forum and `/api/accounts/me/`. It's cached for
    5 minutes and cleared on crowning.
  - **Tests:** 7 new Pick'em, 4 accounts and 1 forum test. The full
    Django suite was 126 tests, all passing, before 13.3; the re-run is
    pending.
  - **Live check** (rolled back) on real Week 13 finals: three fans with
    different guess accuracy ranked 260 / 221 / 132 points, and no email
    appeared anywhere in the payload.
- ✅ **13.4 done (2026-12-07).** Leagues (`pickem/leagues.py`):
  - **Persistence:** leagues carry over between seasons; standings are
    per season, so past seasons are each league's archive.
  - **Standings** are the leaderboard narrowed to members, using the
    same site-wide picks.
  - **Private:** joined by an 8-character invite code (no 0/O/1/I,
    case-insensitive), or a link carrying the code. Non-members get a
    404, so private leagues can't be found by guessing ids.
  - **Public:** listed and searchable for anyone, and any signed-in fan
    can join.
  - **Guests** can preview an invite ("sign in to join") but need an
    account to join or create.
  - **Owner:** rename, switch public/private, remove members, issue a
    new invite code (the old one stops working), delete. The owner
    can't leave; they delete the league instead. Admins can rename or
    delete offensive leagues in the Django admin.
  - **Limits:** 200 members per league, 20 leagues per fan. Names are
    3–40 characters, with no emails.
  - **API** under `/api/pickem/leagues/`:

    | Endpoint | What it does |
    |---|---|
    | `leagues/` | your leagues, plus public ones (`?q=` search); POST creates one |
    | `invite/?code=` (GET) / `invite/` (POST) | preview an invite, or join with it |
    | `<id>/` | view; PATCH (owner) edits; DELETE (owner) deletes |
    | `<id>/standings/` | league standings |
    | `<id>/join/`, `leave/`, `remove/`, `new-code/` | membership and owner actions |

  - **Tests:** 6 new league tests; Pick'em is at 24 Django tests.
- ✅ **13.5 done (2026-12-07).** The Pick'em tab (`frontend/src/pages/Pickem.jsx`),
  built phone-first. It is open to everyone; each season still sits behind
  its beta switch, so until 2026 is public only admins see games.
  - **Header:** a season picker (past seasons are the archive), a
    champion banner with the Lombardi badge, and an admin "Make public /
    Move back to beta" button. Signed-in fans without a display name are
    asked to pick one.
  - **My picks:**
    - Step through weeks with ‹ › or a dropdown.
    - A summary bar shows your record, points and rank. Guests see
      "Sign in at the top to keep your spot" with the rank they would have.
    - Each game card has big team buttons (52px, easy to tap), an
      optional score guess with a numeric keypad on phones, and a lock
      countdown. A score guess picks its winner for you.
    - Once a game is final the card shows win/loss/push and the points,
      including the score bonus. TBD kickoffs show only the date.
  - **Leaderboard:** season or single week, "Show more", and your own row
    (or a Guest's would-be rank) even when it is off the page.
  - **Leagues:** your leagues, start a league, join with a code, and
    search public leagues. A league page has a share-invite button (the
    phone share sheet, or copy the link), standings (the same board),
    members, owner settings, and Leave. Invite links are
    `/?tab=pickem&join=CODE`.
  - **Layout:** one column on phones, two columns of game cards from `md`
    up. Checked with Playwright at iPhone 13 (390px) and desktop
    (1280px), as a Guest and signed in: nothing overflows and there are
    no page errors. No existing page changed except `MockDraft.jsx`,
    which now imports team names from the shared `frontend/src/teams.js`.
  - **Fixed while checking:** the "Your leagues" list counted only your
    own membership (the filter and the count shared one join). It now
    filters through a subquery, with a regression test; Pick'em is at 25
    Django tests.
- 🚧 **13.6 started (2026-12-07): the admin test in Week 14.**
  - **What this machine is missing:** it has no Redis, so the Celery Beat
    score jobs never run, and no `.env`, so Google/Apple sign-in can't
    work.
  - **Added so the test can run anyway:**
    - `sync_games --watch` does both scheduled jobs in one terminal:
      live scores every 10 minutes (`--every N` to change) and the full
      schedule every 6 hours. A failed sync is reported and retried next
      round. 1 new test; Pick'em is at 26 Django tests.
    - The Vite dev server now also forwards `/admin` and `/static` to
      Django, so signing in at `localhost:5173/admin/login/` signs you
      into the site too.
    - "Make public" / "Move back to beta" now ask before flipping.
  - **Rehearsed** on a scratch copy of the database (Playwright, phone
    and desktop):
    - Admin sign-in lands on the tab, which shows the beta chip, the
      "Make public" button and the display-name prompt.
    - A Week 14 pick saves.
    - Cancelling the confirm keeps the season in beta. Accepting makes
      it public, and a Guest then sees the games. "Move back to beta"
      works.
    - No overflow and no page errors.
  - **Dev database:** every 2026 game is synced and current as of
    2026-12-07. There are no accounts yet.

### 13.6 runbook: the Week 14 admin test (Thu Dec 10 to Mon Dec 14)
**One-time setup:** `py manage.py createsuperuser`. This is your local
admin; the password is only for this machine.

**Each session, in three terminals:**
1. `py manage.py runserver 8001`
2. `cd frontend` then `npm run dev`
3. `py manage.py sync_games --watch`. Leave it running while games are
   on (it's fine all week). Ctrl+C stops it.

**Sign in:** go to `http://localhost:5173/admin/login/?next=/%3Ftab%3Dpickem`.
Use `localhost`, not `127.0.0.1`; the sign-in cookie belongs to one name.

**Things to try:**
- [ ] Pick a display name when the tab asks.
- [ ] Pick all 15 Week 14 games before Thu 8:15 PM ET, with a few score
      guesses.
- [ ] Change a pick and clear one. Check that MIN @ NE locks at kickoff
      on Thursday.
- [ ] While a game is on, scores update within about 10 minutes (watch
      terminal 3).
- [ ] At the final whistle the card shows win or loss and the points.
      The leaderboard and the summary bar agree.
- [ ] **Guest carry-over:** in a private window, pick a few games as a
      Guest, then sign in at the admin login in that window. Those picks
      are yours, and any game you had already picked keeps your
      account's pick.
- [ ] **Leagues:** create one, open the invite link in a private window
      (it shows the "You're invited" preview), rename it, issue a new
      code.
- [ ] **Phone:** use your browser's device mode (F12, then the phone
      icon), or see "Real phone" below.
- [ ] Note anything that feels off, for fixes before Week 15.

**Real phone (optional, not yet tried):**
- Run `npm run dev -- --host` instead of step 2. Your phone, on the same
  Wi-Fi, opens the `Network:` address Vite prints, with `?tab=pickem`
  on the end.
- A Guest works with no other changes.
- Signing in on the phone also needs this line in `.env`, with your PC's
  address:
  `CSRF_TRUSTED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173,http://<PC-IP>:5173`
- `--host` exposes the dev server to your home network, so stop it when
  you're done.

**Flip public:** press "Make public" on the Pick'em tab, before Week 15
kicks off on Thu Dec 17. Everyone who can reach the site sees it at
once, and "Move back to beta" undoes it.
**Real fans need hosting:** the site only runs on this machine, so
fans outside it need it deployed first, with Google/Apple keys and a
Redis worker (or `--watch`) for scores. That is its own step, not part
of 13.6.

## Decided in 13.2 (by the user, 2026-12-07)
- **Score bonus: Option B tiers.** The user rejected a sliding scale
  because a bonus should simply stop at some point (30 off combined
  gets nothing) and must never hurt, and none of it counts if the
  winner is wrong.
- **Guests: everything carries over** on sign-up.
