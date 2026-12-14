"""Offline Ed25519 authentication for Kling human-review records.

The trust-store SHA-256 pin MUST be obtained and checked out-of-band.
This module never creates identities, private keys, or trust anchors.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
from datetime import datetime, timezone
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey


DOMAIN = b"AI_VIDEO_WORKFLOW_HUMAN_REVIEW_V1\n"
_HASH = re.compile(r"^[0-9a-f]{64}$")
_KEY_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
REVIEW_FIELDS = {
    "schema_version", "reviewer", "reviewed_at_utc", "media_sha256",
    "quality_report_sha256", "job_id", "external_task_id", "plan_hash",
    "shot_id", "approval_hash", "checks", "not_applicable_reasons", "notes",
}
SIGNATURE_FIELDS = {"algorithm", "key_id", "signature_base64"}


class ReviewSignatureError(ValueError):
    """A review signature or its trust evidence is invalid."""


def _unique_json_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ReviewSignatureError("trust store contains a duplicate JSON key")
        result[key] = value
    return result


def _utc(value: Any, field: str) -> datetime:
    if not isinstance(value, str):
        raise ReviewSignatureError(f"{field} must be an ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ReviewSignatureError(f"{field} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ReviewSignatureError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc)


def canonical_review_bytes(record: dict) -> bytes:
    """Canonical signed bytes; signature metadata is deliberately excluded."""
    if not isinstance(record, dict):
        raise ReviewSignatureError("review record must be an object")
    if set(record) != REVIEW_FIELDS | {"signature"}:
        raise ReviewSignatureError("signed review must contain the exact review and signature fields")
    unsigned = {key: value for key, value in record.items() if key != "signature"}
    try:
        encoded = json.dumps(
            unsigned, ensure_ascii=False, sort_keys=True,
            separators=(",", ":"), allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeError) as exc:
        raise ReviewSignatureError("review record cannot be canonicalized") from exc
    return DOMAIN + encoded


def sign_review_record(record: dict, private_key_pem: str, key_id: str) -> dict:
    """Sign an unsigned exact-schema review using a caller-supplied local Ed25519 key."""
    if not isinstance(record, dict) or set(record) != REVIEW_FIELDS:
        raise ReviewSignatureError("unsigned review does not match the exact review schema")
    if not isinstance(key_id, str) or not _KEY_ID.fullmatch(key_id):
        raise ReviewSignatureError("invalid signing key_id")
    if not isinstance(private_key_pem, str) or len(private_key_pem) > 16384:
        raise ReviewSignatureError("private key PEM is invalid")
    try:
        private_key = serialization.load_pem_private_key(private_key_pem.encode("ascii"), password=None)
    except (ValueError, TypeError, UnicodeError) as exc:
        raise ReviewSignatureError("private key PEM cannot be loaded without a password") from exc
    if not isinstance(private_key, Ed25519PrivateKey):
        raise ReviewSignatureError("private key is not Ed25519")
    signed = dict(record)
    signed["signature"] = {"algorithm": "Ed25519", "key_id": key_id, "signature_base64": ""}
    signature = private_key.sign(canonical_review_bytes(signed))
    signed["signature"]["signature_base64"] = base64.b64encode(signature).decode("ascii")
    return signed


def verify_review_signature(
    record: dict,
    trust_store_bytes: bytes,
    expected_trust_store_sha256: str,
    *,
    now: datetime | None = None,
) -> dict:
    """Verify pin, registry, reviewer binding, key lifecycle and Ed25519 signature."""
    if not isinstance(expected_trust_store_sha256, str) or not _HASH.fullmatch(expected_trust_store_sha256):
        raise ReviewSignatureError("an out-of-band lowercase SHA-256 trust-store pin is required")
    if not isinstance(trust_store_bytes, bytes):
        raise ReviewSignatureError("trust store must be supplied as raw bytes")
    if len(trust_store_bytes) > 1024 * 1024:
        raise ReviewSignatureError("trust store exceeds the 1 MiB safety limit")
    actual_pin = hashlib.sha256(trust_store_bytes).hexdigest()
    if actual_pin != expected_trust_store_sha256:
        raise ReviewSignatureError("trust-store SHA-256 pin mismatch")
    try:
        store = json.loads(trust_store_bytes.decode("utf-8"), object_pairs_hook=_unique_json_pairs)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ReviewSignatureError("trust store is not valid UTF-8 JSON") from exc
    if not isinstance(store, dict) or set(store) != {"schema_version", "algorithm", "keys"}:
        raise ReviewSignatureError("trust store does not match the exact schema")
    if type(store["schema_version"]) is not int or store["schema_version"] != 1:
        raise ReviewSignatureError("unsupported trust-store schema version")
    if (store["algorithm"] != "Ed25519" or not isinstance(store["keys"], list)
            or not store["keys"] or len(store["keys"]) > 1000):
        raise ReviewSignatureError("trust store must contain Ed25519 keys")
    required_key_fields = {
        "key_id", "reviewer", "public_key_pem", "not_before_utc",
        "not_after_utc", "revoked_at_utc",
    }
    registered_key_ids = set()
    for item in store["keys"]:
        if not isinstance(item, dict) or set(item) != required_key_fields:
            raise ReviewSignatureError("registered key does not match the exact schema")
        registered_id = item.get("key_id")
        if not isinstance(registered_id, str) or not _KEY_ID.fullmatch(registered_id):
            raise ReviewSignatureError("registered key has an invalid key_id")
        if registered_id in registered_key_ids:
            raise ReviewSignatureError("trust store contains a duplicate key_id")
        registered_key_ids.add(registered_id)
        if not isinstance(item.get("reviewer"), str) or not item["reviewer"].strip():
            raise ReviewSignatureError("registered key reviewer must be a non-empty string")
        if not isinstance(item.get("public_key_pem"), str) or len(item["public_key_pem"]) > 8192:
            raise ReviewSignatureError("registered public key PEM is invalid")
        _utc(item.get("not_before_utc"), "not_before_utc")
        _utc(item.get("not_after_utc"), "not_after_utc")
        if item.get("revoked_at_utc") is not None:
            _utc(item["revoked_at_utc"], "revoked_at_utc")

    signed_bytes = canonical_review_bytes(record)
    signature = record.get("signature")
    if not isinstance(signature, dict) or set(signature) != SIGNATURE_FIELDS:
        raise ReviewSignatureError("review signature metadata is missing or malformed")
    if signature["algorithm"] != "Ed25519":
        raise ReviewSignatureError("unsupported review signature algorithm")
    key_id = signature["key_id"]
    if not isinstance(key_id, str) or not _KEY_ID.fullmatch(key_id):
        raise ReviewSignatureError("invalid signature key_id")
    matches = [item for item in store["keys"] if isinstance(item, dict) and item.get("key_id") == key_id]
    if len(matches) != 1:
        raise ReviewSignatureError("unknown or duplicate signing key_id")
    key_record = matches[0]
    if key_record["key_id"] != key_id or key_record["reviewer"] != record.get("reviewer"):
        raise ReviewSignatureError("signing key is not registered to the claimed reviewer")
    instant_source = datetime.now(timezone.utc) if now is None else now
    if (not isinstance(instant_source, datetime) or instant_source.tzinfo is None
            or instant_source.utcoffset() is None):
        raise ReviewSignatureError("verification time must be a timezone-aware datetime")
    instant = instant_source.astimezone(timezone.utc)
    not_before = _utc(key_record["not_before_utc"], "not_before_utc")
    not_after = _utc(key_record["not_after_utc"], "not_after_utc")
    if not_before >= not_after or instant < not_before or instant >= not_after:
        raise ReviewSignatureError("signing key is not currently within its validity period")
    reviewed_at = _utc(record.get("reviewed_at_utc"), "reviewed_at_utc")
    if reviewed_at > instant:
        raise ReviewSignatureError("review timestamp cannot be in the future")
    if reviewed_at < not_before or reviewed_at >= not_after:
        raise ReviewSignatureError("review timestamp falls outside the signing key validity period")
    revoked = key_record["revoked_at_utc"]
    if revoked is not None:
        _utc(revoked, "revoked_at_utc")
        raise ReviewSignatureError("signing key has been revoked")
    pem = key_record["public_key_pem"]
    if not isinstance(pem, str) or len(pem) > 8192:
        raise ReviewSignatureError("registered public key PEM is invalid")
    try:
        public_key = serialization.load_pem_public_key(pem.encode("ascii"))
    except (ValueError, TypeError, UnicodeError) as exc:
        raise ReviewSignatureError("registered public key PEM cannot be loaded") from exc
    if not isinstance(public_key, Ed25519PublicKey):
        raise ReviewSignatureError("registered public key is not Ed25519")
    encoded_signature = signature["signature_base64"]
    if not isinstance(encoded_signature, str) or len(encoded_signature) > 256:
        raise ReviewSignatureError("signature encoding is invalid")
    try:
        raw_signature = base64.b64decode(encoded_signature, validate=True)
    except (ValueError, TypeError) as exc:
        raise ReviewSignatureError("signature is not strict base64") from exc
    if len(raw_signature) != 64:
        raise ReviewSignatureError("Ed25519 signature must be exactly 64 bytes")
    try:
        public_key.verify(raw_signature, signed_bytes)
    except InvalidSignature as exc:
        raise ReviewSignatureError("Ed25519 signature verification failed") from exc
    return {
        "status": "VERIFIED",
        "algorithm": "Ed25519",
        "key_id": key_id,
        "reviewer": key_record["reviewer"],
        "trust_store_sha256": actual_pin,
    }
