"""
content/tests.py — the Phase 8 model registry (sync_model_registry /
rollback_model). Uses a temp directory standing in for Player_IQ's
real models/ folder (via unittest.mock.patch on the commands' module-
level path constants) rather than actually retraining Player_IQ, which
takes 1-2 minutes — the registry logic itself (file scanning, DB sync,
copy-back-on-rollback) doesn't need a real trained model, just files
that exist with the right names/JSON shape. The real end-to-end path
(a live retrain -> sync -> rollback -> model still loads and predicts
correctly) was verified manually against this session's actual
Player_IQ model before writing these; see the Phase 8 commit message.

Run with:
    python manage.py test content
"""

import json
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from content.management.commands import rollback_model, sync_model_registry
from content.models import PlayerValueModelVersion


def _write_version(versions_dir: Path, stamp: str, trained_at: str, n_samples: int = 100) -> None:
    (versions_dir / f"value_model_{stamp}.joblib").write_bytes(b"fake-joblib-bytes")
    (versions_dir / f"value_model_{stamp}.meta.json").write_text(json.dumps({
        "n_samples": n_samples, "cv_mae": 0.5, "cap_now": 303.0, "trained_at": trained_at,
    }))


class ModelRegistryTests(TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.model_dir = Path(self.tmp.name)
        self.versions_dir = self.model_dir / "versions"
        self.versions_dir.mkdir()
        self.active_meta_path = self.model_dir / "value_model_meta.json"

        # Patch both commands' module-level path constants to the temp dir.
        patches = [
            patch.object(sync_model_registry, "_MODEL_DIR", self.model_dir),
            patch.object(sync_model_registry, "_VERSIONS_DIR", self.versions_dir),
            patch.object(sync_model_registry, "_ACTIVE_META_PATH", self.active_meta_path),
            patch.object(rollback_model, "_MODEL_DIR", self.model_dir),
            patch.object(rollback_model, "_VERSIONS_DIR", self.versions_dir),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)

    def _sync(self):
        out = StringIO()
        call_command("sync_model_registry", stdout=out)
        return out.getvalue()

    def test_sync_creates_registry_rows_from_disk(self):
        _write_version(self.versions_dir, "20260101T000000", "2026-01-01T00:00:00")
        _write_version(self.versions_dir, "20260102T000000", "2026-01-02T00:00:00")
        self.active_meta_path.write_text(json.dumps({"trained_at": "2026-01-02T00:00:00"}))

        self._sync()

        self.assertEqual(PlayerValueModelVersion.objects.count(), 2)
        active = PlayerValueModelVersion.objects.get(is_active=True)
        self.assertEqual(active.file_path, "value_model_20260102T000000.joblib")

    def test_sync_is_idempotent(self):
        _write_version(self.versions_dir, "20260101T000000", "2026-01-01T00:00:00")
        self.active_meta_path.write_text(json.dumps({"trained_at": "2026-01-01T00:00:00"}))
        self._sync()
        self._sync()
        self.assertEqual(PlayerValueModelVersion.objects.count(), 1)

    def test_rollback_copies_files_and_flips_active_flag(self):
        _write_version(self.versions_dir, "20260101T000000", "2026-01-01T00:00:00", n_samples=100)
        _write_version(self.versions_dir, "20260102T000000", "2026-01-02T00:00:00", n_samples=200)
        self.active_meta_path.write_text(json.dumps({"trained_at": "2026-01-02T00:00:00"}))
        self._sync()

        old_version = PlayerValueModelVersion.objects.get(file_path="value_model_20260101T000000.joblib")
        call_command("rollback_model", old_version.id, stdout=StringIO())

        # The live "latest" files now reflect the OLD version, not the one that was active before.
        live_meta = json.loads(self.active_meta_path.read_text())
        self.assertEqual(live_meta["trained_at"], "2026-01-01T00:00:00")
        self.assertEqual((self.model_dir / "value_model.joblib").read_bytes(), b"fake-joblib-bytes")

        old_version.refresh_from_db()
        self.assertTrue(old_version.is_active)
        newer = PlayerValueModelVersion.objects.get(file_path="value_model_20260102T000000.joblib")
        self.assertFalse(newer.is_active)

    def test_rollback_unknown_version_errors_cleanly(self):
        with self.assertRaises(CommandError):
            call_command("rollback_model", 9999)
