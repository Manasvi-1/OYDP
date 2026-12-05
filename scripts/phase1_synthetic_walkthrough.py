"""Repeatable synthetic Bengaluru Urban apartment walkthrough.

Drives the active apps/api service on the reviewed schema through migration 025:
DevOidc authorization-code sign-in, property create, unverified claim,
read grant, diligence request and reply, quarantined upload with a blocked
download, consent-gated export, revoke, and cross-tenant denial.

Refuses to run unless OYDP_WALKTHROUGH_ALLOW=yes or allow=True, and unless
the database name is marked disposable (demo, e2e, test, or walkthrough).
Membership rows are inserted with the migration owner because the API has
no self-serve enrollment. Every later step uses the real API and a DevOidc
access token. This is not a live identity provider, a title check, or a
government record.
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import sys
from base64 import urlsafe_b64encode
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import HTTPDefaultErrorHandler, HTTPErrorProcessor, HTTPHandler, OpenerDirector, Request
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
for _entry in (ROOT, ROOT / 'apps' / 'api'):
    _text = str(_entry)
    if _text not in sys.path:
        sys.path.insert(0, _text)

from psycopg.conninfo import conninfo_to_dict, make_conninfo  # noqa: E402

from scripts.migrate import ROOT as MIGRATION_ROOT, migrate, provision_runtime  # noqa: E402

CEILING_VERSION = 25
CEILING_NAME = '025_collaboration_invitations_evidence_requests.sql'
DISPOSABLE_MARKERS = ('demo', 'e2e', 'test', 'walkthrough')
REDIRECT_URI = 'http://127.0.0.1:3000/auth/callback'
SYNTHETIC_PDF = b'%PDF-1.4\n%OYDP-SYNTHETIC-WALKTHROUGH\n'
LABEL = '[SYNTHETIC] Koramangala apartment 4B'
JURISDICTION = 'Bengaluru Urban'
OWNER = 'walkthrough-owner'
READER = 'walkthrough-reader'
OUTSIDER = 'walkthrough-outsider'
PACKET_NOTICE = (
    'This packet is not a title certificate. Claims remain unverified, '
    'and a professional review is not title.'
)


class WalkthroughRefused(RuntimeError):
    """The operator did not point the script at an allowed disposable database."""


class WalkthroughFailed(RuntimeError):
    def __init__(self, evidence: dict):
        self.evidence = evidence
        super().__init__(evidence.get('failure') or 'walkthrough failed')


def migration_names(directory: Path | None = None) -> list[str]:
    root = Path(directory or MIGRATION_ROOT)
    return sorted(path.name for path in root.glob('[0-9][0-9][0-9]_*.sql'))


def assert_migration_ceiling(names: list[str]) -> None:
    """Require the reviewed migration and refuse any newer schema."""
    if CEILING_NAME not in names:
        raise WalkthroughRefused(f'Missing {CEILING_NAME}')
    for name in names:
        version = name.split('_', 1)[0]
        if not version.isdigit() or int(version) > CEILING_VERSION:
            raise WalkthroughRefused(f'Migration past ceiling: {name}')


def database_name(dsn: str) -> str:
    try:
        name = conninfo_to_dict(dsn).get('dbname') or ''
    except Exception as exc:
        raise WalkthroughRefused('Database URL could not be read') from exc
    return name.lower()


def assert_disposable(dsn: str) -> str:
    name = database_name(dsn)
    if not name or not any(marker in name for marker in DISPOSABLE_MARKERS):
        raise WalkthroughRefused(
            'Refusing to run: database name must include demo, e2e, test, or walkthrough'
        )
    return name


def script_sha256() -> str:
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def head_commit() -> str | None:
    import subprocess
    try:
        completed = subprocess.run(
            ['git', 'rev-parse', 'HEAD'],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    sha = completed.stdout.strip()
    return sha or None


def start_issuer():
    from tools.dev_oidc import DevOidc
    server = DevOidc('http://127.0.0.1:9', 'oydp-api', 'oydp-web', [REDIRECT_URI], port=0)
    server.port = 0
    server.start()
    server.issuer = f'http://127.0.0.1:{server.httpd.server_address[1]}'
    return server


def _opener():
    director = OpenerDirector()
    director.add_handler(HTTPHandler())
    director.add_handler(HTTPDefaultErrorHandler())
    director.add_handler(HTTPErrorProcessor())
    return director


def _http(url: str, body: str | None = None):
    request = Request(url, data=None if body is None else body.encode(), method='GET' if body is None else 'POST')
    if body is not None:
        request.add_header('Content-Type', 'application/x-www-form-urlencoded')
    try:
        with _opener().open(request, timeout=5) as response:
            return response.status, dict(response.headers), response.read()
    except HTTPError as exc:
        return exc.code, dict(exc.headers), exc.read()


def sign_in(server, subject: str, *, mfa: bool = True) -> str:
    """Authorization-code + PKCE login against the loopback DevOidc issuer."""
    verifier = secrets.token_urlsafe(48)
    challenge = urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
    state = secrets.token_urlsafe(24)
    query = urlencode({
        'response_type': 'code',
        'client_id': 'oydp-web',
        'redirect_uri': REDIRECT_URI,
        'code_challenge': challenge,
        'code_challenge_method': 'S256',
        'state': state,
        'resource': 'oydp-api',
    })
    status, _, _page = _http(f'{server.issuer}/authorize?{query}')
    if status != 200:
        raise WalkthroughFailed(_failure(f'dev_oidc authorize page returned {status}'))
    status, headers, body = _http(
        f'{server.issuer}/authorize',
        urlencode({'state': state, 'subject': subject, 'mfa': '1' if mfa else '0'}),
    )
    if status != 302:
        raise WalkthroughFailed(_failure(f'dev_oidc sign-in for {subject} returned {status}'))
    location = next(value for key, value in headers.items() if key.lower() == 'location')
    code = parse_qs(urlsplit(location).query)['code'][0]
    status, _, payload = _http(
        f'{server.issuer}/token',
        urlencode({
            'grant_type': 'authorization_code',
            'client_id': 'oydp-web',
            'code': code,
            'redirect_uri': REDIRECT_URI,
            'code_verifier': verifier,
        }),
    )
    if status != 200:
        raise WalkthroughFailed(_failure(f'dev_oidc token for {subject} returned {status}: {body[:120]!r}'))
    token = json.loads(payload)['access_token']
    if not isinstance(token, str) or token.count('.') != 2:
        raise WalkthroughFailed(_failure(f'dev_oidc token for {subject} was not a JWT'))
    return token


def _failure(message: str, steps: list | None = None) -> dict:
    return {'result': 'failed', 'failure': message, 'steps': steps or []}


def _record(steps: list, name: str, method: str, path: str, response, expected: int) -> dict:
    entry = {
        'name': name,
        'method': method,
        'path': path,
        'status': response.status_code,
        'expected': expected,
        'ok': response.status_code == expected,
    }
    steps.append(entry)
    if response.status_code != expected:
        entry['body'] = response.text[:240]
        raise WalkthroughFailed({
            'result': 'failed',
            'failure': f'{name}: expected HTTP {expected}, got {response.status_code}',
            'steps': steps,
        })
    return entry


def _json(response) -> dict:
    body = response.json()
    if not isinstance(body, dict):
        raise WalkthroughFailed(_failure('Expected a JSON object'))
    return body


def _call(client, method: str, path: str, token: str | None, tenant: str | None, **kwargs):
    headers = dict(kwargs.pop('headers', {}) or {})
    if token:
        headers['Authorization'] = f'Bearer {token}'
    if tenant:
        headers['X-Tenant-ID'] = tenant
    return client.request(method.upper(), path, headers=headers, **kwargs)


def _prepare_database(admin_dsn: str, password: str, owner_tenant, reader_tenant) -> list[str]:
    import psycopg
    applied = migrate(admin_dsn)
    provision_runtime(admin_dsn, password)
    with psycopg.connect(admin_dsn) as conn:
        present = [row[0] for row in conn.execute('SELECT name FROM schema_migrations ORDER BY name')]
        assert_migration_ceiling(present)
        conn.execute(
            """
            INSERT INTO tenant_memberships(tenant_id, subject_id, role) VALUES
              (%s, %s, 'owner'),
              (%s, %s, 'viewer'),
              (%s, %s, 'owner')
            """,
            (owner_tenant, OWNER, owner_tenant, READER, reader_tenant, OUTSIDER),
        )
        conn.commit()
    return applied


def _apply_runtime_env(runtime_dsn: str, issuer: str, storage_key: str) -> dict[str, str | None]:
    from app.auth import jwks_client
    keys = (
        'DATABASE_URL', 'OIDC_ISSUER', 'OIDC_AUDIENCE', 'OIDC_JWKS_URL',
        'OYDP_OIDC_DEV_HTTP', 'DOCUMENT_STORAGE_KEY',
    )
    previous = {key: os.environ.get(key) for key in keys}
    os.environ['DATABASE_URL'] = runtime_dsn
    os.environ['OIDC_ISSUER'] = issuer
    os.environ['OIDC_AUDIENCE'] = 'oydp-api'
    os.environ['OIDC_JWKS_URL'] = issuer + '/.well-known/jwks.json'
    os.environ['OYDP_OIDC_DEV_HTTP'] = '1'
    os.environ['DOCUMENT_STORAGE_KEY'] = storage_key
    jwks_client.cache_clear()
    return previous


def _restore_env(previous: dict[str, str | None]) -> None:
    from app.auth import jwks_client
    for key, value in previous.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value
    jwks_client.cache_clear()


def _token_profile(server, token: str, subject: str) -> dict:
    import jwt
    header = jwt.get_unverified_header(token)
    claims = jwt.decode(
        token, server.key.public_key(), algorithms=['RS256'], audience='oydp-api', issuer=server.issuer,
    )
    if header.get('alg') != 'RS256' or header.get('typ') != 'at+jwt':
        raise WalkthroughFailed(_failure(f'{subject} token is not an RS256 access token'))
    if claims.get('sub') != subject or 'mfa' not in claims.get('amr', []):
        raise WalkthroughFailed(_failure(f'{subject} token is missing the development MFA marker'))
    if type(claims.get('auth_time')) is not int:
        raise WalkthroughFailed(_failure(f'{subject} token is missing auth_time'))
    return {'subject': subject, 'typ': header['typ'], 'amr_includes_mfa': True}


def run_walkthrough(admin_dsn: str, runtime_password: str, *, allow: bool = False) -> dict:
    if not allow and os.getenv('OYDP_WALKTHROUGH_ALLOW') != 'yes':
        raise WalkthroughRefused('Set OYDP_WALKTHROUGH_ALLOW=yes to run the synthetic walkthrough')
    if len(runtime_password) < 24:
        raise WalkthroughRefused('Runtime password must contain at least 24 characters')
    name = assert_disposable(admin_dsn)
    on_disk = migration_names()
    assert_migration_ceiling(on_disk)
    owner_tenant = uuid4()
    other_tenant = uuid4()
    applied = _prepare_database(admin_dsn, runtime_password, owner_tenant, other_tenant)
    server = None
    previous: dict[str, str | None] | None = None
    steps: list[dict] = []
    try:
        server = start_issuer()
        tokens = {subject: sign_in(server, subject) for subject in (OWNER, READER, OUTSIDER)}
        profiles = [_token_profile(server, tokens[subject], subject) for subject in (OWNER, READER, OUTSIDER)]
        steps.append({
            'name': 'dev_oidc_sign_in',
            'method': 'POST',
            'path': '/token',
            'status': 200,
            'expected': 200,
            'ok': True,
            'subjects': profiles,
        })
        tokens['owner_without_mfa'] = sign_in(server, OWNER, mfa=False)
        storage_key = urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip('=')
        runtime_dsn = make_conninfo(admin_dsn, user='oydp_app', password=runtime_password)
        previous = _apply_runtime_env(runtime_dsn, server.issuer, storage_key)
        from fastapi.testclient import TestClient
        from app.main import app
        saved_overrides = dict(app.dependency_overrides)
        app.dependency_overrides.clear()
        try:
            with TestClient(app) as client:
                evidence_ids = _journey(client, tokens, str(owner_tenant), str(other_tenant), steps)
        finally:
            app.dependency_overrides.clear()
            app.dependency_overrides.update(saved_overrides)
    except WalkthroughFailed as exc:
        exc.evidence.setdefault('database_name', name)
        exc.evidence.setdefault('script_sha256', script_sha256())
        raise
    finally:
        if server is not None:
            server.stop()
        if previous is not None:
            _restore_env(previous)
    evidence = {
        'result': 'passed',
        'kind': 'synthetic_bengaluru_urban_apartment',
        'head_commit': head_commit(),
        'script_sha256': script_sha256(),
        'database_name': name,
        'migration_ceiling': CEILING_NAME,
        'migrations_on_disk': on_disk,
        'migrations_applied_this_run': applied,
        'coverage': {
            'geography': 'Synthetic Bengaluru Urban label only. Not official coverage, survey, or registry data.',
            'identity': 'Loopback DevOidc authorization-code tokens. Not a live identity provider or real MFA authenticator.',
            'title': 'title_verified is false. Claims stay unverified user claims.',
            'documents': 'Upload stays quarantined. Content download is blocked. No scanner pass is fabricated.',
            'apis': 'Active apps/api on schema 025. Passport, ownership actions, invitations, and evidence-request routes are outside this journey.',
            'engines': 'E01 property identity slice and bounded diligence notes. Not a completed 13-engine product.',
        },
        'subjects': {'owner': OWNER, 'reader': READER, 'outsider': OUTSIDER},
        'tenants': {'owner': str(owner_tenant), 'outsider': str(other_tenant)},
        'ids': evidence_ids,
        'steps': steps,
    }
    _assert_redacted(evidence)
    return evidence


def _assert_redacted(evidence: dict) -> None:
    raw = json.dumps(evidence)
    if 'eyJ' in raw or 'access_token' in raw or 'DOCUMENT_STORAGE_KEY' in raw or SYNTHETIC_PDF.decode() in raw:
        raise WalkthroughFailed(_failure('Evidence included a token, storage key, or file bytes', evidence.get('steps')))


def _journey(client, tokens, owner_tenant: str, other_tenant: str, steps: list) -> dict:
    owner, reader, outsider = tokens[OWNER], tokens[READER], tokens[OUTSIDER]
    created = _call(
        client, 'post', '/v1/properties', owner, owner_tenant,
        json={'label': LABEL, 'jurisdiction': JURISDICTION},
    )
    entry = _record(steps, 'create_property', 'POST', '/v1/properties', created, 201)
    property_body = _json(created)
    if property_body.get('label') != LABEL or property_body.get('jurisdiction') != JURISDICTION:
        raise WalkthroughFailed(_failure('Property label or jurisdiction did not match the synthetic apartment', steps))
    if property_body.get('created_by') != OWNER:
        raise WalkthroughFailed(_failure('Property creator did not match the signed-in owner', steps))
    property_id = str(property_body['id'])
    entry['jurisdiction'] = JURISDICTION
    entry['created_by'] = OWNER

    claim = _call(
        client, 'post', f'/v1/properties/{property_id}/claims', owner, owner_tenant,
        json={'statement': 'User-submitted description of a synthetic two-bedroom apartment. Unverified. Not a title, survey, or government record.'},
    )
    entry = _record(steps, 'record_unverified_claim', 'POST', '/v1/properties/{id}/claims', claim, 201)
    claim_body = _json(claim)
    if claim_body.get('kind') != 'user_claim' or claim_body.get('verification_status') != 'unverified':
        raise WalkthroughFailed(_failure('Claim was not stored as an unverified user claim', steps))
    entry['kind'] = claim_body['kind']
    entry['verification_status'] = claim_body['verification_status']

    expiry = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()
    granted = _call(
        client, 'put', f'/v1/properties/{property_id}/access', owner, owner_tenant,
        json={'recipient_subject': READER, 'expires_at': expiry},
    )
    entry = _record(steps, 'grant_read_access', 'PUT', '/v1/properties/{id}/access', granted, 200)
    if _json(granted).get('changed') is not True:
        raise WalkthroughFailed(_failure('Read grant did not change access', steps))
    entry['recipient'] = READER

    visible = _call(client, 'get', f'/v1/properties/{property_id}', reader, owner_tenant)
    entry = _record(steps, 'reader_reads_property', 'GET', '/v1/properties/{id}', visible, 200)
    if _json(visible).get('id') != property_id:
        raise WalkthroughFailed(_failure('Reader did not receive the granted property', steps))
    entry['granted'] = True

    opened = _call(
        client, 'post', f'/v1/properties/{property_id}/requests', owner, owner_tenant,
        json={
            'title': 'Ask for the synthetic packet',
            'body': 'List the papers you hold for this workspace exercise. Not a legal request.',
        },
    )
    entry = _record(steps, 'open_diligence_request', 'POST', '/v1/properties/{id}/requests', opened, 201)
    request_body = _json(opened)
    if request_body.get('status') != 'open':
        raise WalkthroughFailed(_failure('Diligence request did not open', steps))
    request_id = str(request_body['id'])
    entry['status'] = 'open'

    reply = _call(
        client, 'post', f'/v1/properties/{property_id}/requests/{request_id}/notes', reader, owner_tenant,
        json={'body': 'Reader reply: the packet index is incomplete. Workspace note only, not a legal conclusion.'},
    )
    entry = _record(steps, 'reader_diligence_reply', 'POST', '/v1/properties/{id}/requests/{id}/notes', reply, 201)
    reply_body = _json(reply)
    if reply_body.get('created_by') != READER:
        raise WalkthroughFailed(_failure('Diligence reply was not attributed to the reader', steps))
    entry['created_by'] = READER

    notes = _call(client, 'get', f'/v1/properties/{property_id}/requests/{request_id}/notes', owner, owner_tenant)
    _record(steps, 'owner_reads_reply', 'GET', '/v1/properties/{id}/requests/{id}/notes', notes, 200)
    if not _json(notes).get('items'):
        raise WalkthroughFailed(_failure('Owner could not read the diligence reply', steps))

    uploaded = _call(
        client, 'post', f'/v1/properties/{property_id}/documents', owner, owner_tenant,
        headers={'Content-Type': 'application/pdf'},
        content=SYNTHETIC_PDF,
    )
    entry = _record(steps, 'upload_quarantine', 'POST', '/v1/properties/{id}/documents', uploaded, 201)
    document = _json(uploaded)
    if document.get('scan_state') != 'quarantined':
        raise WalkthroughFailed(_failure('Upload was not quarantined', steps))
    if 'ciphertext' in uploaded.text or SYNTHETIC_PDF.decode() in uploaded.text:
        raise WalkthroughFailed(_failure('Upload response exposed document bytes', steps))
    document_id = str(document['id'])
    entry['scan_state'] = 'quarantined'

    scanned = _call(
        client, 'post', f'/v1/properties/{property_id}/documents/{document_id}/scan', owner, owner_tenant,
    )
    entry = _record(steps, 'scanner_unavailable', 'POST', '/v1/properties/{id}/documents/{id}/scan', scanned, 503)
    entry['scan_state_remains'] = 'quarantined'
    still = _call(client, 'get', f'/v1/properties/{property_id}/documents/{document_id}', owner, owner_tenant)
    _record(steps, 'quarantine_unchanged', 'GET', '/v1/properties/{id}/documents/{id}', still, 200)
    if _json(still).get('scan_state') != 'quarantined':
        raise WalkthroughFailed(_failure('Absent scanner changed scan_state', steps))

    for actor, token, step_name in (
        (OWNER, owner, 'owner_download_blocked'),
        (READER, reader, 'reader_download_blocked'),
    ):
        denied = _call(
            client, 'get', f'/v1/properties/{property_id}/documents/{document_id}/content', token, owner_tenant,
        )
        entry = _record(steps, step_name, 'GET', '/v1/properties/{id}/documents/{id}/content', denied, 403)
        if SYNTHETIC_PDF in denied.content or b'%PDF' in denied.content:
            raise WalkthroughFailed(_failure('Quarantined download returned file bytes', steps))
        entry['bytes_released'] = False

    premature = _call(client, 'post', f'/v1/properties/{property_id}/exports', owner, owner_tenant, json={})
    entry = _record(steps, 'export_without_consent', 'POST', '/v1/properties/{id}/exports', premature, 403)
    entry['reason'] = 'consent_required'

    consent = _call(
        client, 'post', f'/v1/properties/{property_id}/consents', owner, owner_tenant,
        json={'purpose': 'passport_export'},
    )
    entry = _record(steps, 'grant_export_consent', 'POST', '/v1/properties/{id}/consents', consent, 200)
    if _json(consent).get('purpose') != 'passport_export':
        raise WalkthroughFailed(_failure('Export consent purpose was not passport_export', steps))
    entry['purpose'] = 'passport_export'

    exported = _call(client, 'post', f'/v1/properties/{property_id}/exports', owner, owner_tenant, json={})
    entry = _record(steps, 'permitted_export', 'POST', '/v1/properties/{id}/exports', exported, 200)
    packet = _json(exported)
    if packet.get('title_verified') is not False:
        raise WalkthroughFailed(_failure('Export claimed title verification', steps))
    if packet.get('notice') != PACKET_NOTICE:
        raise WalkthroughFailed(_failure('Export notice did not match the non-title packet notice', steps))
    if not packet.get('claims') or packet['claims'][0].get('verification_status') != 'unverified':
        raise WalkthroughFailed(_failure('Export omitted the unverified claim', steps))
    if not packet.get('documents') or packet['documents'][0].get('scan_state') != 'quarantined':
        raise WalkthroughFailed(_failure('Export omitted the quarantined document metadata', steps))
    if 'ciphertext' in exported.text or SYNTHETIC_PDF.decode() in exported.text:
        raise WalkthroughFailed(_failure('Export included document bytes', steps))
    entry['title_verified'] = False
    entry['claim_status'] = 'unverified'
    entry['document_scan_state'] = 'quarantined'

    reader_export = _call(client, 'post', f'/v1/properties/{property_id}/exports', reader, owner_tenant, json={})
    _record(steps, 'reader_export_denied', 'POST', '/v1/properties/{id}/exports', reader_export, 404)

    revoked = _call(
        client, 'delete', f'/v1/properties/{property_id}/access', owner, owner_tenant,
        json={'recipient_subject': READER},
    )
    entry = _record(steps, 'revoke_read_access', 'DELETE', '/v1/properties/{id}/access', revoked, 200)
    if _json(revoked).get('changed') is not True:
        raise WalkthroughFailed(_failure('Revoke did not change access', steps))
    entry['recipient'] = READER

    after = _call(client, 'get', f'/v1/properties/{property_id}', reader, owner_tenant)
    _record(steps, 'reader_denied_after_revoke', 'GET', '/v1/properties/{id}', after, 404)

    cross = _call(client, 'get', f'/v1/properties/{property_id}', outsider, other_tenant)
    entry = _record(steps, 'cross_tenant_denial', 'GET', '/v1/properties/{id}', cross, 404)
    entry['same_tenant_membership'] = False

    wrong_tenant = _call(client, 'get', f'/v1/properties/{property_id}', outsider, owner_tenant)
    _record(steps, 'outsider_membership_denial', 'GET', '/v1/properties/{id}', wrong_tenant, 403)

    anonymous = _call(client, 'get', f'/v1/properties/{property_id}', None, owner_tenant)
    _record(steps, 'unauthenticated_denial', 'GET', '/v1/properties/{id}', anonymous, 401)

    owner_without_mfa = tokens['owner_without_mfa']
    for name, method, suffix, payload in (
        ('correction_denied_without_mfa', 'patch', '', {'label': 'Denied label', 'jurisdiction': JURISDICTION}),
        ('export_denied_without_mfa', 'post', '/exports', {}),
        ('scan_denied_without_mfa', 'post', f'/documents/{document_id}/scan', {}),
    ):
        response = _call(
            client, method, f'/v1/properties/{property_id}{suffix}', owner_without_mfa, owner_tenant,
            json=payload,
        )
        path = f'/v1/properties/{{id}}{suffix}'.replace(document_id, '{documentId}')
        _record(steps, name, method.upper(), path, response, 403)
        if _json(response).get('detail') != 'MFA access token required':
            raise WalkthroughFailed(_failure('Request was not denied by the MFA gate', steps))

    owner_still = _call(client, 'get', f'/v1/properties/{property_id}', owner_without_mfa, owner_tenant)
    entry = _record(steps, 'owner_retains_property', 'GET', '/v1/properties/{id}', owner_still, 200)
    if _json(owner_still).get('label') != LABEL or _json(owner_still).get('jurisdiction') != JURISDICTION:
        raise WalkthroughFailed(_failure('Owner lost the synthetic property', steps))
    entry['jurisdiction'] = JURISDICTION
    return {'property_id': property_id, 'request_id': request_id, 'document_id': document_id}


def main() -> int:
    if os.getenv('OYDP_WALKTHROUGH_ALLOW') != 'yes':
        print('Refusing to run: set OYDP_WALKTHROUGH_ALLOW=yes', file=sys.stderr)
        return 2
    dsn = os.environ.get('WALKTHROUGH_DATABASE_URL') or os.environ.get('TEST_DATABASE_URL')
    password = os.environ.get('RUNTIME_DATABASE_PASSWORD', '')
    if not dsn:
        print('Set WALKTHROUGH_DATABASE_URL or TEST_DATABASE_URL', file=sys.stderr)
        return 2
    try:
        evidence = run_walkthrough(dsn, password, allow=True)
    except WalkthroughRefused as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except WalkthroughFailed as exc:
        print(json.dumps(exc.evidence, indent=2))
        return 1
    print(json.dumps(evidence, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
