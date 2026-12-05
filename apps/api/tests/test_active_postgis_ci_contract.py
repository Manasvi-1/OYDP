"""Static contract for the active PostGIS 16 CI lane. No database required."""
from pathlib import Path

import pytest

from scripts.active_postgis_ci import (
    REFERENCE_MIGRATIONS,
    assert_disposable_database_name,
    file_checksums,
    migration_directory,
)
from scripts.migrate import ROOT


REPO = Path(__file__).resolve().parents[3]


def test_migration_directory_is_active_infra_db():
    assert migration_directory() == ROOT.resolve()
    assert migration_directory() != REFERENCE_MIGRATIONS.resolve()
    assert migration_directory() == (REPO / 'infra' / 'db').resolve()


def test_checksums_cover_active_sql_only():
    digests = file_checksums()
    names = sorted(p.name for p in (REPO / 'infra' / 'db').glob('[0-9][0-9][0-9]_*.sql'))
    assert list(digests) == names
    assert names[0] == '001_property_identity.sql'
    assert names[-1] == '025_collaboration_invitations_evidence_requests.sql'
    assert all(len(value) == 64 for value in digests.values())
    with pytest.raises(ValueError, match='reference'):
        file_checksums(REPO / 'migrations')


@pytest.mark.parametrize('name', ['oydp_postgis_proof', 'oydp_security_test', 'oydp_ci_lane'])
def test_disposable_database_names_allowed(name):
    assert assert_disposable_database_name(name) == name


@pytest.mark.parametrize('name', ['', 'postgres', 'template1', 'oydp', 'production', 'OYDP_SECURITY_TEST', 'oydp-test'])
def test_disposable_database_names_rejected(name):
    with pytest.raises(ValueError, match='non-disposable'):
        assert_disposable_database_name(name)


def test_active_workflow_uses_postgis_16_and_rejects_skips():
    workflow = (REPO / '.github' / 'workflows' / 'database-security.yml').read_text(encoding='utf-8')
    assert 'image: postgis/postgis:16-3.4' in workflow
    assert 'image: postgres:16' not in workflow
    assert 'python scripts/active_postgis_ci.py' in workflow
    assert 'python scripts/check_test_report.py test-results/database.xml' in workflow
    assert 'RUNTIME_DATABASE_PASSWORD' in workflow
    executable = [line.strip() for line in workflow.splitlines() if line.strip() and not line.lstrip().startswith('#')]
    pytest_lines = [line for line in executable if 'pytest' in line]
    assert pytest_lines == ['run: python -m pytest -q apps/api/tests tests/integration --junitxml=test-results/database.xml']
    assert not any('oydp_runtime' in line or 'tests/test_foundation.py' in line for line in executable)


def test_reference_workflow_stays_on_its_own_postgis_lane():
    workflow = (REPO / '.github' / 'workflows' / 'checks.yml').read_text(encoding='utf-8')
    assert 'image: postgis/postgis:17-3.5' in workflow
    assert 'oydp_runtime' in workflow
    assert 'tests/test_api.py tests/test_database.py tests/test_foundation.py' in workflow
    assert 'apps/api/tests' not in workflow
    assert 'scripts/active_postgis_ci.py' not in workflow
    assert 'image: postgis/postgis:16-3.4' not in workflow


def test_lane_script_does_not_bootstrap_the_reference_tree():
    source = (REPO / 'scripts' / 'active_postgis_ci.py').read_text(encoding='utf-8')
    assert 'bootstrap_db' not in source
    assert 'CREATE ROLE oydp_runtime' not in source
    assert 'provision_runtime' in source
    assert "user='oydp_app'" in source
