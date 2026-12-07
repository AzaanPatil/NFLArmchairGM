# Going live: hosting (Phase 14)

**Status:** 📐 planning (asked 2026-12-07, during the Pick'em Week 14 test)

## The goal
Real fans open the site at a real web address, on a phone or a computer,
sign in with Google, and Pick'em scores update without anyone running
anything. Today the site only runs on the user's PC.

**Timing:**
- **Stretch goal:** live for Week 15, which kicks off Thu Dec 17.
- **Realistic goal:** live before Wild Card weekend in January, so the
  playoffs (1.5× points) are the public debut.

## What the site needs (found 2026-12-07)
- **Two halves.** A Django API, and a React page that only the Vite dev
  server serves today. Nothing serves the built React page in
  production yet.
- **Data files on disk.** The site reads these while it runs: contract
  CSVs, player stats, the draft board, and the trained player-value
  model. They total about 20 MB and are already in git.
- **Background jobs:**

  | Job | How often | Notes |
  |---|---|---|
  | Pick'em live scores | every 10 min | light |
  | Pick'em schedule | daily | light |
  | Mock draft guest cleanup | daily | light |
  | Contracts and transactions | hourly check | scrapes OTC with Playwright, a full browser |
  | Player stats + model retrain | weekly | Playwright scrape of ESPN, then about 20–30 min of training |
  | Draft board, order and needs | weekly | |

  Celery and Redis drive these in the code, but that setup has never
  run.
- **Database:** about 72,000 rows of imported football data, each table
  rebuildable from the files with an `import_*` / `compute_*` command.
  No user accounts yet, so there's nothing personal to move.
- **Memory:** a web process peaks at about 225 MB once the player-value
  model loads. A 512 MB server fits one process with a few threads.
- **Security:** Django's production check (`check --deploy`) flags only
  four HTTPS settings, all simple to set.

## Recommended design
1. **One address for everything.** Django serves the React page, the
   API, the admin and sign-in from the same domain, using WhiteNoise
   for the files. This means:
   - no cross-site cookie or CORS trouble
   - one sign-in redirect address to register with Google
   - one service to pay for
2. **Heavy data refreshes stay on your PC.** You keep running the
   re-imports you run today (contracts, stats/model, draft board),
   commit the data files and push. The host redeploys and re-imports.
   Why:
   - Running a full browser on a small server is heavy.
   - Sites block scrapers from data-center addresses more often.
   - You already refresh by hand.
3. **Light jobs on the host's scheduler, with no Redis.** The host's
   cron runs the Pick'em live sync every 10 minutes, plus the daily
   schedule sync and guest cleanup. These are the same management
   commands. Celery stays in the code for later.
4. **Managed Postgres with daily backups.** It starts empty: migrate,
   then load the football data with the import commands.
5. **Google sign-in only at launch.** Apple needs the $99/year Apple
   Developer Program and a secret that must be renewed every 6 months.
   Add it later if fans ask.
6. **Production settings:**
   - debug off
   - a real secret key
   - HTTPS-only cookies plus the four settings above
   - the real domain in the allowed hosts
   - gunicorn as the web server (1 process × 4 threads)
   - errors logged where you can read them
7. **A short privacy policy and terms page** on the site itself. Google
   requires a privacy policy on the same domain for its sign-in
   screen, and the site stores emails.

## Host options
Prices are approximate, from late-2026 pricing pages and reviews;
confirm them at sign-up.

| | **Render** (recommended) | Railway | Small VPS (DigitalOcean, Hetzner…) |
|---|---|---|---|
| Web | Starter, ~$7/mo, 512 MB | usage-based; Hobby $5/mo includes $5 of use | ~$5–7/mo |
| Postgres | Basic, ~$6/mo + storage | usage-based | you install and run it |
| Scheduled jobs | cron jobs, ~$1/mo minimum each | built in | cron |
| HTTPS, deploys, backups | managed; push to GitHub to deploy | managed | all yours |
| Rough total | **~$15–20/mo** | ~$5–15/mo, varies with traffic | ~$6/mo plus your time |

Why Render:
- a predictable flat bill
- Postgres backups built in
- real cron jobs
- deploys on `git push`

Railway can be cheaper at low traffic but bills by usage. A VPS is the
cheapest, but you become its system administrator (security updates,
HTTPS certificates, backups).

On top of any host: a domain, about $10–15/year.

## Decisions for the user
1. **Host:** Render (recommended), Railway, or a VPS.
2. **Budget:** about $15–20/month plus the domain. Is that OK?
3. **Domain name.** Heads-up: "NFL" is a trademark the league actively
   protects. A domain with "NFL" in it risks a complaint or takedown,
   even with the "not affiliated" footer. It may be worth picking a
   name without it. (This is a risk to weigh, not legal advice.)
4. **Google only at launch, Apple later:** yes or no.
5. **Target:** Week 15 (stretch) or before the playoffs.

## Phases
| Step | What | Who | Needs anything external? |
|---|---|---|---|
| 14.1 | **Production-ready code:** settings from the environment with safe production defaults; Django serves the React build; gunicorn; a build and release script (migrate + import data); cron-ready commands; privacy and terms pages; a health-check URL. Desktop and phone look unchanged. | Claude | No, can start now |
| 14.2 | **Accounts:** domain, host account, Google Cloud sign-in client (redirect `https://<domain>/accounts/google/login/callback/`), sign-in screen with the privacy policy link. Claude writes a click-by-click guide. | User | Yes |
| 14.3 | **First deploy:** environment settings, Postgres, load football data, cron jobs. You sign in with Google and get promoted to admin. Then a smoke test on a real phone and computer over the internet, with Pick'em still in beta. | Both | Yes |
| 14.4 | **Go live:** "Make public" on Pick'em, watch the logs through the first weekend, test restoring a backup. | Both | — |
| Later | Apple sign-in; error alerts (for example Sentry's free tier); server-side data refreshes; Celery + Redis if jobs outgrow cron. | | |

**Fitting it around the Week 14 test:**
- Thu–Mon: you test Pick'em locally (13.6) while 14.1 is built.
- 14.2 happens on your schedule.
- If the accounts are ready by about Mon Dec 14, 14.3 runs Tue–Wed
  and Pick'em can go public for Thu Dec 17.

## Risks
- **Data freshness depends on you** running the re-imports, as today.
  The site shows each dataset's date, so stale data is visible rather
  than hidden.
- **ESPN's scoreboard API is unofficial** and could change without
  notice. Load on it is tiny: one call per 10 minutes while games are
  on. nflverse's schedule data is the fallback.
- **Avoid free web tiers.** They go to sleep, so the first visit takes
  many seconds and scheduled jobs can miss runs.

## Progress
- 2026-12-07: findings above, measured on the dev machine (data sizes,
  table counts, memory, `check --deploy`).
