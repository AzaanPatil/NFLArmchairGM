"""
Compute one draft year's pick order into mockdraft.DraftOrderSlot.

--source auto (default): ESPN's official order if it's published (full
first round present), otherwise a projection from the previous season's
nflverse standings plus traded picks. If ESPN can't be reached, auto
falls back to the projection and says so.

Delete + recreate for that year only, like import_prospects.

Usage:
    python manage.py compute_draft_order                       # upcoming draft
    python manage.py compute_draft_order --year 2027 --source projected
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from Coach_IQ.data_scraping.scrape_games import load_games
from Draft_IQ.data_scraping.scrape_espn_board import load_espn_order, upcoming_draft_year
from Draft_IQ.systems.draft_order import draft_order
from Market_IQ.data_scraping.scrape_trades import load_trades
from mockdraft.models import DraftOrderSlot


class Command(BaseCommand):
    help = "Compute a draft year's pick order (ESPN official, or projected from standings)"

    def add_arguments(self, parser):
        parser.add_argument("--year", type=int, default=None, help="Draft year (default: upcoming draft)")
        parser.add_argument("--source", choices=["auto", "espn", "projected"], default="auto")

    def handle(self, *args, **options):
        year = options["year"] or upcoming_draft_year()
        source = options["source"]

        espn_order = None
        if source != "projected":
            try:
                espn_order = load_espn_order(year)
            except Exception as e:   # network/ESPN outage
                if source == "espn":
                    raise CommandError(f"Couldn't load ESPN's {year} order: {e}")
                self.stdout.write(self.style.WARNING(f"ESPN order unavailable ({e}); using the projection."))

        try:
            slots, used, warnings = draft_order(year, load_games(), load_trades(), espn_order, source)
        except ValueError as e:
            raise CommandError(str(e))

        with transaction.atomic():
            DraftOrderSlot.objects.filter(year=year).delete()
            DraftOrderSlot.objects.bulk_create([
                DraftOrderSlot(
                    year=year,
                    overall=int(s.overall),
                    round=int(s.round),
                    pick_in_round=int(s.pick_in_round),
                    original_team=s.original_team,
                    current_team=s.current_team,
                    is_traded=bool(s.is_traded),
                    is_conditional=bool(s.is_conditional),
                    note=(s.note or "")[:255],
                    source=used,
                )
                for s in slots.itertuples(index=False)
            ])

        top = ", ".join(f"{s.overall}. {s.current_team}" for s in slots.head(10).itertuples())
        self.stdout.write(self.style.SUCCESS(
            f"{year} draft order ({used}): {len(slots)} picks, {int(slots['is_traded'].sum())} traded. Top 10: {top}"
        ))
        for w in warnings:
            self.stdout.write(self.style.WARNING(f"  couldn't place: {w}"))
