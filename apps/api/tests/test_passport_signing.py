import os

import pytest

from app.passport_signing import (
    PassportSigningUnavailable, build_manifest_payload, canonical_manifest_json,
    digest_canonical, load_active_signing_key, public_key_record, sign_digest,
    verify_manifest_signature,
)


def _seed_env(monkeypatch, key_id='e04-test-key'):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    import base64
    seed = os.urandom(32)
    monkeypatch.setenv('OYDP_PASSPORT_SIGNING_KEY_ID', key_id)
    monkeypatch.setenv('OYDP_PASSPORT_SIGNING_SEED', base64.urlsafe_b64encode(seed).decode().rstrip('='))
    return seed


def test_sign_and_verify_roundtrip(monkeypatch):
    _seed_env(monkeypatch)
    key = load_active_signing_key()
    from datetime import date, datetime, timezone
    payload = build_manifest_payload(
        share_id='11111111-1111-1111-1111-111111111111',
        property_id='22222222-2222-2222-2222-222222222222',
        passport_version_id='33333333-3333-3333-3333-333333333333',
        version_number=1,
        recipient_subject='verifier',
        purpose='diligence_review',
        selected_fields=['claims', 'documents', 'scan_state'],
        selected_claim_ids=['44444444-4444-4444-4444-444444444444'],
        selected_identifier_ids=[],
        selected_review_ids=[],
        selected_document_ids=['55555555-5555-5555-5555-555555555555'],
        selected_source_ids=[],
        valid_from=datetime(2099, 1, 1, tzinfo=timezone.utc),
        valid_until=datetime(2099, 1, 2, tzinfo=timezone.utc),
        report_date=date(2099, 1, 1),
        key_id=key.key_id,
        property_label='Demo',
        property_jurisdiction='KA',
        document_scan_states={'55555555-5555-5555-5555-555555555555': 'quarantined'},
    )
    canonical = canonical_manifest_json(payload)
    digest = digest_canonical(canonical)
    signature = sign_digest(key.private_key, digest)
    assert verify_manifest_signature(key_id=key.key_id, digest=digest, signature=signature)
    assert public_key_record(key.key_id)['algorithm'] == 'Ed25519'
    assert not verify_manifest_signature(key_id=key.key_id, digest=digest, signature=signature[:-1] + bytes([signature[-1] ^ 1]))
    assert not verify_manifest_signature(key_id='unknown', digest=digest, signature=signature)
    tampered = digest_canonical(canonical + ' ')
    assert not verify_manifest_signature(key_id=key.key_id, digest=tampered, signature=signature)


def test_missing_signing_config_fails_closed(monkeypatch):
    monkeypatch.delenv('OYDP_PASSPORT_SIGNING_KEY_ID', raising=False)
    monkeypatch.delenv('OYDP_PASSPORT_SIGNING_SEED', raising=False)
    with pytest.raises(PassportSigningUnavailable):
        load_active_signing_key()
