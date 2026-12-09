"""
Rebuild every football-data table from the data files in the repo (Phase 14.1).

The heavy scrapes (OverTheCap contracts, ESPN stats, model retraining) run
on the owner's PC; their output files are committed, and each deploy runs
this to bring the database in line with them. Every step either deletes
and recreates its rows or updates them in place, so running it again is
safe. User data (accounts, picks, leagues, mock drafts, rosters, forum)
is never touched: it only points at Teams (updated in place) and at
prospects by ESPN id, which stay the same.

A full rebuild takes a few minutes (the GM indices are most of it), so a
deploy that changes no data files and none of the code that reads them
skips it: the inputs are fingerprinted and compared with the last
successful load (sitecontrol.SiteDataLoad).

Usage:
    python manage.py load_site_data            # skips if nothing changed
    python manage.py load_site_data --force    # rebuild anyway
    python manage.py load_site_data --only import_contracts compute_team_needs
"""

import hashlib
import time

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from Draft_IQ.data_scraping.scrape_espn_board import upcoming_draft_year
from sitecontrol.models import SiteDataLoad

# Everything the steps read or run: the analysis packages (their code and
# data folders) and the Django commands and tables they fill.
FINGERPRINT_DIRS = ["Core", "Draft_IQ", "Market_IQ", "Player_IQ", "Coach_IQ", "GM_IQ", "Fantasy_IQ"]
FINGERPRINT_APP_DIRS = ["content", "gm", "coach", "mockdraft", "sitecontrol", "trades"]
_SKIP_SUFFIXES = {".pyc", ".log", ".lock"}


def fingerprint() -> str:
    base = settings.BASE_DIR
    files = []
    for d in FINGERPRINT_DIRS:
        files += (base / d).rglob("*")
    for app in FINGERPRINT_APP_DIRS:
        files += (base / app / "management" / "commands").glob("*.py")
        files += (base / app / "migrations").glob("*.py")
        files += [base / app / "models.py"]
    digest = hashlib.sha256()
    for path in sorted(p for p in files if p.is_file() and "__pycache__" not in p.parts
                       and p.suffix not in _SKIP_SUFFIXES):
        digest.update(path.relative_to(base).as_posix().encode())
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def steps():
    """(command, args, required) in dependency order."""
    upcoming = upcoming_draft_year()
    return [
        ("import_teams", [], True),
        ("import_draft_history", [], True),
        ("import_trades", [], True),
        ("import_contracts", [], True),
        ("import_contract_history", [], True),
        # The ESPN transactions scraper is known-broken (see the project
        # notes), so an empty or failed import mustn't block a deploy.
        ("import_transactions", [], False),
        ("import_gm_tenures", [], True),
        ("compute_gm_indices", [], True),
        ("compute_trade_grades", [], True),
        ("import_trade_outcome_reviews", [], True),
        ("import_trade_curation", [], True),
        # sync_coach_records deletes coaches (and their tree rows), so the
        # trees are re-imported after it.
        ("sync_coach_records", [], True),
        ("import_coaching_trees", [], True),
        ("compute_coach_tree_index", [], True),
        ("import_prospects", ["--year", str(upcoming - 1)], True),
        ("import_prospects", ["--year", str(upcoming)], True),
        ("compute_draft_order", [], True),
        ("compute_team_needs", [], True),
        ("sync_model_registry", [], True),
    ]


class Command(BaseCommand):
    help = "Rebuild the football-data tables from the repo's data files (safe to re-run)"

    def add_arguments(self, parser):
        parser.add_argument("--only", nargs="+", metavar="COMMAND", help="Run just these steps")
        parser.add_argument("--force", action="store_true", help="Rebuild even if nothing changed")

    def handle(self, *args, **opts):
        plan = [s for s in steps() if not opts["only"] or s[0] in opts["only"]]
        if not plan:
            raise CommandError("No steps match --only.")
        full_run = not opts["only"]
        fp = fingerprint() if full_run else None
        last = SiteDataLoad.objects.first() if full_run else None
        if full_run and not opts["force"] and last and last.fingerprint == fp:
            self.stdout.write(self.style.SUCCESS(
                f"Site data unchanged since {last.loaded_at:%Y-%m-%d %H:%M} UTC; skipping the rebuild (--force to run it)."))
            return
        failed = []
        started = time.monotonic()
        for name, args, required in plan:
            t = time.monotonic()
            label = " ".join([name, *args])
            self.stdout.write(f"--> {label}")
            try:
                call_command(name, *args, stdout=self.stdout, stderr=self.stderr)
            except Exception as exc:
                if required:
                    failed.append(label)
                    self.stderr.write(self.style.ERROR(f"    {label} failed: {exc}"))
                else:
                    self.stderr.write(self.style.WARNING(f"    {label} failed (optional, continuing): {exc}"))
                continue
            self.stdout.write(f"    done in {time.monotonic() - t:.1f}s")

        total = time.monotonic() - started
        if failed:
            raise CommandError(f"{len(failed)} required step(s) failed after {total:.0f}s: {', '.join(failed)}")
        if full_run:
            SiteDataLoad.objects.create(fingerprint=fp, seconds=total)
        self.stdout.write(self.style.SUCCESS(f"Site data loaded: {len(plan)} steps in {total:.0f}s."))
