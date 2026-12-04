"""Active PostGIS 16 lane for apps/api + infra/db.

Proves migrations, checksum replay, and oydp_app tenant read/write denial on a
disposable database. Does not apply root migrations/ or use oydp_runtime.
Leaves TEST_DATABASE_URL unmigrated so pytest can apply infra/db itself.
"""
from __future__ import annotations

import hashlib
import os
import re
import sys
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from scripts.migrate import REFERENCE_MIGRATIONS, ROOT, migrate, provision_runtime

SAFE_NAME = re.compile(r'[a-z][a-z0-9_]{0,62}')
DISPOSABLE_NAME = re.compile(r'(test|proof|ci|disposable)')
RESERVED_NAMES = frozenset({'postgres', 'template0', 'template1', 'oydp'})


def migration_directory() -> Path:
    active = ROOT.resolve()
    if active == REFERENCE_MIGRATIONS.resolve():
        raise ValueError('Active PostGIS lane must not apply the reference migrations tree')
    return active


def assert_disposable_database_name(name: str) -> str:
    cleaned = (name or '').strip()
    if cleaned.lower() in RESERVED_NAMES or not SAFE_NAME.fullmatch(cleaned) or not DISPOSABLE_NAME.search(cleaned):
        raise ValueError('Refusing non-disposable database name')
    return cleaned


def file_checksums(directory: Path | None = None) -> dict[str, str]:
    directory = migration_directory() if directory is None else Path(directory).resolve()
    if directory == REFERENCE_MIGRATIONS.resolve():
        raise ValueError('Active PostGIS lane must not checksum the reference migrations tree')
    files = sorted(directory.glob('[0-9][0-9][0-9]_*.sql'))
    if not files:
        raise ValueError('No infra/db migrations found')
    digests: dict[str, str] = {}
    for path in files:
        content = path.read_text(encoding='utf-8')
        digests[path.name] = hashlib.sha256(content.encode()).hexdigest()
    return digests


def database_name(dsn: str) -> str:
    name = conninfo_to_dict(dsn).get('dbname') or ''
    return assert_disposable_database_name(str(name))


def ensure_database(admin_dsn: str, name: str) -> None:
    assert_disposable_database_name(name)
    with psycopg.connect(admin_dsn, autocommit=True) as conn:
        current = conn.execute('SELECT current_database()').fetchone()[0]
        if current == name:
            raise RuntimeError('Admin connection must not be the database under test')
        exists = conn.execute('SELECT 1 FROM pg_database WHERE datname = %s', (name,)).fetchone()
        if not exists:
            conn.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(name)))


def assert_unmigrated(dsn: str) -> None:
    with psycopg.connect(dsn) as conn:
        current = assert_disposable_database_name(conn.execute('SELECT current_database()').fetchone()[0])
        present = conn.execute("SELECT to_regclass('public.schema_migrations')").fetchone()[0]
        if present is None:
            return
        count = conn.execute('SELECT count(*) FROM public.schema_migrations').fetchone()[0]
    if count:
        raise RuntimeError(
            f'{current} already has schema_migrations. Drop that disposable database so this lane can apply infra/db on an empty database.'
        )


def enable_postgis(dsn: str) -> tuple[str, str]:
    current = database_name(dsn)
    with psycopg.connect(dsn, autocommit=True) as conn:
        connected = conn.execute('SELECT current_database()').fetchone()[0]
        if connected != current:
            raise RuntimeError('Connected database does not match the disposable DSN')
        conn.execute('CREATE EXTENSION IF NOT EXISTS postgis')
        server_num = int(conn.execute("SELECT current_setting('server_version_num')").fetchone()[0])
        server = conn.execute('SHOW server_version').fetchone()[0]
        extension = conn.execute("SELECT extversion FROM pg_extension WHERE extname = 'postgis'").fetchone()
    if server_num < 160000 or server_num >= 170000:
        raise RuntimeError(f'Refusing PostgreSQL {server}; active lane requires major version 16')
    if extension is None or not str(extension[0]).startswith('3.4'):
        found = None if extension is None else extension[0]
        raise RuntimeError(f'Refusing PostGIS {found}; active lane requires PostGIS 3.4')
    return str(server), str(extension[0])


def assert_checksum_ledger(dsn: str) -> int:
    expected = file_checksums()
    with psycopg.connect(dsn) as conn:
        stored = dict(conn.execute('SELECT name, checksum FROM public.schema_migrations').fetchall())
    if stored != expected:
        raise RuntimeError('schema_migrations checksums do not match infra/db files')
    return len(stored)


def prove_tenant_rw_denial(dsn: str, password: str) -> None:
    tenant_a, tenant_b = uuid4(), uuid4()
    property_a, property_b = uuid4(), uuid4()
    with psycopg.connect(dsn) as conn:
        conn.execute(
            'INSERT INTO properties(id, tenant_id, label, jurisdiction, created_by) VALUES (%s, %s, %s, %s, %s), (%s, %s, %s, %s, %s)',
            (property_a, tenant_a, 'A', 'KA', 'alice', property_b, tenant_b, 'B', 'KA', 'bob'),
        )
        conn.execute(
            'INSERT INTO tenant_memberships(tenant_id, subject_id, role) VALUES (%s, %s, %s), (%s, %s, %s)',
            (tenant_a, 'alice', 'owner', tenant_b, 'bob', 'viewer'),
        )
    app_dsn = make_conninfo(dsn, user='oydp_app', password=password)

    def connect(tenant: str | None, subject: str) -> psycopg.Connection:
        conn = psycopg.connect(app_dsn)
        if tenant is not None:
            conn.execute("SELECT set_config('app.tenant_id', %s, true)", (tenant,))
        conn.execute("SELECT set_config('app.subject_id', %s, true)", (subject,))
        return conn

    with connect(None, 'alice') as conn:
        if conn.execute('SELECT current_user').fetchone()[0] != 'oydp_app':
            raise RuntimeError('Tenant proof did not connect as oydp_app')
        role = conn.execute(
            "SELECT rolsuper, rolbypassrls, rolcreatedb, rolcreaterole FROM pg_roles WHERE rolname = current_user"
        ).fetchone()
        if role != (False, False, False, False):
            raise RuntimeError('oydp_app retains a privileged role attribute')
        if conn.execute('SELECT id FROM properties').fetchall():
            raise RuntimeError('oydp_app without a tenant saw property rows')

    with connect(str(tenant_a), 'alice') as conn:
        if conn.execute('SELECT id FROM properties').fetchall() != [(property_a,)]:
            raise RuntimeError('Tenant A read isolation failed')
        if conn.execute("UPDATE properties SET label = 'stolen' WHERE id = %s", (property_b,)).rowcount != 0:
            raise RuntimeError('Tenant A updated a tenant B property')
        if conn.execute('DELETE FROM properties WHERE id = %s', (property_b,)).rowcount != 0:
            raise RuntimeError('Tenant A deleted a tenant B property')

    with connect(str(tenant_b), 'bob') as conn:
        if conn.execute('SELECT id FROM properties').fetchall() != [(property_b,)]:
            raise RuntimeError('Tenant B read isolation failed')
        if conn.execute("UPDATE properties SET label = 'stolen' WHERE id = %s", (property_a,)).rowcount != 0:
            raise RuntimeError('Tenant B updated a tenant A property')

    denied = connect(str(tenant_a), 'alice')
    try:
        denied.execute(
            "INSERT INTO properties(tenant_id, label, jurisdiction, created_by) VALUES (%s, 'bad', 'KA', 'alice')",
            (tenant_b,),
        )
    except psycopg.errors.InsufficientPrivilege:
        denied.rollback()
    else:
        denied.rollback()
        raise RuntimeError('oydp_app inserted a property into another tenant')
    finally:
        denied.close()

    with psycopg.connect(dsn) as conn:
        rows = conn.execute('SELECT id, label FROM properties ORDER BY label').fetchall()
    if rows != [(property_a, 'A'), (property_b, 'B')]:
        raise RuntimeError('Owner check does not show both untouched tenant rows')


def run(admin_dsn: str, proof_dsn: str, acceptance_dsn: str, password: str) -> None:
    if len(password) < 24:
        raise ValueError('Runtime password must contain at least 24 characters')
    proof_name = database_name(proof_dsn)
    acceptance_name = database_name(acceptance_dsn)
    if proof_name == acceptance_name:
        raise ValueError('Proof and acceptance databases must differ so pytest can apply migrations itself')
    ensure_database(admin_dsn, proof_name)
    ensure_database(admin_dsn, acceptance_name)
    assert_unmigrated(proof_dsn)
    assert_unmigrated(acceptance_dsn)
    proof_server, proof_postgis = enable_postgis(proof_dsn)
    acceptance_server, acceptance_postgis = enable_postgis(acceptance_dsn)
    applied = migrate(proof_dsn)
    if not applied:
        raise RuntimeError('infra/db migrations did not apply on the empty proof database')
    replayed = migrate(proof_dsn)
    if replayed:
        raise RuntimeError('Migration replay applied files again: ' + ', '.join(replayed))
    checksums = assert_checksum_ledger(proof_dsn)
    if checksums != len(applied):
        raise RuntimeError('Checksum ledger count does not match applied migrations')
    provision_runtime(proof_dsn, password)
    prove_tenant_rw_denial(proof_dsn, password)
    print(f'ACTIVE_POSTGIS_CI proof_database={proof_name} server={proof_server} postgis={proof_postgis}')
    print(f'ACTIVE_POSTGIS_CI applied={len(applied)} replayed=0 checksums=match role=oydp_app')
    print('ACTIVE_POSTGIS_CI tenant_rw_denial=denied')
    print(
        f'ACTIVE_POSTGIS_CI acceptance_database={acceptance_name} server={acceptance_server} '
        f'postgis={acceptance_postgis} migrations=withheld'
    )


def main() -> None:
    missing = [name for name in ('POSTGRES_ADMIN_URL', 'PROOF_DATABASE_URL', 'TEST_DATABASE_URL', 'RUNTIME_DATABASE_PASSWORD') if not os.environ.get(name)]
    if missing:
        raise SystemExit('Missing environment: ' + ', '.join(missing))
    password = os.environ['RUNTIME_DATABASE_PASSWORD']
    try:
        run(os.environ['POSTGRES_ADMIN_URL'], os.environ['PROOF_DATABASE_URL'], os.environ['TEST_DATABASE_URL'], password)
    except (ValueError, RuntimeError, psycopg.Error) as exc:
        message = str(exc).replace(password, '[redacted]')
        raise SystemExit(message) from None


if __name__ == '__main__':
    main()
