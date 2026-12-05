"""Start portable PG if needed and run active integration suite. Not for commit.

Idempotent: reuses a healthy portable instance on 55432. Never touches Windows PG on 5432.
Never kills foreign port holders. All subprocess/connect waits are bounded.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT / 'apps' / 'api'), str(ROOT)]

from scripts.portable_pg import (  # noqa: E402
    DEFAULT_TEST_DB,
    PortConflictError,
    PortablePgError,
    classify_state,
    ensure_test_database,
    readiness_sql,
    start_portable,
)


def parse_args(argv: list[str] | None = None) -> tuple[argparse.Namespace, list[str]]:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        '--db',
        default=os.environ.get('OYDP_TEST_DB', DEFAULT_TEST_DB),
        help=f'test database name (default {DEFAULT_TEST_DB})',
    )
    parser.add_argument(
        '--reset-db',
        action='store_true',
        help='DROP/CREATE the isolated oydp_*_test database before pytest',
    )
    parser.add_argument(
        '--check-only',
        action='store_true',
        help='ensure portable PG is up and print readiness; skip pytest',
    )
    parser.add_argument(
        '--ready-timeout',
        type=float,
        default=45.0,
        help='seconds to wait for SQL readiness after start (default 45)',
    )
    args, remainder = parser.parse_known_args(argv)
    if remainder and remainder[0] == '--':
        remainder = remainder[1:]
    return args, remainder


def main(argv: list[str] | None = None) -> int:
    args, pytest_args = parse_args(argv)
    try:
        start_portable(ready_timeout=args.ready_timeout)
        state, detail = classify_state()
        print(f'STATE {state}: {detail}')
        if state != 'healthy':
            raise PortablePgError(f'expected healthy after ensure, got {state}: {detail}')
        dsn = ensure_test_database(args.db, reset=args.reset_db)
        db_name, port = readiness_sql(dsn)
        print(f'READY db={db_name} port={port} dsn_host=127.0.0.1')
    except PortConflictError as exc:
        print(f'PORT_CONFLICT {exc}', file=sys.stderr)
        return 3
    except PortablePgError as exc:
        print(f'PG_ERROR {exc}', file=sys.stderr)
        return 2

    if args.check_only:
        return 0

    os.environ['TEST_DATABASE_URL'] = dsn
    import pytest

    if not pytest_args:
        pytest_args = ['-q', 'apps/api/tests', 'tests/integration', '--tb=line']
    return int(pytest.main(pytest_args))


if __name__ == '__main__':
    raise SystemExit(main())
