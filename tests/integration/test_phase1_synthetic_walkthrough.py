"""Run the synthetic Phase 1 journey against the reviewed active schema."""
import os

import pytest

from scripts.phase1_synthetic_walkthrough import CEILING_NAME, run_walkthrough

DSN = os.getenv('TEST_DATABASE_URL')
pytestmark = pytest.mark.skipif(not DSN, reason='TEST_DATABASE_URL is required for real PostgreSQL tests')
PASSWORD = 'synthetic-test-only-password-32-chars'


def test_bengaluru_urban_apartment_walkthrough():
    evidence = run_walkthrough(DSN, PASSWORD, allow=True)
    assert evidence['migration_ceiling'] == CEILING_NAME
    steps = {step['name']: step for step in evidence['steps']}
    assert len(steps) == 26
    assert steps['correction_denied_without_mfa']['status'] == 403
    assert steps['export_denied_without_mfa']['status'] == 403
    assert steps['scan_denied_without_mfa']['status'] == 403
    assert all(step['ok'] for step in steps.values())
    assert steps['cross_tenant_denial']['status'] == 404
    assert steps['reader_denied_after_revoke']['status'] == 404
    assert steps['unauthenticated_denial']['status'] == 401
    assert steps['permitted_export']['title_verified'] is False
