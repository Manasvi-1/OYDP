"""Unit tests for portable PG helper classification (no live server required)."""
from pathlib import Path
from unittest.mock import patch

import pytest

from scripts import portable_pg as pp


def test_paths_match_normalizes_separators_and_case():
    left = Path('C:/Users/Example/AppData/Local/Temp/oydp-pg/data')
    right = Path(r'c:\Users\Example\AppData\Local\Temp\oydp-pg\data')
    assert pp.paths_match(left, right)


def test_ensure_test_database_rejects_non_isolated_names():
    with pytest.raises(pp.PortablePgError, match='non-isolated'):
        pp.ensure_test_database('postgres', reset=False)
    with pytest.raises(pp.PortablePgError, match='unsafe'):
        pp.ensure_test_database('oydp_test;drop', reset=False)


def test_classify_healthy_when_probe_matches_data_dir(tmp_path, monkeypatch):
    data = tmp_path / 'data'
    data.mkdir()
    bin_dir = tmp_path / 'pgsql' / 'bin'
    bin_dir.mkdir(parents=True)
    monkeypatch.setattr(pp, 'PG_BIN', bin_dir)
    monkeypatch.setattr(pp, 'PG_DATA', data)
    monkeypatch.setattr(pp, 'PORT', 55432)

    probe = pp.ProbeResult(ok=True, data_directory=str(data.resolve()), port=55432)
    with patch.object(pp, 'probe_owner', return_value=probe):
        state, detail = pp.classify_state()
    assert state == 'healthy'
    assert '55432' in detail


def test_classify_conflict_when_foreign_data_directory(tmp_path, monkeypatch):
    data = tmp_path / 'data'
    data.mkdir()
    bin_dir = tmp_path / 'pgsql' / 'bin'
    bin_dir.mkdir(parents=True)
    monkeypatch.setattr(pp, 'PG_BIN', bin_dir)
    monkeypatch.setattr(pp, 'PG_DATA', data)
    monkeypatch.setattr(pp, 'PORT', 55432)

    foreign = pp.ProbeResult(ok=True, data_directory='C:/other/pg/data', port=55432)
    with (
        patch.object(pp, 'probe_owner', return_value=foreign),
        patch.object(pp, 'is_healthy_portable', return_value=False),
        patch.object(pp, 'tcp_accepts', return_value=True),
        patch.object(pp, 'pg_ctl_status', return_value='pg_ctl: no server running'),
        patch.object(pp, 'listener_pid', return_value=4242),
        patch.object(pp, 'process_image', return_value='C:/other/postgres.exe'),
    ):
        state, detail = pp.classify_state()
    assert state == 'conflict'
    assert 'not killing' in detail


def test_start_portable_reuses_healthy_without_pg_ctl(monkeypatch):
    calls: list[list[str]] = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        raise AssertionError('pg_ctl must not be invoked when already healthy')

    with (
        patch.object(pp, 'classify_state', return_value=('healthy', 'already up')),
        patch.object(pp, 'run_bounded', side_effect=fake_run),
    ):
        pp.start_portable(ready_timeout=5, pg_ctl_timeout=5)
    assert calls == []


def test_start_portable_raises_on_conflict_without_kill(monkeypatch):
    with (
        patch.object(pp, 'classify_state', return_value=('conflict', 'foreign listener; not killing it')),
        pytest.raises(pp.PortConflictError, match='not killing'),
    ):
        pp.start_portable()


def test_start_portable_avoids_capture_output_pipes(tmp_path, monkeypatch):
    """Regression: Windows pipe inheritance hung communicate() after pg_ctl exited."""
    data = tmp_path / 'data'
    data.mkdir()
    bin_dir = tmp_path / 'pgsql' / 'bin'
    bin_dir.mkdir(parents=True)
    (bin_dir / 'pg_ctl.exe').write_text('', encoding='utf-8')
    monkeypatch.setattr(pp, 'PG_ROOT', tmp_path)
    monkeypatch.setattr(pp, 'PG_BIN', bin_dir)
    monkeypatch.setattr(pp, 'PG_DATA', data)
    monkeypatch.setattr(pp, 'LOG_PATH', tmp_path / 'pg.log')
    monkeypatch.setattr(pp, 'PORT', 55432)

    seen: dict = {}

    def fake_run(cmd, **kwargs):
        seen['kwargs'] = kwargs
        seen['cmd'] = cmd
        return type('R', (), {'returncode': 0, 'stdout': '', 'stderr': ''})()

    with (
        patch.object(pp, 'classify_state', side_effect=[('down', 'down'), ('healthy', 'up')]),
        patch.object(pp, 'is_healthy_portable', side_effect=[False, True]),
        patch.object(pp, 'run_bounded', side_effect=fake_run),
    ):
        pp.start_portable(ready_timeout=5, pg_ctl_timeout=5)

    assert seen['kwargs'].get('capture_output') is False
    assert seen['kwargs'].get('stdout_path') is not None
    assert seen['kwargs'].get('stderr_path') is not None
    assert '-W' in seen['cmd']
