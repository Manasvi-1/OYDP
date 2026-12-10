"""CI quarantine harness. This is not a malware scanner.

``get_document_scanner`` stays empty. ``FakeScanner`` exists so tests can
exercise clean, flagged, timeout, and retry decisions. A passing fake does
not close SF-003.
"""
from __future__ import annotations

from app.documents import (
    DocumentRejected, ScannerUnavailable, StorageUnavailable, aad_for,
    authenticated_plaintext, digest_bytes, gate_download, scan_outcome, seal,
)

SCANNER_OWNER = 'repository owner'
_CLEAN = b'%PDF-1.4\n%OYDP-HARNESS-CLEAN\n'
_FLAGGED = b'%PDF-1.4\n%OYDP-HARNESS-FLAGGED\n'


class FakeScanner:
    """Scripted scanner for CI. Steps are ``pass``, ``fail``, or ``timeout``."""

    def __init__(self, script: list[str]):
        self._script = list(script)
        self.calls = 0

    def scan(self, payload: bytes, media_type: str) -> str:
        del payload, media_type
        self.calls += 1
        if not self._script:
            raise TimeoutError('scanner timed out')
        step = self._script.pop(0)
        if step == 'timeout':
            raise TimeoutError('scanner timed out')
        if step in {'pass', 'fail'}:
            return step
        raise RuntimeError('unexpected harness step')


def quarantine_transition(prior: str, scanner, payload: bytes, media_type: str) -> dict:
    """One scan attempt. Timeout leaves the file quarantined. No automatic retry.

    A later call is a new attempt, and only while the state is still
    ``quarantined``. ``fail`` and ``pass`` are terminal for this harness.
    Bytes are released only after ``pass``.
    """
    if prior != 'quarantined':
        return {'state': prior, 'released': False, 'error': 'already_decided'}
    try:
        outcome = scan_outcome(scanner, payload, media_type)
    except ScannerUnavailable:
        return {'state': 'quarantined', 'released': False, 'error': 'scanner_unavailable'}
    if outcome == 'pass':
        gate_download('pass')
        return {'state': 'pass', 'released': True, 'error': None}
    try:
        gate_download(outcome)
    except DocumentRejected:
        return {'state': 'fail', 'released': False, 'error': None}
    return {'state': 'fail', 'released': False, 'error': 'download_gate_opened'}


def wrong_tenant_can_open(key: bytes, tenant_a: str, tenant_b: str, property_id: str,
                          document_id: str, media_type: str, payload: bytes) -> bool:
    """Return whether tenant B can open ciphertext sealed for tenant A. Expected false."""
    nonce, ciphertext = seal(key, payload, aad_for(tenant_a, property_id, document_id, media_type))
    try:
        authenticated_plaintext(
            key, nonce, ciphertext,
            aad_for(tenant_b, property_id, document_id, media_type),
            media_type, len(payload), digest_bytes(payload),
        )
    except StorageUnavailable:
        return False
    return True


def _can_open(key: bytes, nonce: bytes, ciphertext: bytes, aad: bytes, media_type: str, payload: bytes) -> bool:
    try:
        authenticated_plaintext(
            key, nonce, ciphertext, aad, media_type, len(payload), digest_bytes(payload),
        )
    except StorageUnavailable:
        return False
    return True


def storage_key_rotation_holds(
    old_key: bytes, new_key: bytes, tenant_id: str, property_id: str, document_id: str,
    media_type: str, payload: bytes,
) -> dict:
    """In-process proof that a new 32-byte key does not open the previous seal.

    This is not a KMS, a rotation runbook, or a malware product. Ops rotation
    stays BLOCKED even when the harness holds.
    """
    decision = {
        'harness': 'REJECTED',
        'ops_rotation': 'BLOCKED',
        'holds': False,
        'closes_sf_003': False,
        'reason': 'rotation harness requires two distinct 32-byte keys',
    }
    if (
        not isinstance(old_key, (bytes, bytearray)) or not isinstance(new_key, (bytes, bytearray))
        or len(old_key) != 32 or len(new_key) != 32 or bytes(old_key) == bytes(new_key)
    ):
        return decision
    aad = aad_for(tenant_id, property_id, document_id, media_type)
    old_nonce, old_ciphertext = seal(bytes(old_key), payload, aad)
    new_nonce, new_ciphertext = seal(bytes(new_key), payload, aad)
    old_opened_by_new = _can_open(bytes(new_key), old_nonce, old_ciphertext, aad, media_type, payload)
    new_opened_by_old = _can_open(bytes(old_key), new_nonce, new_ciphertext, aad, media_type, payload)
    new_opened_by_new = _can_open(bytes(new_key), new_nonce, new_ciphertext, aad, media_type, payload)
    holds = (not old_opened_by_new) and (not new_opened_by_old) and new_opened_by_new
    decision['holds'] = holds
    decision['old_ciphertext_opened_by_new_key'] = old_opened_by_new
    decision['new_ciphertext_opened_by_old_key'] = new_opened_by_old
    decision['new_ciphertext_opened_by_new_key'] = new_opened_by_new
    if holds:
        decision['harness'] = 'READY'
        decision['reason'] = 'in-process AES-GCM rotation holds; no storage-key rotation was operated'
        return decision
    decision['reason'] = 'rotation harness failed'
    return decision


def probe_scanner(scanner) -> dict:
    """Probe an adapter. Product sign-off and ops key rotation stay blocked."""
    decision = {
        'gate': 'P2-2',
        'owner': SCANNER_OWNER,
        'named_person': 'UNASSIGNED',
        'real_scanner': 'BLOCKED',
        'closes_sf_003': False,
        'storage_key_rotation': 'BLOCKED',
        'key_rotation_harness': 'READY',
        'status': 'BLOCKED',
        'reason': 'get_document_scanner returned none',
    }
    if scanner is None:
        return decision
    if isinstance(scanner, FakeScanner):
        decision['status'] = 'CI_FAKE_ONLY'
        decision['reason'] = 'FakeScanner is CI scaffolding and is not a malware product'
        return decision
    results = []
    try:
        for payload in (_CLEAN, _FLAGGED):
            results.append(scan_outcome(scanner, payload, 'application/pdf'))
    except ScannerUnavailable:
        decision['reason'] = 'scanner probe failed closed'
        return decision
    if results == ['pass', 'pass']:
        decision['status'] = 'REJECTED'
        decision['reason'] = 'probe returned pass for every sample'
        return decision
    if 'pass' in results and 'fail' in results:
        decision['status'] = 'PROBE_DIFFERENTIATES'
        decision['reason'] = 'in-process probe only; a named product scanner is not signed off'
        return decision
    decision['reason'] = 'probe did not return both pass and fail'
    return decision
