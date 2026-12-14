"""End-to-end tests for local Ed25519 review signing and private-key custody."""
import hashlib
import importlib.util
import json
import os
import subprocess
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

SKILL_DIR = Path(__file__).resolve().parents[1]
TOOLS_DIR = SKILL_DIR / "tools"
SIGNER = TOOLS_DIR / "sign_kling_review.py"
SIGNATURE_PATH = TOOLS_DIR / "kling_review_signature.py"
SPEC = importlib.util.spec_from_file_location("sign_cli_signature", SIGNATURE_PATH)
SIGNATURE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SIGNATURE)


def review_record():
    return {
        "schema_version": 1,
        "reviewer": "reviewer-e2e",
        "reviewed_at_utc": "2026-12-14T12:00:00Z",
        "media_sha256": "a" * 64,
        "quality_report_sha256": "b" * 64,
        "job_id": "provider-job-e2e",
        "external_task_id": "external-task-e2e",
        "plan_hash": "c" * 64,
        "shot_id": "S-E2E",
        "approval_hash": "d" * 64,
        "checks": {
            "subject_identity": "PASS",
            "composition_framing": "PASS",
            "motion_continuity": "PASS",
            "story_meaning": "PASS",
            "visual_artifacts": "PASS",
            "audio_quality": "PASS",
            "lip_sync": "PASS",
        },
        "not_applicable_reasons": {},
        "notes": "End-to-end signing fixture.",
    }


class SignKlingReviewCliTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.private = Ed25519PrivateKey.generate()
        self.private_pem = self.private.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
        self.public_pem = self.private.public_key().public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        ).decode("ascii")
        self.key_path = self.root / "reviewer-private.pem"
        self.key_path.write_bytes(self.private_pem)
        self.key_path.chmod(0o600)
        self.review_path = self.root / "unsigned-review.json"
        self.review_path.write_text(
            json.dumps(review_record(), ensure_ascii=False), encoding="utf-8"
        )
        self.output_path = self.root / "signed-review.json"

    def _run(self, key_path=None, output_path=None):
        return subprocess.run(
            [
                sys.executable, str(SIGNER),
                "--review-record", str(self.review_path),
                "--private-key", str(key_path or self.key_path),
                "--key-id", "reviewer-e2e-key-01",
                "--output", str(output_path or self.output_path),
            ],
            cwd=self.root,
            text=True,
            capture_output=True,
            timeout=15,
            check=False,
        )

    def test_subprocess_signs_and_verifies_with_registered_public_key(self):
        result = self._run()
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        status = json.loads(result.stdout)
        self.assertEqual(status["status"], "SIGNED_NOT_RELEASED")
        self.assertEqual(status["algorithm"], "Ed25519")
        signed = json.loads(self.output_path.read_text(encoding="utf-8"))
        store = {
            "schema_version": 1,
            "algorithm": "Ed25519",
            "keys": [{
                "key_id": "reviewer-e2e-key-01",
                "reviewer": "reviewer-e2e",
                "public_key_pem": self.public_pem,
                "not_before_utc": "2026-01-01T00:00:00Z",
                "not_after_utc": "2027-01-01T00:00:00Z",
                "revoked_at_utc": None,
            }],
        }
        raw_store = json.dumps(
            store, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        verified = SIGNATURE.verify_review_signature(
            signed, raw_store, hashlib.sha256(raw_store).hexdigest(),
            now=datetime(2026, 12, 14, 12, 1, tzinfo=timezone.utc),
        )
        self.assertEqual(verified["status"], "VERIFIED")
        self.assertEqual(verified["reviewer"], "reviewer-e2e")
        self.assertEqual(self.output_path.stat().st_mode & 0o777, 0o600)
        self.assertNotIn(self.private_pem.decode("ascii"), result.stdout)
        self.assertNotIn(self.private_pem.decode("ascii"), result.stderr)
        self.assertNotIn(self.private_pem.decode("ascii"), self.output_path.read_text(encoding="utf-8"))

    def test_existing_output_is_never_overwritten(self):
        self.output_path.write_text("keep-existing-bytes", encoding="utf-8")
        result = self._run()
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.output_path.read_text(encoding="utf-8"), "keep-existing-bytes")

    def test_group_or_world_readable_private_key_is_rejected(self):
        self.key_path.chmod(0o644)
        result = self._run()
        self.assertEqual(result.returncode, 2)
        self.assertIn("permissions", result.stderr)
        self.assertFalse(self.output_path.exists())

    def test_symlinked_private_key_is_rejected(self):
        alias = self.root / "key-alias.pem"
        alias.symlink_to(self.key_path)
        result = self._run(key_path=alias)
        self.assertEqual(result.returncode, 2)
        self.assertFalse(self.output_path.exists())

    def test_repository_local_private_key_path_is_rejected(self):
        result = self._run(key_path=SKILL_DIR / "SKILL.md")
        self.assertEqual(result.returncode, 2)
        self.assertIn("outside the repository", result.stderr)
        self.assertFalse(self.output_path.exists())


    def test_owner_read_only_private_key_is_accepted(self):
        self.key_path.chmod(0o400)
        result = self._run()
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertTrue(self.output_path.exists())

    def test_oversized_private_key_is_rejected(self):
        self.key_path.write_bytes(b"A" * (16 * 1024 + 1))
        self.key_path.chmod(0o600)
        result = self._run()
        self.assertEqual(result.returncode, 2)
        self.assertIn("16 KiB", result.stderr)
        self.assertFalse(self.output_path.exists())

    def test_hard_linked_private_key_is_rejected(self):
        alias = self.root / "private-key-hardlink.pem"
        os.link(self.key_path, alias)
        result = self._run(key_path=alias)
        self.assertEqual(result.returncode, 2)
        self.assertIn("hard links", result.stderr)
        self.assertFalse(self.output_path.exists())

    def test_symlinked_parent_directory_is_rejected(self):
        real_dir = self.root / "real-key-dir"
        real_dir.mkdir()
        real_key = real_dir / "reviewer-private.pem"
        shutil.copyfile(self.key_path, real_key)
        real_key.chmod(0o600)
        alias_dir = self.root / "key-dir-alias"
        alias_dir.symlink_to(real_dir, target_is_directory=True)
        result = self._run(key_path=alias_dir / real_key.name)
        self.assertEqual(result.returncode, 2)
        self.assertFalse(self.output_path.exists())

    @unittest.skipUnless(hasattr(os, "mkfifo"), "FIFO is POSIX-only")
    def test_fifo_private_key_is_rejected_without_blocking(self):
        fifo = self.root / "private-key.fifo"
        os.mkfifo(fifo, 0o600)
        result = self._run(key_path=fifo)
        self.assertEqual(result.returncode, 2)
        self.assertIn("regular file", result.stderr)
        self.assertFalse(self.output_path.exists())


if __name__ == "__main__":
    unittest.main()
