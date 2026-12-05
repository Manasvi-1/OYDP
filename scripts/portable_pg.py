"""Idempotent helpers for the disposable OYDP portable PostgreSQL on loopback 55432.

Does not touch the Windows PostgreSQL service on 5432. Never kills foreign processes.
Not a production provisioner — local/test tooling only.
"""
from __future__ import annotations

import os
import re
import socket
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

PORT = 55432
DEFAULT_TEST_DB = 'oydp_security_test'
PG_ROOT = Path(os.environ.get('LOCALAPPDATA', '')) / 'Temp' / 'oydp-pg'
PG_BIN = PG_ROOT / 'pgsql' / 'bin'
PG_DATA = PG_ROOT / 'data'
LOG_PATH = PG_ROOT / 'pg.log'
OWNER_DSN = f'postgresql://postgres@127.0.0.1:{PORT}/postgres'

State = Literal['healthy', 'down', 'conflict', 'ambiguous']


class PortablePgError(RuntimeError):
    """Base error for portable PG workflow failures."""


class PortConflictError(PortablePgError):
    """Port is occupied by a process that is not the expected portable instance."""


@dataclass(frozen=True)
class ProbeResult:
    ok: bool
    data_directory: str | None = None
    port: int | None = None
    error: str | None = None


def expected_data_dir() -> Path:
    return PG_DATA.resolve()


def normalize_path(value: str | Path) -> str:
    return str(Path(value).resolve()).replace('\\', '/').lower()


def paths_match(left: str | Path, right: str | Path) -> bool:
    return normalize_path(left) == normalize_path(right)


def tcp_accepts(host: str = '127.0.0.1', port: int = PORT, timeout: float = 1.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def probe_owner(connect_timeout: float = 2.0) -> ProbeResult:
    try:
        import psycopg
    except ImportError as exc:
        return ProbeResult(ok=False, error=f'psycopg unavailable: {exc}')
    try:
        with psycopg.connect(OWNER_DSN, connect_timeout=connect_timeout) as conn:
            row = conn.execute(
                "SELECT current_setting('data_directory'), inet_server_port()"
            ).fetchone()
            return ProbeResult(ok=True, data_directory=str(row[0]), port=int(row[1]))
    except Exception as exc:  # noqa: BLE001 — diagnostics must surface any connect failure
        return ProbeResult(ok=False, error=str(exc).splitlines()[0][:240])


def is_healthy_portable(connect_timeout: float = 2.0) -> bool:
    probe = probe_owner(connect_timeout=connect_timeout)
    if not probe.ok or probe.data_directory is None or probe.port != PORT:
        return False
    return paths_match(probe.data_directory, expected_data_dir())


def run_bounded(
    cmd: list[str],
    *,
    timeout: float,
    check: bool = False,
    capture_output: bool = True,
    stdout_path: Path | None = None,
    stderr_path: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run a command with a hard timeout.

    On Windows, never use capture_output=True for ``pg_ctl start``: the spawned
    postgres/cmd children inherit the pipes and ``communicate()`` waits forever
    for EOF even after pg_ctl itself has exited.
    """
    stdout = None
    stderr = None
    out_file = None
    err_file = None
    try:
        if stdout_path is not None:
            out_file = open(stdout_path, 'w', encoding='utf-8', errors='replace')
            stdout = out_file
        if stderr_path is not None:
            err_file = open(stderr_path, 'w', encoding='utf-8', errors='replace')
            stderr = err_file
        try:
            return subprocess.run(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=stdout if stdout is not None else (subprocess.PIPE if capture_output else subprocess.DEVNULL),
                stderr=stderr if stderr is not None else (subprocess.PIPE if capture_output else subprocess.DEVNULL),
                text=True,
                timeout=timeout,
                check=check,
            )
        except subprocess.TimeoutExpired as exc:
            raise PortablePgError(
                f'command timed out after {timeout}s: {" ".join(cmd)}; '
                f'stdout={(exc.stdout or "")[-400]!r} stderr={(exc.stderr or "")[-400]!r}'
            ) from exc
    finally:
        if out_file is not None:
            out_file.close()
        if err_file is not None:
            err_file.close()


def pg_ctl_status(timeout: float = 10.0) -> str:
    pg_ctl = PG_BIN / 'pg_ctl.exe'
    if not pg_ctl.exists():
        return f'PG_BIN_MISSING {pg_ctl}'
    result = run_bounded(
        [str(pg_ctl), 'status', '-D', str(PG_DATA)],
        timeout=timeout,
    )
    text = ((result.stdout or '') + (result.stderr or '')).strip()
    return text or f'pg_ctl status exit={result.returncode}'


def listener_pid(port: int = PORT, timeout: float = 8.0) -> int | None:
    """Best-effort owning PID for a TCP listen socket on Windows. None if unknown/down."""
    ps = [
        'powershell',
        '-NoProfile',
        '-Command',
        (
            f'$c = Get-NetTCPConnection -LocalPort {port} -State Listen '
            f'-ErrorAction SilentlyContinue | Select-Object -First 1; '
            f'if ($c) {{ $c.OwningProcess }}'
        ),
    ]
    try:
        result = run_bounded(ps, timeout=timeout)
    except PortablePgError:
        return None
    text = (result.stdout or '').strip()
    if not text.isdigit():
        return None
    return int(text)


def process_image(pid: int, timeout: float = 8.0) -> str | None:
    ps = [
        'powershell',
        '-NoProfile',
        '-Command',
        (
            f'(Get-Process -Id {pid} -ErrorAction SilentlyContinue).Path'
        ),
    ]
    try:
        result = run_bounded(ps, timeout=timeout)
    except PortablePgError:
        return None
    text = (result.stdout or '').strip()
    return text or None


def classify_state(connect_timeout: float = 2.0) -> tuple[State, str]:
    """Return (state, human diagnostic). Never mutates processes."""
    if not PG_BIN.exists():
        return 'down', f'portable binaries missing: {PG_BIN}'
    if not PG_DATA.exists():
        return 'down', f'portable data dir missing: {PG_DATA}'

    if is_healthy_portable(connect_timeout=connect_timeout):
        return 'healthy', f'portable PG accepting connections on {PORT} data={expected_data_dir()}'

    listening = tcp_accepts(timeout=connect_timeout)
    status = pg_ctl_status()
    pid = listener_pid() if listening else None
    image = process_image(pid) if pid else None
    probe = probe_owner(connect_timeout=connect_timeout)

    if listening and probe.ok and probe.data_directory and not paths_match(probe.data_directory, expected_data_dir()):
        return (
            'conflict',
            f'port {PORT} answers PostgreSQL but data_directory={probe.data_directory!r} '
            f'!= expected {expected_data_dir()}; pid={pid} image={image}; not killing it',
        )

    if listening and not probe.ok:
        expected_bin = normalize_path(PG_BIN / 'postgres.exe')
        if image and expected_bin not in normalize_path(image):
            return (
                'conflict',
                f'port {PORT} is listening (pid={pid} image={image}) but is not the '
                f'portable postgres binary and does not accept owner DSN ({probe.error}); '
                f'not killing it',
            )
        return (
            'ambiguous',
            f'port {PORT} is listening (pid={pid} image={image}) but owner DSN failed '
            f'({probe.error}); pg_ctl status: {status}',
        )

    if 'server is running' in status.lower() and not listening:
        return (
            'ambiguous',
            f'pg_ctl reports running but port {PORT} is closed; status={status}',
        )

    if listening and 'no server running' in status.lower():
        return (
            'conflict',
            f'port {PORT} listening (pid={pid} image={image}) while portable data dir '
            f'reports no server; not killing the listener',
        )

    return 'down', f'portable PG down; pg_ctl status: {status}'


def log_tail(lines: int = 40) -> str:
    path = LOG_PATH if LOG_PATH.exists() else PG_ROOT / 'server-55432.log'
    if not path.exists():
        return f'(no log at {path})'
    try:
        content = path.read_text(encoding='utf-8', errors='replace').splitlines()
    except OSError as exc:
        return f'(could not read {path}: {exc})'
    return '\n'.join(content[-lines:])


def start_portable(*, ready_timeout: float = 45.0, pg_ctl_timeout: float = 20.0) -> None:
    """Start portable PG if needed. Reuses a healthy instance. Never kills conflicts."""
    state, detail = classify_state()
    if state == 'healthy':
        print(f'PG_ALREADY_UP {detail}')
        return
    if state == 'conflict':
        raise PortConflictError(detail)
    if state == 'ambiguous':
        raise PortablePgError(
            f'ambiguous portable PG state before start: {detail}\n--- log ---\n{log_tail()}'
        )

    pg_ctl = PG_BIN / 'pg_ctl.exe'
    if not pg_ctl.exists():
        raise PortablePgError(f'PG_BIN_MISSING {pg_ctl}')

    # -W: do not wait inside pg_ctl. Redirect stdio to files (not pipes): on Windows,
    # capture_output pipes are inherited by postgres and hang communicate() forever.
    cmd = [
        str(pg_ctl),
        '-D',
        str(PG_DATA),
        '-l',
        str(LOG_PATH),
        '-o',
        f'-p {PORT}',
        '-W',
        'start',
    ]
    ctl_out = PG_ROOT / 'pg_ctl_start.out'
    ctl_err = PG_ROOT / 'pg_ctl_start.err'
    print('STARTING', ' '.join(cmd))
    result = run_bounded(
        cmd,
        timeout=pg_ctl_timeout,
        capture_output=False,
        stdout_path=ctl_out,
        stderr_path=ctl_err,
    )
    combined = ''
    for path in (ctl_out, ctl_err):
        try:
            combined += path.read_text(encoding='utf-8', errors='replace')
        except OSError:
            pass
    combined = combined.strip()
    print(f'pg_ctl_exit={result.returncode} output={combined[:500]!r}')

    if result.returncode != 0:
        # Race: another runner may have brought it up; or stale "another server" message.
        if is_healthy_portable():
            print('PG_UP_AFTER_RACE')
            return
        state, detail = classify_state()
        if state == 'healthy':
            print('PG_UP_AFTER_CLASSIFY')
            return
        if state == 'conflict':
            raise PortConflictError(detail)
        raise PortablePgError(
            f'pg_ctl start failed (exit={result.returncode}): {combined or detail}\n'
            f'--- log ---\n{log_tail()}'
        )

    deadline = time.monotonic() + ready_timeout
    attempt = 0
    while time.monotonic() < deadline:
        attempt += 1
        if is_healthy_portable(connect_timeout=2.0):
            print(f'PG_UP attempts={attempt}')
            return
        time.sleep(0.5)

    state, detail = classify_state()
    raise PortablePgError(
        f'portable PG did not become healthy within {ready_timeout}s '
        f'(attempts={attempt}): {detail}\n--- log ---\n{log_tail()}'
    )


def ensure_test_database(db_name: str = DEFAULT_TEST_DB, *, reset: bool = False) -> str:
    """Create test DB if missing. DROP/CREATE only when reset=True (explicit disposable reset)."""
    if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', db_name):
        raise PortablePgError(f'refusing unsafe database name: {db_name!r}')
    if not db_name.startswith('oydp_') or not db_name.endswith('_test'):
        raise PortablePgError(
            f'refusing to manage non-isolated test DB name {db_name!r}; '
            f'expected oydp_*_test'
        )
    import psycopg

    with psycopg.connect(OWNER_DSN, autocommit=True, connect_timeout=5) as conn:
        exists = conn.execute(
            'SELECT 1 FROM pg_database WHERE datname=%s', (db_name,)
        ).fetchone()
        if exists and reset:
            conn.execute(f'DROP DATABASE {db_name} WITH (FORCE)')
            exists = None
        if not exists:
            conn.execute(f'CREATE DATABASE {db_name}')
            print(f'DB_CREATED {db_name}')
        else:
            print(f'DB_REUSED {db_name}')
    return f'postgresql://postgres@127.0.0.1:{PORT}/{db_name}'


def readiness_sql(dsn: str, connect_timeout: float = 5.0) -> tuple[str, int]:
    import psycopg

    with psycopg.connect(dsn, connect_timeout=connect_timeout) as conn:
        row = conn.execute('SELECT current_database(), inet_server_port()').fetchone()
        return str(row[0]), int(row[1])
