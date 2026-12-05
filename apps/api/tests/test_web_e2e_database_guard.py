"""The browser harness truncates public tables. Keep that off other CI databases."""
import pytest

from scripts.run_web_e2e import require_disposable_database


def test_requires_explicit_opt_in(monkeypatch):
    monkeypatch.delenv('OYDP_WEB_E2E_ALLOW', raising=False)
    monkeypatch.setenv('TEST_DATABASE_URL', 'postgresql://postgres@127.0.0.1:5432/oydp_web_e2e')
    with pytest.raises(SystemExit, match='OYDP_WEB_E2E_ALLOW'):
        require_disposable_database()


@pytest.mark.parametrize('database', [
    'oydp_security_test',
    'oydp_test',
    'oydp',
    'oydp_demo',
    'postgres',
])
def test_refuses_shared_and_other_ci_databases(monkeypatch, database):
    monkeypatch.setenv('OYDP_WEB_E2E_ALLOW', 'yes')
    monkeypatch.setenv('TEST_DATABASE_URL', f'postgresql://postgres@127.0.0.1:5432/{database}')
    with pytest.raises(SystemExit, match='oydp_web_e2e'):
        require_disposable_database()


def test_refuses_security_database_hidden_in_query(monkeypatch):
    monkeypatch.setenv('OYDP_WEB_E2E_ALLOW', 'yes')
    monkeypatch.setenv(
        'TEST_DATABASE_URL',
        'postgresql://postgres@127.0.0.1:5432/oydp_web_e2e?dbname=oydp_security_test',
    )
    with pytest.raises(SystemExit, match='oydp_web_e2e'):
        require_disposable_database()


def test_accepts_dedicated_e2e_database(monkeypatch):
    monkeypatch.setenv('OYDP_WEB_E2E_ALLOW', 'yes')
    dsn = 'postgresql://postgres@127.0.0.1:5432/oydp_web_e2e?sslmode=disable'
    monkeypatch.setenv('TEST_DATABASE_URL', dsn)
    assert require_disposable_database() == dsn
