"""Managed Ed25519 signing for E04 living-property-passport manifests."""
from __future__ import annotations

import base64
import hashlib
import json
import os
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

MANIFEST_SCHEMA = 'oydp.passport.manifest.v1'
EVIDENCE_SCOPE = 'oydp_held_evidence'
VERIFICATION_INSTRUCTIONS = (
    'Compute SHA-256 over the UTF-8 canonical_json bytes and compare to digest. '
    'Verify the Ed25519 signature over those digest bytes with the public key for key_id '
    'from GET /v1/passport-signing-keys/{key_id}. '
    'This manifest describes OYDP-held evidence references only; it is not a title certificate '
    'or governmental attestation. Revocation blocks fresh retrieval; previously exported copies '
    'are not re-issued by OYDP.'
)


class PassportSigningUnavailable(RuntimeError):
    """Managed passport signing keys are missing or invalid."""


@dataclass(frozen=True)
class PassportSigningKey:
    key_id: str
    private_key: Ed25519PrivateKey

    @property
    def public_raw(self) -> bytes:
        return self.private_key.public_key().public_bytes_raw()


def _b64url_decode(value: str) -> bytes:
    padded = value + '=' * (-len(value) % 4)
    return base64.urlsafe_b64decode(padded.encode('ascii'))


def _b64url_encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode('ascii').rstrip('=')


def load_active_signing_key() -> PassportSigningKey:
    key_id = (os.getenv('OYDP_PASSPORT_SIGNING_KEY_ID') or '').strip()
    seed = (os.getenv('OYDP_PASSPORT_SIGNING_SEED') or '').strip()
    if not key_id or len(key_id) > 64 or not seed:
        raise PassportSigningUnavailable('Passport signing key is not configured')
    try:
        raw = _b64url_decode(seed)
    except Exception as exc:  # noqa: BLE001 - fail closed on any decode error
        raise PassportSigningUnavailable('Passport signing seed is invalid') from exc
    if len(raw) != 32:
        raise PassportSigningUnavailable('Passport signing seed must be 32 bytes')
    return PassportSigningKey(key_id=key_id, private_key=Ed25519PrivateKey.from_private_bytes(raw))


def known_public_keys() -> dict[str, bytes]:
    """Active key plus optional extra public keys: kid:base64url,kid2:base64url."""
    keys: dict[str, bytes] = {}
    try:
        active = load_active_signing_key()
        keys[active.key_id] = active.public_raw
    except PassportSigningUnavailable:
        pass
    extra = (os.getenv('OYDP_PASSPORT_SIGNING_PUBLIC_KEYS') or '').strip()
    if not extra:
        return keys
    for part in extra.split(','):
        part = part.strip()
        if not part or ':' not in part:
            continue
        kid, material = part.split(':', 1)
        kid = kid.strip()
        material = material.strip()
        if not kid or len(kid) > 64:
            continue
        try:
            raw = _b64url_decode(material)
        except Exception:  # noqa: BLE001
            continue
        if len(raw) == 32:
            keys[kid] = raw
    return keys


def canonical_manifest_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(',', ':'), ensure_ascii=True)


def digest_canonical(canonical_json: str) -> bytes:
    return hashlib.sha256(canonical_json.encode('utf-8')).digest()


def build_manifest_payload(
    *,
    share_id: str,
    property_id: str,
    passport_version_id: str,
    version_number: int,
    recipient_subject: str,
    purpose: str,
    selected_fields: list[str],
    selected_claim_ids: list[str],
    selected_identifier_ids: list[str],
    selected_review_ids: list[str],
    selected_document_ids: list[str],
    selected_source_ids: list[str],
    valid_from: datetime,
    valid_until: datetime,
    report_date: date,
    key_id: str,
    property_label: str | None,
    property_jurisdiction: str | None,
    document_scan_states: dict[str, str],
) -> dict[str, Any]:
    return {
        'evidence_scope': EVIDENCE_SCOPE,
        'key_id': key_id,
        'legal_ownership_asserted': False,
        'manifest_schema': MANIFEST_SCHEMA,
        'passport_version_id': passport_version_id,
        'passport_version_number': version_number,
        'property_id': property_id,
        'property_jurisdiction': property_jurisdiction,
        'property_label': property_label,
        'purpose': purpose,
        'recipient_subject': recipient_subject,
        'report_date': report_date.isoformat(),
        'selected_claim_ids': sorted(selected_claim_ids),
        'selected_document_ids': sorted(selected_document_ids),
        'selected_fields': sorted(selected_fields),
        'selected_identifier_ids': sorted(selected_identifier_ids),
        'selected_review_ids': sorted(selected_review_ids),
        'selected_source_ids': sorted(selected_source_ids),
        'document_scan_states': {
            doc_id: document_scan_states[doc_id]
            for doc_id in sorted(document_scan_states)
        },
        'share_id': share_id,
        'title_verified': False,
        'valid_from': valid_from.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z'),
        'valid_until': valid_until.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z'),
        'verification_instructions': VERIFICATION_INSTRUCTIONS,
    }


def sign_digest(private_key: Ed25519PrivateKey, digest: bytes) -> bytes:
    return private_key.sign(digest)


def verify_manifest_signature(*, key_id: str, digest: bytes, signature: bytes) -> bool:
    public_raw = known_public_keys().get(key_id)
    if public_raw is None:
        return False
    try:
        Ed25519PublicKey.from_public_bytes(public_raw).verify(signature, digest)
    except (InvalidSignature, ValueError):
        return False
    return True


def public_key_record(key_id: str) -> dict[str, str] | None:
    public_raw = known_public_keys().get(key_id)
    if public_raw is None:
        return None
    return {
        'key_id': key_id,
        'algorithm': 'Ed25519',
        'public_key': _b64url_encode(public_raw),
        'evidence_scope': EVIDENCE_SCOPE,
        'notice': (
            'Public verification key for OYDP-held passport manifests only. '
            'Not a governmental signing authority.'
        ),
    }
