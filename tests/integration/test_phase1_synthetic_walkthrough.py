"""Full synthetic apartment walkthrough against disposable PostgreSQL.

Collected after test_database.py so that module can observe the first migrate.
"""
import json
import os

import pytest

from scripts.phase1_synthetic_walkthrough import CEILING_NAME, JURISDICTION, run_walkthrough

DSN = os.getenv('TEST_DATABASE_URL')
pytestmark = pytest.mark.skipif(not DSN, reason='TEST_DATABASE_URL is required for real PostgreSQL tests')
PASSWORD = 'synthetic-test-only-password-32-chars'


def test_bengaluru_urban_apartment_walkthrough():
    evidence = run_walkthrough(DSN, PASSWORD, allow=True)
    raw = json.dumps(evidence)
    assert evidence['result'] == 'passed'
    assert evidence['migration_ceiling'] == CEILING_NAME
    assert all(not name.startswith(('024_', '025_')) for name in evidence['migrations_on_disk'])
    assert evidence['database_name']
    assert '://' not in evidence['database_name']
    assert 'eyJ' not in raw and 'access_token' not in raw
    assert '%PDF' not in raw
    names = [step['name'] for step in evidence['steps']]
    for required in (
        'dev_oidc_sign_in',
        'create_property',
        'record_unverified_claim',
        'grant_read_access',
        'reader_diligence_reply',
        'upload_quarantine',
        'owner_download_blocked',
        'permitted_export',
        'revoke_read_access',
        'reader_denied_after_revoke',
        'cross_tenant_denial',
        'outsider_membership_denial',
    ):
        assert required in names
    assert all(step['ok'] for step in evidence['steps'])
    exported = next(step for step in evidence['steps'] if step['name'] == 'permitted_export')
    assert exported['title_verified'] is False
    assert exported['claim_status'] == 'unverified'
    assert exported['document_scan_state'] == 'quarantined'
    created = next(step for step in evidence['steps'] if step['name'] == 'create_property')
    assert created['jurisdiction'] == JURISDICTION
    assert len(evidence['script_sha256']) == 64
