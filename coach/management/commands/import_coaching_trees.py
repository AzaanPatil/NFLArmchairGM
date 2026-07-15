"""
Load Coach_IQ/data/raw/coaching_trees.csv (hand-curated) into
coach.CoachingTreeEdge.

Uses update_or_create keyed on (protege, mentor, team, start_season) --
mirrors gm.import_gm_tenures.py's incremental-correction pattern, not
sync_coach_records.py's delete+recreate, since this CSV IS hand-curated
and reviewed row by row (the `verified` flag is a QA-review queue that
a full wipe would discard mid-curation).

HARD-FAILS (raises, does not skip/warn) if a curated protege_name or
mentor_name doesn't resolve to an existing Coach row -- this is a
correctness-critical integrity check, not a soft flag: a name that
doesn't resolve is either a typo, a name-spelling mismatch against
games.csv (a real case this caught during curation: "Herman Edwards"
vs. games.csv's "Herm Edwards"), or a coach whose entire career predates
games.csv's 1999 start (e.g. Bill Walsh) and so can never be a valid
node in this graph. Must run AFTER sync_coach_records.

Usage:
    python manage.py import_coaching_trees
"""

from django.core.management.base import BaseCommand, CommandError

from Coach_IQ.systems.tree import load_coaching_trees
from coach.models import Coach, CoachingTreeEdge


class Command(BaseCommand):
    help = "Import Coach_IQ/data/raw/coaching_trees.csv into coach.CoachingTreeEdge"

    def handle(self, *args, **options):
        df = load_coaching_trees()

        coaches_by_id = {c.coach_id: c for c in Coach.objects.all()}

        unresolved = set()
        for row in df.itertuples():
            if row.protege_id not in coaches_by_id:
                unresolved.add(f"{row.protege_name!r} (protege_id={row.protege_id!r})")
            if row.mentor_id not in coaches_by_id:
                unresolved.add(f"{row.mentor_name!r} (mentor_id={row.mentor_id!r})")
        if unresolved:
            raise CommandError(
                "coaching_trees.csv has names that don't resolve to any Coach row "
                "(run sync_coach_records first if you haven't; otherwise this is a "
                "typo, a name-spelling mismatch against games.csv, or a coach whose "
                "career predates games.csv's 1999 start): " + "; ".join(sorted(unresolved))
            )

        created = updated = 0
        for row in df.itertuples():
            _, was_created = CoachingTreeEdge.objects.update_or_create(
                protege=coaches_by_id[row.protege_id],
                mentor=coaches_by_id[row.mentor_id],
                team=row.team,
                start_season=int(row.start_season),
                defaults={
                    "end_season": int(row.end_season),
                    "role": row.role,
                    "source_notes": str(row.source_notes),
                    "verified": bool(row.verified),
                    "last_updated": row.last_updated,
                },
            )
            created += was_created
            updated += not was_created

        self.stdout.write(self.style.SUCCESS(f"Coaching tree edges: {created} created, {updated} updated."))
