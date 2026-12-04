"""Phase 2 identity, privacy, and review predicates. No live provider is enrolled."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.phase2_gates import (
    PILOT_GEOGRAPHY, assess_live_idp, assess_pilot_review, deletion_allowed,
    deletion_implemented, pilot_real_records_allowed,
)
from tools.dev_oidc import DevOidc

ROOT = Path(__file__).resolve().parents[3]
PDF_KID = 'dev-1'


@pytest.fixture
def issuer():
    server = DevOidc(
        'http://127.0.0.1:9', 'oydp-api', 'oydp-web', ['http://127.0.0.1:3000/auth/callback'], port=0)
    server.port = 0
    server.start()
    server.issuer = f'http://127.0.0.1:{server.httpd.server_address[1]}'
    try:
        yield server
    finally:
        server.stop()


def test_dev_oidc_kid_stays_blocked_for_live_idp(issuer):
    assert issuer.jwks()['keys'][0]['kid'] == PDF_KID
    decision = assess_live_idp(
        issuer=issuer.issuer, kid=PDF_KID, discovery_ok=True, claims_ok=True, revocation_observed=True)
    assert decision['live_idp'] == 'BLOCKED'
    assert decision['evidence_class'] == 'synthetic_dev_oidc'
    assert decision['owner'] == 'repository owner'
    assert decision['closes_sf_006'] is False


def test_missing_provider_is_blocked_with_owner():
    decision = assess_live_idp(
        issuer='http://127.0.0.1:8080/realms/oydp', kid=None,
        discovery_ok=False, claims_ok=False, revocation_observed=False)
    assert decision['live_idp'] == 'BLOCKED'
    assert decision['owner'] == 'repository owner'
    assert decision['closes_sf_006'] is False


def test_verified_claims_without_revocation_do_not_close_sf_006():
    decision = assess_live_idp(
        issuer='http://127.0.0.1:8080/realms/oydp', kid='realm-key-1',
        discovery_ok=True, claims_ok=True, revocation_observed=False)
    assert decision['evidence_class'] == 'claims_only'
    assert decision['live_idp'] == 'BLOCKED'
    assert decision['closes_sf_006'] is False


def test_operator_attestation_still_does_not_close_sf_006():
    decision = assess_live_idp(
        issuer='http://127.0.0.1:8080/realms/oydp', kid='realm-key-1',
        discovery_ok=True, claims_ok=True, revocation_observed=True)
    assert decision['live_idp'] == 'OPERATOR_ATTESTED'
    assert decision['closes_sf_006'] is False


def test_deletion_is_not_implemented_and_legal_hold_denies(monkeypatch):
    assert deletion_implemented() is False
    assert deletion_allowed(legal_hold=False, counsel_signed=True) is False
    assert deletion_allowed(legal_hold=True, counsel_signed=True) is False
    monkeypatch.setattr('app.phase2_gates.deletion_implemented', lambda: True)
    assert deletion_allowed(legal_hold=True, counsel_signed=True) is False
    assert deletion_allowed(legal_hold=False, counsel_signed=False) is False
    assert deletion_allowed(legal_hold=False, counsel_signed=True) is True


def test_consent_schema_has_export_purpose_and_no_legal_hold():
    sql = (ROOT / 'infra' / 'db' / '012_trusted_evidence.sql').read_text(encoding='utf-8')
    assert "purpose = 'passport_export'" in sql
    assert 'legal_hold' not in sql.lower()
    assert 'retention' not in sql.lower()


def _complete_review(**overrides):
    record = {
        'reviewer_name': 'A. Reviewer',
        'reviewer_affiliation': 'Example Assurance LLP',
        'date': '2026-12-04',
        'scope': 'OYDP Bengaluru Urban pilot, pre-production',
        'geography': PILOT_GEOGRAPHY,
        'findings_acknowledged': True,
    }
    record.update(overrides)
    return record


def test_missing_review_blocks_real_records():
    decision = assess_pilot_review(None)
    assert decision['status'] == 'BLOCKED'
    assert decision['owner'] == 'independent security reviewer'
    assert decision['real_records_authorized'] is False
    assert pilot_real_records_allowed() is False


@pytest.mark.parametrize('record', [
    {'reviewer_name': 'self', 'reviewer_affiliation': 'Example Assurance LLP', 'geography': PILOT_GEOGRAPHY,
     'date': '2026-12-04', 'scope': 'pilot', 'findings_acknowledged': True},
    {'reviewer_name': 'A. Reviewer', 'reviewer_affiliation': 'OYDP engineering', 'geography': PILOT_GEOGRAPHY,
     'date': '2026-12-04', 'scope': 'pilot', 'findings_acknowledged': True},
    {'reviewer_name': 'A. Reviewer', 'reviewer_affiliation': 'Example Assurance LLP', 'geography': 'Hyderabad',
     'date': '2026-12-04', 'scope': 'pilot', 'findings_acknowledged': True},
    {'reviewer_name': 'A. Reviewer', 'reviewer_affiliation': 'Example Assurance LLP', 'geography': 'Bengaluru Rural',
     'date': '2026-12-04', 'scope': 'pilot', 'findings_acknowledged': True},
])
def test_self_review_and_other_geographies_are_rejected(record):
    decision = assess_pilot_review(record)
    assert decision['status'] == 'REJECTED'
    assert decision['closes_g_review'] is False
    assert pilot_real_records_allowed() is False


def test_complete_review_still_forbids_real_records():
    decision = assess_pilot_review(_complete_review())
    assert decision['status'] == 'STRUCTURALLY_COMPLETE'
    assert decision['geography_gate'] == 'Bengaluru Urban'
    assert decision['real_records_authorized'] is False
    assert decision['closes_g_review'] is False
    assert pilot_real_records_allowed() is False


def test_gate_scripts_exit_blocked():
    env = os.environ.copy()
    env['PYTHONPATH'] = 'apps/api' + os.pathsep + '.'
    env['OIDC_ISSUER'] = 'http://127.0.0.1:9/realms/oydp'
    env['OIDC_JWKS_URL'] = 'http://127.0.0.1:9/protocol/openid-connect/certs'
    env.pop('OYDP_IDP_REVOCATION_OBSERVED', None)
    env.pop('OYDP_LIVE_ACCESS_TOKEN_PATH', None)
    for script in (
        'scripts/phase2_live_idp_gate.py',
        'scripts/phase2_scanner_gate.py',
        'scripts/phase2_review_gate.py',
    ):
        completed = subprocess.run(
            [sys.executable, script], cwd=ROOT, env=env, capture_output=True, text=True, timeout=20)
        assert completed.returncode == 2, completed.stdout + completed.stderr
        assert 'BLOCKED' in completed.stdout
        for line in completed.stdout.splitlines():
            if line.startswith('closes_') or line.startswith('real_records_authorized='):
                assert line.endswith('false'), line
