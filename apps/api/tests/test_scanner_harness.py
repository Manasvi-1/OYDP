"""CI quarantine scenarios. The production scanner dependency stays empty."""
from app.documents import get_document_scanner
from app.scanner_harness import (
    FakeScanner, probe_scanner, quarantine_transition, storage_key_rotation_holds, wrong_tenant_can_open,
)

PDF = b'%PDF-1.4\n%OYDP-SYNTHETIC-CLEAN\n'
KEY = b'A' * 32


def test_production_scanner_is_not_the_ci_fake():
    scanner = get_document_scanner()
    assert scanner is None
    decision = probe_scanner(scanner)
    assert decision['real_scanner'] == 'BLOCKED'
    assert decision['status'] == 'BLOCKED'
    assert decision['closes_sf_003'] is False
    assert decision['owner'] == 'repository owner'


def test_clean_scan_releases_and_flagged_scan_does_not():
    clean = quarantine_transition('quarantined', FakeScanner(['pass']), PDF, 'application/pdf')
    assert clean == {'state': 'pass', 'released': True, 'error': None}
    flagged = quarantine_transition('quarantined', FakeScanner(['fail']), PDF, 'application/pdf')
    assert flagged == {'state': 'fail', 'released': False, 'error': None}


def test_timeout_stays_quarantined_and_retry_is_a_new_attempt():
    scanner = FakeScanner(['timeout', 'fail'])
    first = quarantine_transition('quarantined', scanner, PDF, 'application/pdf')
    assert first == {'state': 'quarantined', 'released': False, 'error': 'scanner_unavailable'}
    second = quarantine_transition(first['state'], scanner, PDF, 'application/pdf')
    assert second['state'] == 'fail'
    assert second['released'] is False
    assert scanner.calls == 2


def test_timeout_then_clean_does_not_release_on_the_failed_attempt():
    scanner = FakeScanner(['timeout', 'pass'])
    first = quarantine_transition('quarantined', scanner, PDF, 'application/pdf')
    assert first['released'] is False
    second = quarantine_transition(first['state'], scanner, PDF, 'application/pdf')
    assert second == {'state': 'pass', 'released': True, 'error': None}


def test_flagged_decision_does_not_scan_again():
    scanner = FakeScanner(['fail', 'pass'])
    first = quarantine_transition('quarantined', scanner, PDF, 'application/pdf')
    second = quarantine_transition(first['state'], scanner, PDF, 'application/pdf')
    assert second['error'] == 'already_decided'
    assert second['released'] is False
    assert scanner.calls == 1


def test_wrong_tenant_cannot_open_sealed_bytes():
    opened = wrong_tenant_can_open(
        KEY, 'tenant-a', 'tenant-b', 'property-1', 'document-1', 'application/pdf', PDF)
    assert opened is False


def test_same_tenant_can_open_its_own_ciphertext():
    opened = wrong_tenant_can_open(
        KEY, 'tenant-a', 'tenant-a', 'property-1', 'document-1', 'application/pdf', PDF)
    assert opened is True


def test_fake_and_always_pass_cannot_close_the_real_scanner_gate():
    fake = probe_scanner(FakeScanner(['pass', 'fail']))
    assert fake['status'] == 'CI_FAKE_ONLY'
    assert fake['closes_sf_003'] is False

    class _AlwaysPass:
        def scan(self, payload, media_type):
            del payload, media_type
            return 'pass'

    rejected = probe_scanner(_AlwaysPass())
    assert rejected['status'] == 'REJECTED'
    assert rejected['real_scanner'] == 'BLOCKED'
    assert rejected['closes_sf_003'] is False


def test_storage_key_rotation_harness_holds_and_ops_rotation_stays_blocked():
    decision = storage_key_rotation_holds(
        b'A' * 32, b'B' * 32, 'tenant-a', 'property-1', 'document-1', 'application/pdf', PDF)
    assert decision['harness'] == 'READY'
    assert decision['holds'] is True
    assert decision['ops_rotation'] == 'BLOCKED'
    assert decision['closes_sf_003'] is False
    assert decision['old_ciphertext_opened_by_new_key'] is False
    assert decision['new_ciphertext_opened_by_old_key'] is False
    assert decision['new_ciphertext_opened_by_new_key'] is True
    rejected = storage_key_rotation_holds(
        b'A' * 32, b'A' * 32, 'tenant-a', 'property-1', 'document-1', 'application/pdf', PDF)
    assert rejected['harness'] == 'REJECTED'
    assert rejected['holds'] is False
    assert rejected['ops_rotation'] == 'BLOCKED'


def test_probe_keeps_key_rotation_ops_blocked():
    decision = probe_scanner(None)
    assert decision['storage_key_rotation'] == 'BLOCKED'
    assert decision['key_rotation_harness'] == 'READY'
    assert decision['named_person'] == 'UNASSIGNED'


def test_differentiating_probe_stays_blocked_without_a_product_signoff():
    class _Split:
        def scan(self, payload, media_type):
            del media_type
            if b'FLAGGED' in payload:
                return 'fail'
            return 'pass'

    decision = probe_scanner(_Split())
    assert decision['status'] == 'PROBE_DIFFERENTIATES'
    assert decision['real_scanner'] == 'BLOCKED'
    assert decision['closes_sf_003'] is False
