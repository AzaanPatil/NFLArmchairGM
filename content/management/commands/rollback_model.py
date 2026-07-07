"""
Roll the LIVE Player_IQ model back to a specific registered version:
copies that version's files back over the flat value_model.joblib/
value_model_meta.json (what load()/every CLI/API call reads), and
flips is_active in the registry to match.

Usage:
    python manage.py rollback_model <version_id>
    python manage.py rollback_model --list
"""

from __future__ import annotations

import shutil
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from content.models import PlayerValueModelVersion

_MODEL_DIR = Path(__file__).resolve().parents[3] / "Player_IQ" / "data" / "models"
_VERSIONS_DIR = _MODEL_DIR / "versions"


class Command(BaseCommand):
    help = "Roll the live Player_IQ model back to a previously registered version"

    def add_arguments(self, parser):
        parser.add_argument("version_id", type=int, nargs="?")
        parser.add_argument("--list", action="store_true", help="List available versions and exit")

    def handle(self, *args, **options):
        if options["list"] or not options["version_id"]:
            for v in PlayerValueModelVersion.objects.all()[:20]:
                flag = " *ACTIVE*" if v.is_active else ""
                self.stdout.write(f"  [{v.id}] {v.trained_at:%Y-%m-%d %H:%M} "
                                   f"— {v.n_samples} samples, MAE {v.cv_mae}%{flag}")
            return

        try:
            version = PlayerValueModelVersion.objects.get(id=options["version_id"])
        except PlayerValueModelVersion.DoesNotExist:
            raise CommandError(f"No model version with id {options['version_id']}. Use --list to see options.")

        src_joblib = _VERSIONS_DIR / version.file_path
        src_meta = src_joblib.with_suffix("").with_suffix(".meta.json")
        if not src_joblib.exists() or not src_meta.exists():
            raise CommandError(f"Version files missing on disk: {src_joblib}")

        shutil.copy2(src_joblib, _MODEL_DIR / "value_model.joblib")
        shutil.copy2(src_meta, _MODEL_DIR / "value_model_meta.json")

        PlayerValueModelVersion.objects.update(is_active=False)
        version.is_active = True
        version.save(update_fields=["is_active"])

        self.stdout.write(self.style.SUCCESS(
            f"Rolled back to version {version.id} ({version.trained_at:%Y-%m-%d %H:%M}). "
            "The live model now serves this version's predictions."
        ))
