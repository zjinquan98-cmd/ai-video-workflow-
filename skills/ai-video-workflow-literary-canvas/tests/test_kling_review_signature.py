"""Adversarial tests for the offline Ed25519 review-signature verifier."""
import base64
import hashlib
import json
import importlib.util
import unittest
from datetime import datetime, timezone

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

MODULE_PATH = __import__("pathlib").Path(__file__).resolve().parents[1] / "tools" / "kling_review_signature.py"
SPEC = importlib.util.spec_from_file_location("kling_review_signature_tested", MODULE_PATH)
SIGNATURE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SIGNATURE)
ReviewSignatureError = SIGNATURE.ReviewSignatureError
canonical_review_bytes = SIGNATURE.canonical_review_bytes
verify_review_signature = SIGNATURE.verify_review_signature
sign_review_record = SIGNATURE.sign_review_record


NOW = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)


class ReviewSignatureTests(unittest.TestCase):
    def setUp(self):
        self.private = Ed25519PrivateKey.generate()
        self.private_pem = self.private.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ).decode("ascii")
        public_pem = self.private.public_key().public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        ).decode("ascii")
        self.key = {
            "key_id": "reviewer-key-2026-01",
            "reviewer": "reviewer-001",
            "public_key_pem": public_pem,
            "not_before_utc": "2026-01-01T00:00:00Z",
            "not_after_utc": "2027-01-01T00:00:00Z",
            "revoked_at_utc": None,
        }
        self.record = {
            "schema_version": 1,
            "reviewer": "reviewer-001",
            "reviewed_at_utc": "2026-12-14T11:00:00Z",
            "media_sha256": "a" * 64,
            "quality_report_sha256": "b" * 64,
            "job_id": "job-001",
            "external_task_id": "task-001",
            "plan_hash": "c" * 64,
            "shot_id": "S001",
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
            "notes": "Reviewed the complete rendered shot.",
        }
        self.store_bytes = self._store([self.key])
        self.pin = hashlib.sha256(self.store_bytes).hexdigest()
        self._sign()

    @staticmethod
    def _store(keys):
        return json.dumps(
            {"schema_version": 1, "algorithm": "Ed25519", "keys": keys},
            ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        ).encode("utf-8")

    def _sign(self):
        self.record["signature"] = {
            "algorithm": "Ed25519",
            "key_id": self.key["key_id"],
            "signature_base64": "",
        }
        signature = self.private.sign(canonical_review_bytes(self.record))
        self.record["signature"]["signature_base64"] = base64.b64encode(signature).decode("ascii")

    def _verify(self, record=None, store=None, pin="__default__"):
        raw = self.store_bytes if store is None else store
        expected_pin = self.pin if pin == "__default__" else pin
        return verify_review_signature(
            self.record if record is None else record, raw,
            expected_pin, now=NOW,
        )


    def test_review_timestamp_before_key_enrollment_fails(self):
        altered = json.loads(json.dumps(self.record))
        altered["reviewed_at_utc"] = "2025-12-31T23:59:59Z"
        self._resign(altered)
        with self.assertRaisesRegex(ReviewSignatureError, "outside the signing key validity"):
            self._verify(record=altered)

    def test_review_timestamp_without_timezone_fails(self):
        altered = json.loads(json.dumps(self.record))
        altered["reviewed_at_utc"] = "2026-12-14T11:00:00"
        self._resign(altered)
        with self.assertRaisesRegex(ReviewSignatureError, "must include a timezone"):
            self._verify(record=altered)

    def test_naive_verifier_clock_fails(self):
        with self.assertRaisesRegex(ReviewSignatureError, "verification time must be a timezone-aware"):
            verify_review_signature(self.record, self.store_bytes, self.pin,
                                    now=datetime(2026, 12, 14, 12, 0))

    def test_future_review_timestamp_fails(self):
        altered = json.loads(json.dumps(self.record))
        altered["reviewed_at_utc"] = "2026-12-14T12:00:01Z"
        self._resign(altered)
        with self.assertRaisesRegex(ReviewSignatureError, "cannot be in the future"):
            self._verify(record=altered)

    def _resign(self, record):
        record["signature"] = {
            "algorithm": "Ed25519",
            "key_id": self.key["key_id"],
            "signature_base64": "",
        }
        signature = self.private.sign(canonical_review_bytes(record))
        record["signature"]["signature_base64"] = base64.b64encode(signature).decode("ascii")

    def test_local_signer_creates_verifiable_record(self):
        unsigned = {key: value for key, value in self.record.items() if key != "signature"}
        signed = sign_review_record(unsigned, self.private_pem, self.key["key_id"])
        verified = self._verify(record=signed)
        self.assertEqual(verified["status"], "VERIFIED")
        self.assertEqual(signed["signature"]["algorithm"], "Ed25519")

    def test_valid_signature_and_pinned_trust_store_pass(self):
        result = self._verify()
        self.assertEqual(result["status"], "VERIFIED")
        self.assertEqual(result["reviewer"], "reviewer-001")
        self.assertEqual(result["key_id"], "reviewer-key-2026-01")

    def test_any_signed_review_field_mutation_fails(self):
        altered = json.loads(json.dumps(self.record))
        altered["notes"] = "Changed after signing."
        with self.assertRaisesRegex(ReviewSignatureError, "verification failed"):
            self._verify(record=altered)

    def test_media_hash_mutation_fails(self):
        altered = json.loads(json.dumps(self.record))
        altered["media_sha256"] = "e" * 64
        with self.assertRaises(ReviewSignatureError):
            self._verify(record=altered)

    def test_trust_store_pin_mismatch_fails(self):
        with self.assertRaisesRegex(ReviewSignatureError, "pin mismatch"):
            self._verify(pin="0" * 64)

    def test_unknown_key_id_fails(self):
        altered = json.loads(json.dumps(self.record))
        altered["signature"]["key_id"] = "unknown-key"
        with self.assertRaisesRegex(ReviewSignatureError, "unknown"):
            self._verify(record=altered)

    def test_duplicate_key_id_fails(self):
        duplicate_store = self._store([self.key, self.key])
        with self.assertRaisesRegex(ReviewSignatureError, "duplicate"):
            self._verify(store=duplicate_store, pin=hashlib.sha256(duplicate_store).hexdigest())

    def test_duplicate_unrelated_key_id_fails(self):
        unrelated = dict(self.key, key_id="another-reviewer-key")
        duplicate = dict(unrelated)
        store = self._store([self.key, unrelated, duplicate])
        with self.assertRaisesRegex(ReviewSignatureError, "duplicate key_id"):
            self._verify(store=store, pin=hashlib.sha256(store).hexdigest())

    def test_malformed_unrelated_key_record_fails(self):
        unrelated = dict(self.key, key_id="another-reviewer-key")
        unrelated["unexpected"] = "field"
        store = self._store([self.key, unrelated])
        with self.assertRaisesRegex(ReviewSignatureError, "exact schema"):
            self._verify(store=store, pin=hashlib.sha256(store).hexdigest())

    def test_reviewer_key_binding_mismatch_fails(self):
        altered = json.loads(json.dumps(self.record))
        altered["reviewer"] = "someone-else"
        with self.assertRaisesRegex(ReviewSignatureError, "not registered"):
            self._verify(record=altered)

    def test_revoked_key_fails(self):
        revoked = dict(self.key, revoked_at_utc="2026-12-01T00:00:00Z")
        store = self._store([revoked])
        with self.assertRaisesRegex(ReviewSignatureError, "revoked"):
            self._verify(store=store, pin=hashlib.sha256(store).hexdigest())

    def test_expired_key_fails(self):
        expired = dict(self.key, not_after_utc="2026-12-01T00:00:00Z")
        store = self._store([expired])
        with self.assertRaisesRegex(ReviewSignatureError, "validity"):
            self._verify(store=store, pin=hashlib.sha256(store).hexdigest())

    def test_not_yet_valid_key_fails(self):
        future = dict(self.key, not_before_utc="2026-12-15T00:00:00Z")
        store = self._store([future])
        with self.assertRaisesRegex(ReviewSignatureError, "validity"):
            self._verify(store=store, pin=hashlib.sha256(store).hexdigest())

    def test_malformed_base64_fails(self):
        altered = json.loads(json.dumps(self.record))
        altered["signature"]["signature_base64"] = "%%%not-base64%%%"
        with self.assertRaisesRegex(ReviewSignatureError, "strict base64"):
            self._verify(record=altered)

    def test_wrong_algorithm_fails(self):
        altered = json.loads(json.dumps(self.record))
        altered["signature"]["algorithm"] = "RSA"
        with self.assertRaisesRegex(ReviewSignatureError, "algorithm"):
            self._verify(record=altered)

    def test_missing_signature_and_extra_fields_fail(self):
        altered = {key: value for key, value in self.record.items() if key != "signature"}
        with self.assertRaisesRegex(ReviewSignatureError, "exact review"):
            self._verify(record=altered)
        altered = dict(self.record, unexpected="value")
        with self.assertRaisesRegex(ReviewSignatureError, "exact review"):
            self._verify(record=altered)

    def test_invalid_trust_store_json_fails(self):
        raw = b"{not-json"
        with self.assertRaisesRegex(ReviewSignatureError, "valid UTF-8 JSON"):
            self._verify(store=raw, pin=hashlib.sha256(raw).hexdigest())

    def test_duplicate_trust_store_json_fields_fail(self):
        raw = b'{"schema_version":1,"schema_version":1,"algorithm":"Ed25519","keys":[]}'
        with self.assertRaisesRegex(ReviewSignatureError, "duplicate JSON key"):
            self._verify(store=raw, pin=hashlib.sha256(raw).hexdigest())

    def test_missing_out_of_band_pin_fails(self):
        with self.assertRaisesRegex(ReviewSignatureError, "out-of-band"):
            self._verify(pin=None)


if __name__ == "__main__":
    unittest.main()
