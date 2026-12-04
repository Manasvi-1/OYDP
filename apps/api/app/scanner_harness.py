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


def probe_scanner(scanner) -> dict:
    """Probe an adapter. Product sign-off stays blocked in this module."""
    decision = {
        'gate': 'P2-2',
        'owner': SCANNER_OWNER,
        'real_scanner': 'BLOCKED',
        'closes_sf_003': False,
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
