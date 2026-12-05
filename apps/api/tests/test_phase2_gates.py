"""Phase 2 identity, privacy, and review predicates. No live provider is enrolled."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.phase2_gates import (
    PILOT_GEOGRAPHY, assess_bengaluru_sources, assess_exit_c, assess_live_idp,
    assess_pilot_review, counsel_signed, deletion_allowed, deletion_implemented,
    load_idp_evidence, manifest_path_allowed, owner_assignments, pilot_real_records_allowed,
    rate_limit_ops_status, retention_counsel_status,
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


def test_revocation_alone_stays_partial_and_blocked():
    decision = assess_live_idp(
        issuer='http://127.0.0.1:8080/realms/oydp', kid='realm-key-1',
        discovery_ok=True, claims_ok=True, revocation_observed=True)
    assert decision['evidence_class'] == 'partial_live_evidence'
    assert decision['live_idp'] == 'BLOCKED'
    assert decision['named_person'] == 'UNASSIGNED'
    assert decision['closes_sf_006'] is False
    assert decision['dimensions']['signing_key_rotation'] == 'BLOCKED'
    assert decision['dimensions']['stale_session_rejection'] == 'BLOCKED'


def test_full_operator_inputs_still_do_not_close_sf_006_or_assign_an_owner():
    decision = assess_live_idp(
        issuer='http://127.0.0.1:8080/realms/oydp', kid='realm-key-1',
        discovery_ok=True, claims_ok=True, revocation_observed=True,
        enrollment_observed=True, key_rotation_observed=True, stale_session_rejected=True)
    assert decision['live_idp'] == 'OPERATOR_ATTESTED'
    assert decision['evidence_class'] == 'operator_attested'
    assert decision['named_person'] == 'UNASSIGNED'
    assert decision['closes_sf_006'] is False
    assert pilot_real_records_allowed() is False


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
    assert decision['named_person'] == 'UNASSIGNED'
    assert decision['source_rights'] == 'BLOCKED'
    assert decision['jurisdiction_polygons'] == 'BLOCKED'
    assert decision['real_records_authorized'] is False
    assert decision['closes_g_review'] is False
    assert pilot_real_records_allowed() is False


def test_self_manifest_is_not_idp_evidence():
    evidence = load_idp_evidence({
        'named_owner': 'repository owner',
        'owner_affiliation': 'OYDP engineering',
        'enrollment_observed': True,
        'revocation_observed': True,
        'key_rotation_observed': True,
        'stale_session_rejected': True,
    })
    assert evidence['accepted'] is False
    assert evidence['revocation_observed'] is False
    assert evidence['named_owner'] == 'UNASSIGNED'


def test_outside_manifest_does_not_assign_the_gate_owner(tmp_path):
    path = tmp_path / 'idp-evidence.json'
    path.write_text(
        '{"named_owner":"A. Operator","owner_affiliation":"Example IdP Ops",'
        '"enrollment_observed":true,"revocation_observed":true,'
        '"key_rotation_observed":true,"stale_session_rejected":true}',
        encoding='utf-8',
    )
    assert manifest_path_allowed(path, ROOT) is True
    assert manifest_path_allowed(ROOT / 'docs' / 'engineering' / 'KNOWN_GAPS.md', ROOT) is False
    evidence = load_idp_evidence({
        'named_owner': 'A. Operator',
        'owner_affiliation': 'Example IdP Ops',
        'enrollment_observed': True,
        'revocation_observed': True,
        'key_rotation_observed': True,
        'stale_session_rejected': True,
    })
    assert evidence['accepted'] is True
    decision = assess_live_idp(
        issuer='http://127.0.0.1:8080/realms/oydp', kid='realm-key-1',
        discovery_ok=True, claims_ok=True,
        revocation_observed=evidence['revocation_observed'],
        enrollment_observed=evidence['enrollment_observed'],
        key_rotation_observed=evidence['key_rotation_observed'],
        stale_session_rejected=evidence['stale_session_rejected'],
    )
    assert decision['named_person'] == 'UNASSIGNED'
    assert decision['closes_sf_006'] is False


def test_owner_table_exit_c_and_register_stay_blocked():
    rows = owner_assignments()
    assert [row['id'] for row in rows] == [
        'idp-mfa', 'scanner', 'retention-counsel', 'rate-limit-ops', 'bengaluru-urban-review',
    ]
    for row in rows:
        assert row['named_person'] == 'UNASSIGNED'
        assert row['status'] == 'BLOCKED'
        assert row['harness'] == 'READY'
    exit_c = assess_exit_c()
    assert exit_c['status'] == 'BLOCKED'
    assert exit_c['named_reviewers'] == 'UNASSIGNED'
    assert exit_c['pilot_real_records_allowed'] is False
    assert len(exit_c['blockers']) == 6
    assert counsel_signed() is False
    privacy = retention_counsel_status()
    assert privacy['status'] == 'BLOCKED'
    assert privacy['counsel_signed'] is False
    sources = assess_bengaluru_sources()
    assert sources['source_rights'] == 'BLOCKED'
    assert sources['jurisdiction_polygons'] == 'BLOCKED'
    assert sources['status'] == 'BLOCKED'
    ops = rate_limit_ops_status()
    assert ops['process_local_harness'] == 'READY'
    assert ops['shared_limiter'] == 'BLOCKED'
    assert ops['monitoring'] == 'BLOCKED'
    assert ops['named_person'] == 'UNASSIGNED'
    assert ops['status'] == 'BLOCKED'
    register = (ROOT / 'docs' / 'engineering' / 'phases' / 'phase2' / 'PHASE2_GATE_REGISTER.md').read_text(encoding='utf-8')
    for token in (
        'idp-mfa', 'scanner', 'retention-counsel', 'rate-limit-ops', 'bengaluru-urban-review', 'UNASSIGNED', 'Exit C',
    ):
        assert token in register
    assert 'pilot_real_records_allowed()' in register
    assert register.count('| BLOCKED |') >= 5


def test_gate_scripts_exit_blocked():
    env = os.environ.copy()
    env['PYTHONPATH'] = 'apps/api' + os.pathsep + '.'
    env['OIDC_ISSUER'] = 'http://127.0.0.1:9/realms/oydp'
    env['OIDC_JWKS_URL'] = 'http://127.0.0.1:9/protocol/openid-connect/certs'
    env['OYDP_IDP_REVOCATION_OBSERVED'] = '1'
    env['OYDP_PHASE2_IDP_EVIDENCE'] = str(ROOT / 'docs' / 'engineering' / 'phases' / 'phase2' / 'PHASE2_GATE_REGISTER.md')
    env.pop('OYDP_LIVE_ACCESS_TOKEN_PATH', None)
    for script in (
        'scripts/phase2_live_idp_gate.py',
        'scripts/phase2_scanner_gate.py',
        'scripts/phase2_review_gate.py',
        'scripts/phase2_retention_gate.py',
        'scripts/phase2_rate_limit_gate.py',
    ):
        completed = subprocess.run(
            [sys.executable, script], cwd=ROOT, env=env, capture_output=True, text=True, timeout=30)
        assert completed.returncode == 2, completed.stdout + completed.stderr
        assert 'BLOCKED' in completed.stdout
        assert 'UNASSIGNED' in completed.stdout
        for line in completed.stdout.splitlines():
            if line.startswith(('closes_', 'real_records_authorized=', 'pilot_real_records_allowed=')):
                assert line.endswith('false'), line
            if script.endswith('phase2_live_idp_gate.py') and line.startswith('revocation_env_ignored='):
                assert line.endswith('true'), line
            if script.endswith('phase2_live_idp_gate.py') and line.startswith('idp_manifest='):
                assert line.endswith('rejected'), line
            if line.startswith('status='):
                assert line.endswith('BLOCKED'), line
