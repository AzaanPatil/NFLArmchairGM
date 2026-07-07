"""
Scan Player_IQ/data/models/versions/ (written by PlayerValueModel.save())
into content.PlayerValueModelVersion, and mark whichever version's
trained_at matches the current flat value_model_meta.json as active.

Same ETL pattern as import_teams/import_contracts: the file layout is
the source of truth, this command just reflects it into the DB for a
browsable/rollback-able registry.

Usage:
    python manage.py sync_model_registry
"""

from __future__ import annotations

import json
from pathlib import Path

from django.core.management.base import BaseCommand
from django.utils.dateparse import parse_datetime
from django.utils.timezone import is_naive, make_aware

from content.models import PlayerValueModelVersion

_MODEL_DIR = Path(__file__).resolve().parents[3] / "Player_IQ" / "data" / "models"
_VERSIONS_DIR = _MODEL_DIR / "versions"
_ACTIVE_META_PATH = _MODEL_DIR / "value_model_meta.json"


def _parse_dt(raw: str):
    dt = parse_datetime(raw)
    if dt is None:
        raise ValueError(f"Unparseable trained_at timestamp: {raw!r}")
    return make_aware(dt) if is_naive(dt) else dt


class Command(BaseCommand):
    help = "Sync Player_IQ's versioned model files into the content.PlayerValueModelVersion registry"

    def handle(self, *args, **options):
        if not _VERSIONS_DIR.exists():
            self.stdout.write(self.style.WARNING(
                f"No versions directory at {_VERSIONS_DIR} — run `manage.py` Player_IQ training "
                "at least once (PlayerValueModel.save() creates it)."
            ))
            return

        active_trained_at = None
        if _ACTIVE_META_PATH.exists():
            active_trained_at = json.loads(_ACTIVE_META_PATH.read_text()).get("trained_at")

        created, updated = 0, 0
        seen_paths = set()
        for meta_path in sorted(_VERSIONS_DIR.glob("*.meta.json")):
            meta = json.loads(meta_path.read_text())
            joblib_path = meta_path.with_suffix("").with_suffix(".joblib")
            rel_path = joblib_path.relative_to(_VERSIONS_DIR).as_posix()
            seen_paths.add(rel_path)

            trained_at_raw = meta.get("trained_at")
            if not trained_at_raw:
                continue

            _, was_created = PlayerValueModelVersion.objects.update_or_create(
                file_path=rel_path,
                defaults={
                    "trained_at": _parse_dt(trained_at_raw),
                    "n_samples": meta.get("n_samples", 0),
                    "cv_mae": meta.get("cv_mae", 0.0),
                    "cap_now": meta.get("cap_now", 0.0),
                    "is_active": trained_at_raw == active_trained_at,
                },
            )
            created += was_created
            updated += not was_created

        # Guard against drift: exactly one row (or zero, if nothing matched) should be active.
        active_qs = PlayerValueModelVersion.objects.filter(is_active=True)
        if active_qs.count() > 1:
            keep = active_qs.order_by("-trained_at").first()
            active_qs.exclude(id=keep.id).update(is_active=False)

        self.stdout.write(self.style.SUCCESS(
            f"Model registry synced: {created} created, {updated} updated "
            f"({len(seen_paths)} versions on disk)."
        ))
