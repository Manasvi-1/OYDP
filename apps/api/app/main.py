import hashlib
import os
import secrets
from contextlib import asynccontextmanager, contextmanager
from datetime import date, datetime, timedelta, timezone
from uuid import UUID, uuid4
from typing import Literal

import anyio
import psycopg
from psycopg.rows import dict_row
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.auth import assert_mfa_configuration, verified_claims, verified_subject, require_mfa
from app.academy_editorial import mount_academy_routes
from app.documents import (
    DocumentRejected, ScannerUnavailable, StorageUnavailable, aad_for, authenticated_plaintext,
    digest_bytes, gate_download, get_document_scanner, inspect_upload, read_limited,
    reject_declared_length, scan_outcome, seal, storage_key,
)
from app.feasibility import FeasibilityReport, FeasibilityWorksheet, calculate_feasibility
from app.market_comparables import MarketRangeReport, MarketRangeRequest, calculate_market_range
from app.pagination import decode_cursor, page_scope, page_result
from app.rate_limit import enforce_rate_limit
from app.academy_routes import register_academy_routes

from app.advisor_routes import register_advisor_routes
from app.passport_signing import (
    PassportSigningUnavailable, VERIFICATION_INSTRUCTIONS, build_manifest_payload,
    canonical_manifest_json, digest_canonical, load_active_signing_key, public_key_record,
    sign_digest, verify_manifest_signature,
)
from app.spatial_routes import register_spatial_routes


def api_docs_enabled() -> bool:
    """Interactive docs stay off unless local loopback OIDC or an explicit enable flag is set."""
    from app.auth import loopback_oidc_dev_enabled

    flag = os.getenv('OYDP_ENABLE_API_DOCS')
    if flag == '1':
        return True
    if flag == '0':
        return False
    return loopback_oidc_dev_enabled()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    assert_mfa_configuration()
    yield


_DOCS = api_docs_enabled()
app = FastAPI(
    title='OYDP Property Identity API',
    version='0.25.0',
    lifespan=lifespan,
    docs_url='/docs' if _DOCS else None,
    redoc_url='/redoc' if _DOCS else None,
    openapi_url='/openapi.json' if _DOCS else None,
)


@app.middleware('http')
async def privacy_headers(request, call_next):
    response = await call_next(request)
    response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    return response


@app.middleware('http')
async def abuse_throttle(request, call_next):
    """Process-local throttle for mutating methods. Not a distributed edge limiter."""
    if request.method in {'POST', 'PUT', 'PATCH', 'DELETE'}:
        try:
            enforce_rate_limit(request, request.headers.get('authorization'))
        except HTTPException as exc:
            return JSONResponse(status_code=exc.status_code, content={'detail': exc.detail})
    return await call_next(request)


@app.exception_handler(RequestValidationError)
async def invalid_input(request, exc):
    return JSONResponse(status_code=422, content={'detail':'Invalid request'})



class PropertyCreate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    label: str = Field(min_length=1, max_length=200)
    jurisdiction: str = Field(min_length=1, max_length=100)


class PropertyCorrection(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    label: str = Field(min_length=1, max_length=200)
    jurisdiction: str = Field(min_length=1, max_length=100)


class PropertyRecord(PropertyCreate):
    id: UUID
    tenant_id: UUID
    created_at: datetime
    created_by: str


class MembershipSubject(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    subject_id: str = Field(min_length=1, max_length=255)


class MembershipSessionPosture(BaseModel):
    model_config = ConfigDict(extra='forbid')
    tenant_id: UUID
    subject_id: str
    not_before_epoch: int
    reason: Literal['membership_revoked', 'session_kill']
    notice: Literal[
        'Application session posture only. Live IdP token revocation is not performed.'
    ] = 'Application session posture only. Live IdP token revocation is not performed.'


@contextmanager
def tenant_db(tenant_id: UUID, subject: str):
    dsn = os.environ.get('DATABASE_URL')
    if not dsn:
        raise HTTPException(503, 'Database not configured')
    try:
        with psycopg.connect(dsn, row_factory=dict_row, connect_timeout=5) as conn:
            with conn.transaction():
                role = conn.execute("SELECT current_user AS name, rolsuper, rolbypassrls FROM pg_roles WHERE rolname=current_user").fetchone()
                if role['name'] != 'oydp_app' or role['rolsuper'] or role['rolbypassrls']:
                    raise HTTPException(503, 'Unsafe database runtime role')
                conn.execute("SELECT set_config('statement_timeout', '5000', true)")
                conn.execute("SELECT set_config('app.tenant_id', %s, true)", (str(tenant_id),))
                conn.execute("SELECT set_config('app.subject_id', %s, true)", (subject,))
                yield conn
    except psycopg.Error:
        raise HTTPException(503, 'Database operation unavailable') from None


def access_token_iat(authorization: str | None = Header(default=None)) -> int:
    """Return the verified access-token iat used for membership session posture checks."""
    iat = verified_claims(authorization)['iat']
    if type(iat) is not int or iat < 0:
        raise HTTPException(401, 'Invalid access token', headers={'WWW-Authenticate': 'Bearer'})
    return iat


def enforce_membership_session(conn, tenant_id: UUID, subject: str, token_iat: int) -> None:
    """Reject tokens issued before the latest membership session invalidation for this subject.

    The database stores not_before as floor(epoch)+1, so iat from the revoke second fails.
    Missing membership is rejected by the caller before this check. No live IdP call.
    """
    row = conn.execute(
        """SELECT COALESCE(MAX(not_before_epoch), 0) AS not_before
           FROM membership_session_invalidations
           WHERE tenant_id=%s AND subject_id=%s""",
        (tenant_id, subject),
    ).fetchone()
    if token_iat < int(row['not_before']):
        raise HTTPException(401, 'Session invalidated; re-authenticate', headers={'WWW-Authenticate': 'Bearer'})


def authorized_db(
    tenant_id: UUID = Header(alias='X-Tenant-ID'),
    subject: str = Depends(verified_subject),
    token_iat: int = Depends(access_token_iat),
):
    with tenant_db(tenant_id, subject) as conn:
        membership = conn.execute('SELECT role FROM tenant_memberships WHERE tenant_id=%s AND subject_id=%s FOR SHARE',
                                  (tenant_id, subject)).fetchone()
        if not membership:
            raise HTTPException(403, 'Tenant membership required')
        enforce_membership_session(conn, tenant_id, subject, token_iat)
        yield conn, membership['role']


@app.get('/healthz')
def health():
    return {'status': 'ok'}


@app.post('/v1/tenant/membership-revocations', status_code=200, response_model=MembershipSessionPosture)
def revoke_tenant_member(
    payload: MembershipSubject,
    access=Depends(authorized_db, scope='function'),
    mfa=Depends(require_mfa),
):
    """Owner-only membership revoke with application session invalidation. Does not call a live IdP."""
    conn, role = access
    if role != 'owner':
        raise HTTPException(403, 'Tenant owner permission required')
    tenant_id = UUID(conn.execute("SELECT current_setting('app.tenant_id') AS tenant").fetchone()['tenant'])
    not_before = call_trusted(
        conn,
        f"SELECT public.revoke_tenant_membership({_TENANT}, %s) AS not_before_epoch",
        (payload.subject_id,),
    )['not_before_epoch']
    return {
        'tenant_id': tenant_id,
        'subject_id': payload.subject_id,
        'not_before_epoch': int(not_before),
        'reason': 'membership_revoked',
    }


@app.post('/v1/tenant/session-invalidations', status_code=200, response_model=MembershipSessionPosture)
def invalidate_tenant_member_session(
    payload: MembershipSubject,
    access=Depends(authorized_db, scope='function'),
    mfa=Depends(require_mfa),
):
    """Owner-only session kill for a current member without removing membership. No live IdP call."""
    conn, role = access
    if role != 'owner':
        raise HTTPException(403, 'Tenant owner permission required')
    tenant_id = UUID(conn.execute("SELECT current_setting('app.tenant_id') AS tenant").fetchone()['tenant'])
    not_before = call_trusted(
        conn,
        f"SELECT public.invalidate_tenant_member_sessions({_TENANT}, %s) AS not_before_epoch",
        (payload.subject_id,),
    )['not_before_epoch']
    return {
        'tenant_id': tenant_id,
        'subject_id': payload.subject_id,
        'not_before_epoch': int(not_before),
        'reason': 'session_kill',
    }


@app.post('/v1/feasibility/worksheets/calculate', response_model=FeasibilityReport)
def calculate_feasibility_route(
    worksheet: FeasibilityWorksheet,
    _access=Depends(authorized_db, scope='function'),
):
    """Calculate annual INR cash flow, NPV, IRR and sensitivity from supplied assumptions."""
    return calculate_feasibility(worksheet)


@app.post('/v1/market-comparables/range', response_model=MarketRangeReport)
def calculate_market_range_route(
    request: MarketRangeRequest,
    _access=Depends(authorized_db, scope='function'),
):
    """Estimate an indicative range from tenant-authorized, comparable observations."""
    return calculate_market_range(request)


@app.post('/v1/properties', status_code=201, response_model=PropertyRecord)
def create_property(payload: PropertyCreate, access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    conn, role = access
    if role not in ('owner', 'editor'):
        raise HTTPException(403, 'Property write permission required')
    row = conn.execute("INSERT INTO properties(tenant_id,label,jurisdiction) VALUES (nullif(current_setting('app.tenant_id', true), '')::uuid,%s,%s) RETURNING *",
                        (payload.label, payload.jurisdiction)).fetchone()
    conn.execute("SELECT public.record_property_created_audit(%s, %s)", (row['tenant_id'], row['id']))
    return row


def current_subject(conn):
    return conn.execute("SELECT current_setting('app.subject_id') AS subject").fetchone()['subject']


def readable_property(conn, property_id, creator_only=False):
    # Hold grant locks through the response transaction; revocation waits.
    conn.execute("SELECT 1 FROM property_read_grants WHERE property_id=%s AND NOT revoked AND expires_at>clock_timestamp() FOR SHARE", (property_id,)).fetchall()
    row = conn.execute('SELECT * FROM properties WHERE id=%s', (property_id,)).fetchone()
    if row is None or (creator_only and row['created_by'] != current_subject(conn)):
        raise HTTPException(404, 'Property not found')
    return row


def writable_property(conn, property_id):
    row = readable_property(conn, property_id)
    subject = current_subject(conn)
    if row['created_by'] == subject:
        return row
    grant = conn.execute("""SELECT 1 FROM property_write_grants WHERE property_id=%s AND subject_id=%s
      AND NOT revoked AND expires_at>clock_timestamp() FOR SHARE""", (property_id, subject)).fetchone()
    if grant is None:
        raise HTTPException(404, 'Property not found')
    return row


def cursor_context(conn, kind, cursor, resource=None):
    context = conn.execute("SELECT current_setting('app.tenant_id') AS tenant,current_setting('app.subject_id') AS subject").fetchone()
    scope = page_scope(kind, context['tenant'], context['subject'], resource)
    position = decode_cursor(cursor, scope)
    return scope, position.at if position else None, position.id if position else None


class PropertyPage(BaseModel):
    items: list[PropertyRecord]
    next_cursor: str | None


@app.get('/v1/properties', response_model=PropertyPage)
def list_properties(access=Depends(authorized_db, scope='function'), limit: int = Query(25, ge=1, le=100),
                    cursor: str | None = Query(None, max_length=512)):
    conn, _ = access
    scope, at, record_id = cursor_context(conn, 'properties', cursor)
    # Lock a bounded candidate set of delegated grants before exposing their rows.
    # The explicit CTE predicate supplements RLS, including after lock contention.
    rows = conn.execute("""
      WITH granted AS MATERIALIZED (
        SELECT g.property_id FROM property_read_grants g
        JOIN properties p ON p.tenant_id=g.tenant_id AND p.id=g.property_id
        WHERE NOT g.revoked AND g.expires_at>clock_timestamp()
          AND (%s::timestamptz IS NULL OR (p.created_at,p.id)<(%s::timestamptz,%s::uuid))
        ORDER BY p.created_at DESC,p.id DESC LIMIT %s FOR SHARE OF g
      )
      SELECT p.* FROM properties p
      WHERE (p.created_by=current_setting('app.subject_id') OR p.id IN (SELECT property_id FROM granted))
        AND (%s::timestamptz IS NULL OR (p.created_at,p.id)<(%s::timestamptz,%s::uuid))
      ORDER BY p.created_at DESC,p.id DESC LIMIT %s
      """, (at,at,record_id,limit+1,at,at,record_id,limit+1)).fetchall()
    return page_result(rows, limit, scope, 'created_at')


@app.get('/v1/properties/{property_id}', response_model=PropertyRecord)
def get_property(property_id: UUID, access=Depends(authorized_db, scope='function')):
    return readable_property(access[0], property_id)


class Recipient(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    recipient_subject: str = Field(min_length=1, max_length=255)


class ReadAccess(Recipient):
    expires_at: AwareDatetime


class AccessResult(BaseModel):
    changed: bool


def call_guarded(conn, statement, params, invalid_message):
    try:
        return conn.execute(statement, params).fetchone()
    except psycopg.errors.NoDataFound:
        raise HTTPException(404, 'Property or recipient unavailable') from None
    except psycopg.errors.InvalidParameterValue:
        raise HTTPException(422, invalid_message) from None


def change_read_access(conn, property_id, recipient, expiry):
    return call_guarded(conn, "SELECT public.set_property_read_access(nullif(current_setting('app.tenant_id',true),'')::uuid,%s,%s,%s) AS changed",
                        (property_id, recipient, expiry), 'Expiry must be in the next 30 days')


@app.put('/v1/properties/{property_id}/access', response_model=AccessResult)
def share_property(property_id: UUID, payload: ReadAccess, access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    return change_read_access(access[0], property_id, payload.recipient_subject, payload.expires_at)


@app.delete('/v1/properties/{property_id}/access', response_model=AccessResult)
def revoke_property(property_id: UUID, payload: Recipient, access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    return change_read_access(access[0], property_id, payload.recipient_subject, None)


class ClaimCreate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    statement: str = Field(min_length=1, max_length=10000)
    source_id: UUID | None = None


class ClaimRecord(BaseModel):
    id: UUID
    tenant_id: UUID
    property_id: UUID
    created_by: str
    statement: str
    kind: Literal['user_claim']
    verification_status: Literal['unverified']
    source_id: UUID | None
    recorded_at: datetime


class ClaimPage(BaseModel):
    items: list[ClaimRecord]
    next_cursor: str | None


@app.post('/v1/properties/{property_id}/claims', status_code=201, response_model=ClaimRecord)
def record_claim(property_id: UUID, payload: ClaimCreate, access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    conn, role = access
    # Property-scoped denial stays 404; tenant role denial is 403 after visibility.
    writable_property(conn, property_id)
    require_writer_role(role)
    return call_trusted(
        conn,
        f"""SELECT id, tenant_id, property_id, created_by, statement, kind, verification_status, source_id, recorded_at
          FROM public.record_property_claim({_TENANT}, %s, %s, %s)""",
        (property_id, payload.statement, payload.source_id),
    )


@app.get('/v1/properties/{property_id}/claims', response_model=ClaimPage)
def list_claims(property_id: UUID, access=Depends(authorized_db, scope='function'), limit: int = Query(25,ge=1,le=100),
                cursor: str | None = Query(None,max_length=512)):
    conn, _ = access
    readable_property(conn, property_id)
    scope, at, record_id = cursor_context(conn, 'claims', cursor, property_id)
    rows = conn.execute("""SELECT * FROM property_claims WHERE property_id=%s
      AND (%s::timestamptz IS NULL OR (recorded_at,id)<(%s::timestamptz,%s::uuid))
      ORDER BY recorded_at DESC,id DESC LIMIT %s""", (property_id,at,at,record_id,limit+1)).fetchall()
    return page_result(rows,limit,scope,'recorded_at')


class CorrectionResult(PropertyRecord):
    changed: bool


class CorrectionRecord(BaseModel):
    id: UUID
    tenant_id: UUID
    property_id: UUID
    previous_label: str
    previous_jurisdiction: str
    label: str
    jurisdiction: str
    actor_subject: str
    recorded_at: datetime


class CorrectionPage(BaseModel):
    items: list[CorrectionRecord]
    next_cursor: str | None


class WriteGrantRecord(BaseModel):
    recipient_subject: str
    expires_at: datetime
    revoked: bool


class WriteGrantPage(BaseModel):
    items: list[WriteGrantRecord]
    next_cursor: str | None


def require_writer_role(role):
    if role not in ('owner', 'editor'):
        raise HTTPException(403, 'Property write permission required')


@app.patch('/v1/properties/{property_id}', response_model=CorrectionResult)
def correct_property(property_id: UUID, payload: PropertyCorrection, access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    """Correct one property's label and jurisdiction.

    The actor is the creator, or a current delegated writer, and holds an owner or editor role.
    Another property record is not merged or deleted.
    """
    conn, role = access
    writable_property(conn, property_id)
    require_writer_role(role)
    changed = call_guarded(conn, "SELECT public.correct_property(nullif(current_setting('app.tenant_id',true),'')::uuid,%s,%s,%s) AS changed",
                           (property_id, payload.label, payload.jurisdiction), 'Invalid property correction')
    current = readable_property(conn, property_id)
    return {**current, 'changed': changed['changed']}


@app.get('/v1/properties/{property_id}/corrections', response_model=CorrectionPage)
def list_corrections(property_id: UUID, access=Depends(authorized_db, scope='function'), limit: int = Query(25, ge=1, le=100),
                     cursor: str | None = Query(None, max_length=512)):
    conn, _ = access
    readable_property(conn, property_id)
    scope, at, record_id = cursor_context(conn, 'corrections', cursor, property_id)
    rows = conn.execute("""SELECT id,tenant_id,property_id,previous_label,previous_jurisdiction,label,jurisdiction,actor_subject,recorded_at
      FROM property_corrections WHERE property_id=%s
      AND tenant_id=nullif(current_setting('app.tenant_id', true), '')::uuid
      AND (%s::timestamptz IS NULL OR (recorded_at,id)<(%s::timestamptz,%s::uuid))
      ORDER BY recorded_at DESC,id DESC LIMIT %s""", (property_id, at, at, record_id, limit + 1)).fetchall()
    return page_result(rows, limit, scope, 'recorded_at')


def change_write_access(conn, property_id, recipient, expiry):
    return call_guarded(conn, "SELECT public.set_property_write_access(nullif(current_setting('app.tenant_id',true),'')::uuid,%s,%s,%s) AS changed",
                        (property_id, recipient, expiry), 'Expiry must be in the next 30 days')


@app.get('/v1/properties/{property_id}/writers', response_model=WriteGrantPage)
def list_writers(property_id: UUID, access=Depends(authorized_db, scope='function'), limit: int = Query(25, ge=1, le=100),
                 cursor: str | None = Query(None, max_length=512)):
    conn, _ = access
    row = readable_property(conn, property_id)
    subject = current_subject(conn)
    scope, at, record_id = cursor_context(conn, 'writers', cursor, property_id)
    creator = row['created_by'] == subject
    rows = conn.execute("""SELECT id,subject_id AS recipient_subject,expires_at,revoked FROM property_write_grants
      WHERE property_id=%s AND tenant_id=nullif(current_setting('app.tenant_id', true), '')::uuid
        AND (%s OR subject_id=%s)
        AND (%s::timestamptz IS NULL OR (expires_at,id)<(%s::timestamptz,%s::uuid))
      ORDER BY expires_at DESC,id DESC LIMIT %s""",
                        (property_id, creator, subject, at, at, record_id, limit + 1)).fetchall()
    if not creator and not rows:
        raise HTTPException(404, 'Property not found')
    return page_result(rows, limit, scope, 'expires_at')


@app.put('/v1/properties/{property_id}/writers', response_model=AccessResult)
def grant_writer(property_id: UUID, payload: ReadAccess, access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    return change_write_access(access[0], property_id, payload.recipient_subject, payload.expires_at)


@app.delete('/v1/properties/{property_id}/writers', response_model=AccessResult)
def revoke_writer(property_id: UUID, payload: Recipient, access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    return change_write_access(access[0], property_id, payload.recipient_subject, None)


class DocumentRecord(BaseModel):
    id: UUID
    tenant_id: UUID
    property_id: UUID
    created_by: str
    media_type: Literal['application/pdf', 'image/png', 'image/jpeg']
    byte_size: int
    sha256: str = Field(min_length=64, max_length=64)
    scan_state: Literal['quarantined', 'pass', 'fail']
    bytes_erased_at: datetime | None = None
    created_at: datetime
    scanned_at: datetime | None
    claim_id: UUID | None = None
    source_id: UUID | None = None
    identifier_id: UUID | None = None


class DocumentAttribution(BaseModel):
    model_config = ConfigDict(extra='forbid')
    claim_id: UUID | None = None
    source_id: UUID | None = None
    identifier_id: UUID | None = None


_DOCUMENT_META = (
    'id,tenant_id,property_id,created_by,media_type,byte_size,sha256,scan_state,'
    'created_at,scanned_at,claim_id,source_id,identifier_id,ciphertext_erased_at'
)


def document_db_error(exc):
    if isinstance(exc, psycopg.errors.NoDataFound):
        raise HTTPException(404, 'Document not found') from None
    if isinstance(exc, psycopg.errors.InsufficientPrivilege):
        raise HTTPException(403, 'Document is not available') from None
    if isinstance(exc, psycopg.errors.InvalidParameterValue):
        raise HTTPException(409, 'Document scan already decided') from None
    if isinstance(exc, psycopg.errors.ObjectNotInPrerequisiteState):
        raise HTTPException(503, 'Document scanner unavailable') from None
    raise exc


def document_view(row):
    view = {**row, 'sha256': bytes(row['sha256']).hex()}
    view['bytes_erased_at'] = view.pop('ciphertext_erased_at', None)
    return view


def document_meta(conn, property_id, document_id):
    row = conn.execute(f'SELECT {_DOCUMENT_META} FROM property_documents WHERE property_id=%s AND id=%s',
                       (property_id, document_id)).fetchone()
    if row is None:
        raise HTTPException(404, 'Document not found')
    return row


def assert_document_writer(tenant_id, subject, property_id, token_iat):
    with tenant_db(tenant_id, subject) as conn:
        membership = conn.execute('SELECT role FROM tenant_memberships WHERE tenant_id=%s AND subject_id=%s FOR SHARE',
                                  (tenant_id, subject)).fetchone()
        if not membership:
            raise HTTPException(403, 'Tenant membership required')
        enforce_membership_session(conn, tenant_id, subject, token_iat)
        writable_property(conn, property_id)
        require_writer_role(membership['role'])


def quarantine_document(tenant_id, subject, property_id, payload, media, key, token_iat):
    """Encrypt and store before any scan or download. The client cannot choose scan_state."""
    document_id = uuid4()
    with tenant_db(tenant_id, subject) as conn:
        membership = conn.execute('SELECT role FROM tenant_memberships WHERE tenant_id=%s AND subject_id=%s FOR SHARE',
                                  (tenant_id, subject)).fetchone()
        if not membership:
            raise HTTPException(403, 'Tenant membership required')
        enforce_membership_session(conn, tenant_id, subject, token_iat)
        parent = writable_property(conn, property_id)
        require_writer_role(membership['role'])
        nonce, ciphertext = seal(key, payload, aad_for(parent['tenant_id'], property_id, document_id, media))
        row = conn.execute(f"""INSERT INTO property_documents
          (id,tenant_id,property_id,created_by,media_type,byte_size,sha256,scan_state,ciphertext,nonce)
          VALUES (%s,%s,%s,current_setting('app.subject_id'),%s,%s,%s,'quarantined',%s,%s)
          RETURNING {_DOCUMENT_META}""",
          (document_id, parent['tenant_id'], property_id, media, len(payload), digest_bytes(payload), ciphertext, nonce)).fetchone()
        conn.execute("SELECT public.record_document_quarantined_audit(%s, %s, %s)",
                     (parent['tenant_id'], property_id, document_id))
    return document_view(row)


@app.post('/v1/properties/{property_id}/documents', status_code=201, response_model=DocumentRecord)
async def upload_document(property_id: UUID, request: Request, tenant_id: UUID = Header(alias='X-Tenant-ID'),
                          subject: str = Depends(verified_subject), token_iat: int = Depends(access_token_iat),
                          mfa=Depends(require_mfa)):
    """Quarantine one synthetic file. Nothing in the request can mark it clean."""
    await anyio.to_thread.run_sync(lambda: assert_document_writer(tenant_id, subject, property_id, token_iat))
    try:
        reject_declared_length(request.headers.get('content-length'))
        payload = await read_limited(request)
        media = inspect_upload(request.headers.get('content-type'), payload)
        key = storage_key()
    except DocumentRejected as exc:
        raise HTTPException(exc.status_code, exc.detail) from None
    except StorageUnavailable:
        raise HTTPException(503, 'Document storage not configured') from None
    return await anyio.to_thread.run_sync(
        lambda: quarantine_document(tenant_id, subject, property_id, payload, media, key, token_iat)
    )


@app.get('/v1/properties/{property_id}/documents/{document_id}', response_model=DocumentRecord)
def get_document(property_id: UUID, document_id: UUID, access=Depends(authorized_db, scope='function')):
    conn, _role = access
    readable_property(conn, property_id)
    return document_view(document_meta(conn, property_id, document_id))


@app.put('/v1/properties/{property_id}/documents/{document_id}/attribution', response_model=DocumentRecord)
def attribute_document(property_id: UUID, document_id: UUID, payload: DocumentAttribution,
                       access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    """Link a quarantined document to an unverified claim, live source, and/or current identifier.

    Non-null fields in the body replace the matching link; omitted (null) fields keep the
    current attribution. Attribution does not change claim verification, source rights,
    identifier status, or scan_state. Export packets include these refs and still set
    title_verified false.
    """
    conn, role = access
    writable_property(conn, property_id)
    require_writer_role(role)
    if payload.claim_id is None and payload.source_id is None and payload.identifier_id is None:
        raise HTTPException(422, 'Invalid attribution')
    row = call_trusted(
        conn,
        f"""SELECT id, tenant_id, property_id, created_by, media_type, byte_size, sha256, scan_state,
              created_at, scanned_at, claim_id, source_id, identifier_id
            FROM public.attribute_property_document({_TENANT}, %s, %s, %s, %s, %s)""",
        (property_id, document_id, payload.claim_id, payload.source_id, payload.identifier_id),
    )
    return document_view(row)


@app.post('/v1/properties/{property_id}/documents/{document_id}/scan', response_model=DocumentRecord)
def scan_document(property_id: UUID, document_id: UUID, access=Depends(authorized_db, scope='function'),
                  mfa=Depends(require_mfa), scanner=Depends(get_document_scanner)):
    """Ask the configured scanner. An absent scanner leaves the file quarantined."""
    conn, role = access
    parent = writable_property(conn, property_id)
    require_writer_role(role)
    current = document_meta(conn, property_id, document_id)
    if current['scan_state'] != 'quarantined':
        raise HTTPException(409, 'Document scan already decided')
    if scanner is None:
        raise HTTPException(503, 'Document scanner unavailable')
    try:
        sealed = conn.execute("""SELECT ciphertext,nonce,media_type,sha256,byte_size
          FROM public.load_quarantined_document(%s,%s,%s)""",
          (parent['tenant_id'], property_id, document_id)).fetchone()
    except psycopg.Error as exc:
        document_db_error(exc)
    try:
        plain = authenticated_plaintext(
            storage_key(), sealed['nonce'], sealed['ciphertext'],
            aad_for(parent['tenant_id'], property_id, document_id, sealed['media_type']),
            sealed['media_type'], sealed['byte_size'], sealed['sha256'])
        outcome = scan_outcome(scanner, plain, sealed['media_type'])
    except (DocumentRejected, StorageUnavailable, ScannerUnavailable):
        raise HTTPException(503, 'Document scanner unavailable') from None
    if outcome == 'pass':
        conn.execute("SELECT set_config('app.document_scanner', 'configured', true)")
    try:
        conn.execute('SELECT public.record_document_scan(%s,%s,%s,%s,%s)',
                     (parent['tenant_id'], property_id, document_id, outcome, bytes(sealed['sha256'])))
    except psycopg.Error as exc:
        document_db_error(exc)
    return document_view(document_meta(conn, property_id, document_id))


@app.get('/v1/properties/{property_id}/documents/{document_id}/content')
def download_document(property_id: UUID, document_id: UUID, access=Depends(authorized_db, scope='function'),
                      mfa=Depends(require_mfa)):
    """Release bytes only after a clean scan. Quarantined and failed files are refused."""
    conn, _role = access
    parent = readable_property(conn, property_id)
    current = document_meta(conn, property_id, document_id)
    if current.get('ciphertext_erased_at') is not None:
        raise HTTPException(410, 'Document bytes erased under policy')
    try:
        gate_download(current['scan_state'])
    except DocumentRejected as exc:
        raise HTTPException(exc.status_code, exc.detail) from None
    try:
        sealed = conn.execute("""SELECT ciphertext,nonce,media_type,sha256,byte_size
          FROM public.load_document_ciphertext(%s,%s,%s)""",
          (parent['tenant_id'], property_id, document_id)).fetchone()
    except psycopg.Error as exc:
        document_db_error(exc)
    try:
        plain = authenticated_plaintext(
            storage_key(), sealed['nonce'], sealed['ciphertext'],
            aad_for(parent['tenant_id'], property_id, document_id, sealed['media_type']),
            sealed['media_type'], sealed['byte_size'], sealed['sha256'])
    except (DocumentRejected, StorageUnavailable):
        raise HTTPException(503, 'Document is not available') from None
    return Response(content=plain, media_type=sealed['media_type'],
                    headers={'Content-Disposition': 'attachment; filename="document"'})


# Trusted evidence. SQL functions decide who may write. A review never changes a claim's verification.
PACKET_NOTICE = 'This packet is not a title certificate. Claims remain unverified, and a professional review is not title.'
GRAPH_NOTICE = (
    'Evidence graph projection only. Not a title certificate; claims remain unverified; '
    'reviews are not title; document citations do not change scan state.'
)
CONFLICT_NOTICE = (
    'Unresolved evidence signals only. Not a title certificate; conflicts are not adjudicated; '
    'human dispositions note or keep signals unresolved without verifying claims or clearing conflict status; '
    'claims remain unverified; identifier conflict status is not ownership proof.'
)
DISPOSITION_NOTICE = (
    'Human evidence-conflict disposition only. Not a title certificate; does not verify claims; '
    'does not clear identifier conflict status; does not merge properties.'
)
DEDUP_NOTICE = (
    'Property deduplication candidate only. Same-tenant evidence similarity is not title proof; '
    'candidates never merge properties, verify claims, clear conflicts, or assert ownership.'
)
DEDUP_REVIEW_NOTICE = (
    'Human deduplication review only. Not a title certificate; does not merge properties; '
    'does not verify claims; does not clear identifier conflict status.'
)
PASSPORT_NOTICE = (
    'Living property passport version only. OYDP-held evidence snapshot; not a title certificate; '
    'not independent legal ownership.'
)
PASSPORT_SHARE_NOTICE = (
    'Selective passport share of OYDP-held evidence only. Not a title certificate; '
    'not independent legal ownership.'
)
PASSPORT_MANIFEST_NOTICE = (
    'Signed passport manifest of OYDP-held evidence references. Not a title certificate; '
    'not governmental attestation.'
)
PASSPORT_LIFECYCLE_NOTICE = (
    'Passport data-rights request only. Not a title change; erasure follows policy and legal holds.'
)
PASSPORT_TIMELINE_NOTICE = (
    'Owner-facing passport timeline of document metadata and lifecycle events with provenance. '
    'OYDP-held evidence links only; not a title certificate.'
)
OWNERSHIP_ACTION_NOTICE = (
    'Ownership action task only. Workspace tracking; does not change legal ownership or title.'
)
OWNERSHIP_ACTION_RULE_NOTICE = (
    'Advisory ownership-action rule only. Not a determination that any filing is legally required; '
    'not ownership transfer.'
)
OWNERSHIP_ACTION_SUGGESTION_NOTICE = (
    'Rule-driven ownership-action suggestion only. Acknowledge source context before creating a task; '
    'suggestions are advisory and do not change legal ownership or title.'
)
NOTIFICATION_NOTICE = (
    'Opted-in ownership-action notification only. Previews omit task title, body, property '
    'label, and evidence. Delivery does not change legal ownership or title.'
)
INVITATION_NOTICE = (
    'Participant invitation only. Acceptance grants scoped workspace access via existing '
    'read/write grants; not membership discovery for other tenants; not legal authority.'
)
EVIDENCE_REQUEST_NOTICE = (
    'Diligence evidence request only. Workspace tracking; submission or review is not legal verification.'
)
EVIDENCE_REQUEST_REVIEW_NOTICE = (
    'Workspace evidence-request review only. Not legal certification or a title conclusion.'
)
CANDIDATE_SEARCH_NOTICE = (
    'Bounded property-candidate search only. Caller-supplied jurisdiction tags required; '
    'automatic geographic scope depends on BB-06. Not title proof; same-looking identifiers '
    'from different authorities stay distinct. Reuse /v1/dedup-candidates for permitted pair review.'
)
CORRECTION_REQUEST_NOTICE = (
    'Correction request/decision lifecycle only. Approved decisions keep original values in '
    'property_corrections history. Not title verification.'
)
EVIDENCE_STATE_NOTICE = (
    'Evidence state projection only. Missing, withdrawn, or disputed signals are not expiry '
    'proof; source effective/expiry dates require BB-06. Claims remain unverified assertions.'
)
CASE_NOTICE = (
    'Transaction case only. Workspace diligence container; not a binding contract, '
    'payment, title certificate, or legal verification.'
)
CASE_COMMENT_NOTICE = 'Case comment only. Threaded workspace note; not legal advice or a binding term.'
CASE_REVIEW_NOTICE = (
    'Case review request only. Professional workspace outcome; not legal certification or a title conclusion.'
)
CASE_OFFER_NOTICE = (
    'Workspace offer version only. Counsel-bounded workspace_intent_only effect; '
    'not a binding contract or payment instruction. Settlement/payment is tracked separately.'
)
CASE_HISTORY_NOTICE = (
    'Consent-filtered case history export. Visibility-scoped audit projection; '
    'not a title certificate or guaranteed complete record.'
)
_PACKET_CAP = 100
_GRAPH_EDGE_CAP = 500
_CONFLICT_CLAIM_CAP = 100
_TRUSTED_SQL = {
    'Export consent required': (403, 'Export consent required'),
    'Source is withdrawn': (422, 'Source is withdrawn'),
    'Identifier resolution required': (422, 'Identifier resolution required'),
    'Invalid identifier': (422, 'Invalid identifier'),
    'Invalid source': (422, 'Invalid source'),
    'Invalid review': (422, 'Invalid review'),
    'Invalid claim': (422, 'Invalid claim'),
    'Invalid attribution': (422, 'Invalid attribution'),
    'Invalid conflict disposition': (422, 'Invalid conflict disposition'),
    'Invalid correction request': (422, 'Invalid correction request'),
    'Invalid correction decision': (422, 'Invalid correction decision'),
    'Open correction request exists': (409, 'Open correction request exists'),
    'Invalid dedup review': (422, 'Invalid dedup review'),
    'Invalid passport version': (422, 'Invalid passport version'),
    'Invalid passport share': (422, 'Invalid passport share'),
    'Invalid passport manifest': (422, 'Invalid passport manifest'),
    'Invalid passport lifecycle request': (422, 'Invalid passport lifecycle request'),
    'Passport hold active': (409, 'Passport hold active'),
    'Invalid ownership action': (422, 'Invalid ownership action'),
    'Invalid ownership action rule': (422, 'Invalid ownership action rule'),
    'Ownership action rule not applicable': (422, 'Ownership action rule not applicable'),
    'Acknowledgment required': (422, 'Acknowledgment required'),
    'Ownership action suggestion already open': (409, 'Ownership action suggestion already open'),
    'Invalid notification preference': (422, 'Invalid notification preference'),
    'Invalid invitation': (422, 'Invalid invitation'),
    'Invalid evidence request': (422, 'Invalid evidence request'),
    'Invalid evidence submission': (422, 'Invalid evidence submission'),
    'Invalid evidence review': (422, 'Invalid evidence review'),
    'Invalid academy lesson': (422, 'Invalid academy lesson'),
    'Invalid academy quiz': (422, 'Invalid academy quiz'),
    'Invalid academy exercise': (422, 'Invalid academy exercise'),
    'Invalid academy completion': (422, 'Invalid academy completion'),
    'Invalid academy certificate': (422, 'Invalid academy certificate'),
    'Academy track incomplete': (409, 'Academy track incomplete'),
    'Academy prerequisites incomplete': (409, 'Academy prerequisites incomplete'),
    'Academy completion already issued': (409, 'Academy completion already issued'),
    'Academy certificate already active': (409, 'Academy certificate already active'),
    'Academy quiz attempts exhausted': (429, 'Academy quiz attempts exhausted'),
    'Invalid transaction case': (422, 'Invalid transaction case'),
    'Invalid case participant': (422, 'Invalid case participant'),
    'Invalid case comment': (422, 'Invalid case comment'),
    'Invalid case review': (422, 'Invalid case review'),
    'Invalid case offer': (422, 'Invalid case offer'),
    'Offer version conflict': (409, 'Offer version conflict'),
    'Case history consent required': (403, 'Case history consent required'),
    'Invalid advisor rule': (422, 'Invalid advisor rule'),
    'Invalid advisor retrieval': (422, 'Invalid advisor retrieval'),
    'Invalid advisor answer': (422, 'Invalid advisor answer'),
    'Advisor rollout gates missing': (422, 'Advisor rollout gates missing'),
    'Advisor rollout thresholds unmet': (409, 'Advisor rollout thresholds unmet'),
    'Invalid academy request': (422, 'Invalid academy request'),
    'Invalid academy track': (422, 'Invalid academy track'),
    'Invalid academy lesson': (422, 'Invalid academy lesson'),
    'Invalid academy exercise': (422, 'Invalid academy exercise'),
    'Unsupported CRS': (422, 'Unsupported CRS'),
    'Unsupported spatial coverage jurisdiction': (422, 'Unsupported spatial coverage jurisdiction'),
    'Missing spatial source metadata': (422, 'Missing spatial source metadata'),
    'Invalid geometry': (422, 'Invalid geometry'),
    'CRS mismatch': (422, 'CRS mismatch'),
    'Spatial layer unavailable': (422, 'Spatial layer unavailable'),
    'Invalid spatial layer': (422, 'Invalid spatial layer'),
    'Invalid proximity radius': (422, 'Invalid proximity radius'),
    'Unsupported distance method': (422, 'Unsupported distance method'),
    'Invalid request': (422, 'Invalid request'),
    'Document not found': (404, 'Document not found'),
    'Cannot revoke the last tenant owner': (409, 'Cannot revoke the last tenant owner'),
}
_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"


def trusted_http_error(exc):
    """Map an allowlisted database refusal. Every other failure stays generic."""
    if getattr(exc, 'sqlstate', None) == 'P0002':
        return HTTPException(404, 'Not found')
    if getattr(exc, 'sqlstate', None) == '40001':
        primary = ''
        diag = getattr(exc, 'diag', None)
        if diag is not None and diag.message_primary:
            primary = str(diag.message_primary).strip()
        mapped = _TRUSTED_SQL.get(primary)
        if mapped is not None:
            return HTTPException(mapped[0], mapped[1])
    primary = ''
    diag = getattr(exc, 'diag', None)
    if diag is not None and diag.message_primary:
        primary = str(diag.message_primary).strip()
    mapped = _TRUSTED_SQL.get(primary)
    if mapped is not None:
        return HTTPException(mapped[0], mapped[1])
    return HTTPException(503, 'Database operation unavailable')


def call_trusted(conn, statement, params):
    try:
        row = conn.execute(statement, params).fetchone()
    except psycopg.Error as exc:
        raise trusted_http_error(exc) from None
    if row is None:
        raise HTTPException(503, 'Database operation unavailable')
    return row


def call_trusted_rows(conn, statement, params):
    try:
        return conn.execute(statement, params).fetchall()
    except psycopg.Error as exc:
        raise trusted_http_error(exc) from None


def creator_gate(conn, property_id, role):
    """Consent and export belong to the creator, and only while that creator can still write."""
    row = readable_property(conn, property_id)
    if row['created_by'] != current_subject(conn):
        raise HTTPException(404, 'Property not found')
    require_writer_role(role)
    return row


class IdentifierCreate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    scheme: Literal['internal', 'survey', 'municipal', 'khata']
    identifier_value: str = Field(min_length=1, max_length=120)
    resolution: Literal['supersede', 'conflict'] | None = None


class IdentifierRecord(BaseModel):
    id: UUID
    tenant_id: UUID
    property_id: UUID
    scheme: Literal['internal', 'survey', 'municipal', 'khata']
    identifier_value: str
    jurisdiction_tag: str
    version: int
    status: Literal['current', 'superseded', 'conflict']
    recorded_by: str
    recorded_at: datetime


class IdentifierResult(IdentifierRecord):
    changed: bool


class IdentifierPage(BaseModel):
    items: list[IdentifierRecord]
    next_cursor: str | None


class SourceCreate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=200)
    origin: Literal['user_supplied', 'professional', 'published_notice']
    jurisdiction: str = Field(min_length=1, max_length=100)


class SourceRecord(BaseModel):
    id: UUID
    tenant_id: UUID
    name: str
    origin: Literal['user_supplied', 'professional', 'published_notice']
    jurisdiction: str
    rights_status: Literal['unknown']
    created_by: str
    created_at: datetime
    withdrawn_at: datetime | None
    withdrawal_reason: str | None


class SourcePage(BaseModel):
    items: list[SourceRecord]
    next_cursor: str | None


class SourceWithdrawal(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    reason: str = Field(min_length=1, max_length=500)


class ReviewCreate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    disposition: Literal['recorded', 'abstained']
    statement: str = Field(min_length=1, max_length=2000)
    source_id: UUID | None = None
    claim_id: UUID | None = None
    document_id: UUID | None = None
    identifier_id: UUID | None = None


class ReviewRecord(BaseModel):
    id: UUID
    tenant_id: UUID
    property_id: UUID
    reviewer_subject: str
    disposition: Literal['recorded', 'abstained']
    statement: str
    source_id: UUID | None
    claim_id: UUID | None = None
    document_id: UUID | None = None
    identifier_id: UUID | None = None
    recorded_at: datetime
    title_effect: Literal['none']


class ReviewPage(BaseModel):
    items: list[ReviewRecord]
    next_cursor: str | None


class ConsentCreate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    purpose: Literal['passport_export', 'case_history_export']


class ConsentRecord(BaseModel):
    id: UUID
    tenant_id: UUID
    property_id: UUID
    subject_id: str
    purpose: Literal['passport_export', 'case_history_export']
    granted_at: datetime
    revoked_at: datetime | None
    changed: bool


class ExportRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')


class PacketClaim(BaseModel):
    id: UUID
    statement: str
    created_by: str
    kind: Literal['user_claim']
    verification_status: Literal['unverified']
    source_id: UUID | None
    recorded_at: datetime


class EvidencePacket(BaseModel):
    property_id: UUID
    title_verified: Literal[False]
    notice: Literal[PACKET_NOTICE]
    claims: list[PacketClaim]
    identifiers: list[IdentifierRecord]
    reviews: list[ReviewRecord]
    documents: list[DocumentRecord]
    sources: list[SourceRecord]


class EvidenceGraphEdge(BaseModel):
    from_kind: Literal['claim', 'document', 'review', 'identifier', 'correction', 'correction_request']
    from_id: UUID
    to_kind: Literal['source', 'claim', 'document', 'identifier', 'property', 'correction']
    to_id: UUID
    relation: Literal[
        'cites_source',
        'attributed_to_claim',
        'attributed_to_source',
        'attributed_to_identifier',
        'cites_claim',
        'cites_document',
        'cites_identifier',
        'supersedes_identifier',
        'conflicts_with_identifier',
        'corrects_property',
        'requests_correction',
        'applies_correction',
    ]


class EvidenceGraph(BaseModel):
    property_id: UUID
    title_verified: Literal[False]
    notice: Literal[GRAPH_NOTICE]
    edges: list[EvidenceGraphEdge]


class EvidenceConflictDispositionCreate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    signal_kind: Literal[
        'identifier_conflict',
        'withdrawn_claim_citation',
        'withdrawn_document_citation',
        'withdrawn_review_citation',
    ]
    signal_id: UUID
    outcome: Literal['noted', 'kept_unresolved']
    reason: str = Field(min_length=1, max_length=500)


class EvidenceConflictDispositionRecord(BaseModel):
    id: UUID
    tenant_id: UUID
    property_id: UUID
    signal_kind: Literal[
        'identifier_conflict',
        'withdrawn_claim_citation',
        'withdrawn_document_citation',
        'withdrawn_review_citation',
    ]
    signal_id: UUID
    outcome: Literal['noted', 'kept_unresolved']
    reason: str
    recorded_by: str
    recorded_at: datetime
    title_effect: Literal['none']
    verification_unchanged: Literal[True]
    notice: Literal[DISPOSITION_NOTICE] = DISPOSITION_NOTICE


class EvidenceConflictDispositionPage(BaseModel):
    items: list[EvidenceConflictDispositionRecord]
    next_cursor: str | None


class EvidenceConflictDispositionAnnotation(BaseModel):
    id: UUID
    signal_kind: Literal[
        'identifier_conflict',
        'withdrawn_claim_citation',
        'withdrawn_document_citation',
        'withdrawn_review_citation',
    ]
    signal_id: UUID
    outcome: Literal['noted', 'kept_unresolved']
    recorded_at: datetime


class EvidenceState(BaseModel):
    code: Literal[
        'unverified_assertion',
        'missing_identifier_scheme',
        'identifier_conflict',
        'withdrawn_source_citation',
        'no_source_citation',
        'open_correction_request',
        'source_expiry_unknown',
    ]
    message: str
    related_kind: Literal['claim', 'identifier', 'document', 'review', 'correction_request', 'property'] | None = None
    related_id: UUID | None = None


class EvidenceConflicts(BaseModel):
    property_id: UUID
    title_verified: Literal[False]
    notice: Literal[CONFLICT_NOTICE]
    evidence_state_notice: Literal[EVIDENCE_STATE_NOTICE] = EVIDENCE_STATE_NOTICE
    unresolved: bool
    open_unverified_claim_count: int
    open_unverified_claim_ids: list[UUID]
    multiple_open_unverified_claims: bool
    identifier_conflicts: list[IdentifierRecord]
    claims_citing_withdrawn_sources: list[UUID]
    documents_citing_withdrawn_sources: list[UUID]
    reviews_citing_withdrawn_sources: list[UUID]
    dispositions: list[EvidenceConflictDispositionAnnotation]
    evidence_states: list[EvidenceState]


class DedupGenerateResult(BaseModel):
    created_count: int
    skipped_existing: int
    considered_pairs: int
    properties_merged: Literal[False]
    title_effect: Literal['none']
    notice: Literal[DEDUP_NOTICE] = DEDUP_NOTICE


class DedupCandidateRecord(BaseModel):
    id: UUID
    tenant_id: UUID
    property_a_id: UUID
    property_b_id: UUID
    match_basis: Literal['shared_identifier', 'normalized_label']
    match_scheme: Literal['', 'internal', 'survey', 'municipal', 'khata']
    match_value_normalized: str
    status: Literal[
        'open',
        'reviewed_keep_separate',
        'reviewed_possible_duplicate',
        'reviewed_needs_more_evidence',
    ]
    generated_by: str
    generated_at: datetime
    properties_merged: Literal[False] = False
    title_effect: Literal['none'] = 'none'
    notice: Literal[DEDUP_NOTICE] = DEDUP_NOTICE


class DedupCandidatePage(BaseModel):
    items: list[DedupCandidateRecord]
    next_cursor: str | None
    notice: Literal[DEDUP_NOTICE] = DEDUP_NOTICE


class DedupEvidenceSide(BaseModel):
    property_id: UUID
    label: str
    jurisdiction: str
    created_by: str
    identifiers: list[IdentifierRecord]


class DedupComparison(BaseModel):
    candidate: DedupCandidateRecord
    property_a: DedupEvidenceSide
    property_b: DedupEvidenceSide
    shared_identifier_values: list[str]
    properties_merged: Literal[False] = False
    title_verified: Literal[False] = False
    notice: Literal[DEDUP_NOTICE] = DEDUP_NOTICE


class DedupReviewCreate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    outcome: Literal['keep_separate', 'flag_possible_duplicate', 'needs_more_evidence']
    reason: str = Field(min_length=1, max_length=500)


class DedupReviewRecord(BaseModel):
    id: UUID
    tenant_id: UUID
    candidate_id: UUID
    outcome: Literal['keep_separate', 'flag_possible_duplicate', 'needs_more_evidence']
    reason: str
    recorded_by: str
    recorded_at: datetime
    candidate_status: Literal[
        'reviewed_keep_separate',
        'reviewed_possible_duplicate',
        'reviewed_needs_more_evidence',
    ]
    properties_merged: Literal[False]
    title_effect: Literal['none']
    verification_unchanged: Literal[True]
    notice: Literal[DEDUP_REVIEW_NOTICE] = DEDUP_REVIEW_NOTICE


class DedupReviewPage(BaseModel):
    items: list[DedupReviewRecord]
    next_cursor: str | None


class PropertyCandidateHit(BaseModel):
    property_id: UUID
    label: str
    jurisdiction: str
    identifier_id: UUID
    scheme: Literal['internal', 'survey', 'municipal', 'khata']
    identifier_value: str
    jurisdiction_tag: str
    identifier_status: Literal['current', 'conflict']
    identifier_version: int
    identifier_recorded_at: datetime
    peer_property_count: int
    ambiguous: bool
    missing_current_identifier: bool
    open_dedup_candidate_id: UUID | None
    title_verified: Literal[False] = False


class PropertyCandidatePage(BaseModel):
    items: list[PropertyCandidateHit]
    next_cursor: str | None
    scheme: Literal['internal', 'survey', 'municipal', 'khata']
    value_normalized: str
    jurisdiction_tag: str
    geographic_scope: Literal['caller_supplied']
    automatic_geo_scope: Literal['blocked_pending_bb06']
    notice: Literal[CANDIDATE_SEARCH_NOTICE] = CANDIDATE_SEARCH_NOTICE


class CorrectionRequestCreate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    label: str = Field(min_length=1, max_length=200)
    jurisdiction: str = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=1, max_length=500)


class CorrectionDecisionCreate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    outcome: Literal['approve', 'reject']
    reason: str = Field(min_length=1, max_length=500)


class CorrectionRequestRecord(BaseModel):
    id: UUID
    tenant_id: UUID
    property_id: UUID
    requested_label: str
    requested_jurisdiction: str
    request_reason: str
    status: Literal['requested', 'approved', 'rejected']
    requested_by: str
    requested_at: datetime
    decided_by: str | None
    decided_at: datetime | None
    decision_reason: str | None
    applied_correction_id: UUID | None
    notice: Literal[CORRECTION_REQUEST_NOTICE] = CORRECTION_REQUEST_NOTICE


class CorrectionRequestPage(BaseModel):
    items: list[CorrectionRequestRecord]
    next_cursor: str | None
    notice: Literal[CORRECTION_REQUEST_NOTICE] = CORRECTION_REQUEST_NOTICE


class AuditRecord(BaseModel):
    event_type: Literal[
        'property.created', 'access.granted', 'access.revoked', 'claim.recorded', 'property.corrected',
        'write.granted', 'write.revoked', 'document.quarantined', 'document.scan_passed', 'document.scan_failed',
        'document.attributed',
        'identifier.recorded', 'identifier.conflict', 'review.recorded', 'consent.recorded', 'consent.revoked',
        'packet.exported', 'diligence.opened', 'diligence.noted', 'diligence.closed',
        'conflict.disposition_recorded',
        'dedup.candidate_recorded', 'dedup.review_recorded',
        'passport.version_recorded',
        'passport.share_created', 'passport.share_revoked', 'passport.manifest_signed',
        'passport.share_retrieved', 'passport.lifecycle_requested', 'passport.lifecycle_held',
        'passport.lifecycle_completed', 'passport.lifecycle_denied', 'passport.erasure_applied',
        'passport.notification_recorded',
        'ownership_action.opened', 'ownership_action.completed', 'ownership_action.cancelled',
        'invitation.created', 'invitation.accepted', 'invitation.rejected', 'invitation.revoked',
        'evidence_request.opened', 'evidence_request.submitted', 'evidence_request.reviewed',
        'evidence_request.closed', 'evidence_request.cancelled',
        'correction.requested', 'correction.approved', 'correction.rejected',
        'case.opened', 'case.transitioned', 'case.closed', 'case.cancelled',
        'case_participant.added', 'case_participant.activated', 'case_participant.revoked',
        'case_participant.replaced', 'case_participant.expired',
        'case_comment.recorded',
        'case_review.requested', 'case_review.completed', 'case_review.cancelled',
        'case_offer.submitted', 'case_offer.countered', 'case_offer.withdrawn',
        'case_offer.accepted', 'case_offer.expired',
        'case_history.exported',
        'spatial.location_recorded', 'spatial.layer_imported', 'spatial.feature_recorded',
        'spatial.export_recorded',
    ]
    actor_subject: str
    recorded_at: datetime
    delivered_at: datetime


class PassportVersionRecord(BaseModel):
    id: UUID
    tenant_id: UUID
    property_id: UUID
    version_number: int
    created_by: str
    created_at: datetime
    consent_id: UUID
    property_label: str
    property_jurisdiction: str
    claim_ids: list[UUID]
    identifier_ids: list[UUID]
    review_ids: list[UUID]
    document_ids: list[UUID]
    source_ids: list[UUID]
    legal_ownership_asserted: Literal[False] = False
    title_verified: Literal[False] = False
    notice: Literal[PASSPORT_NOTICE] = PASSPORT_NOTICE


class PassportVersionPage(BaseModel):
    items: list[PassportVersionRecord]
    next_cursor: str | None
    notice: Literal[PASSPORT_NOTICE] = PASSPORT_NOTICE


class OwnershipActionCreate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=10000)
    assignee_subject: str | None = Field(default=None, min_length=1, max_length=255)
    due_at: AwareDatetime | None = None
    due_timezone: str | None = Field(default=None, min_length=1, max_length=64)


class OwnershipActionComplete(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    completion_note: str = Field(min_length=1, max_length=2000)
    completion_document_id: UUID | None = None


class OwnershipActionRecord(BaseModel):
    id: UUID
    tenant_id: UUID
    property_id: UUID
    title: str
    body: str
    status: Literal['open', 'completed', 'cancelled']
    visible_status: Literal['open', 'due_soon', 'overdue', 'completed', 'cancelled']
    assignee_subject: str | None
    due_at: datetime | None
    due_timezone: str | None
    source_kind: Literal['user_defined', 'rule_suggested']
    created_by: str
    created_at: datetime
    completed_at: datetime | None
    cancelled_at: datetime | None
    completion_note: str | None
    completion_document_id: UUID | None
    ownership_changed: Literal[False] = False
    legal_effect: Literal['none'] = 'none'
    rule_version_id: UUID | None = None
    acknowledgment_text: str | None = None
    acknowledged_at: datetime | None = None
    source_context_snapshot: str | None = None
    source_label_snapshot: str | None = None
    source_url_snapshot: str | None = None
    notice: Literal[OWNERSHIP_ACTION_NOTICE] = OWNERSHIP_ACTION_NOTICE


class OwnershipActionPage(BaseModel):
    items: list[OwnershipActionRecord]
    next_cursor: str | None
    notice: Literal[OWNERSHIP_ACTION_NOTICE] = OWNERSHIP_ACTION_NOTICE


class OwnershipActionRuleCreate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    rule_key: str = Field(min_length=1, max_length=100)
    applicability_jurisdiction: str = Field(min_length=1, max_length=100)
    effective_from: AwareDatetime
    effective_to: AwareDatetime | None = None
    suggested_title: str = Field(min_length=1, max_length=200)
    suggested_body: str = Field(min_length=1, max_length=10000)
    source_label: str = Field(min_length=1, max_length=200)
    source_url: str | None = Field(default=None, min_length=1, max_length=2000)
    source_context: str = Field(min_length=1, max_length=4000)
    acknowledgment_text: str = Field(min_length=1, max_length=1000)


class OwnershipActionRuleWithdraw(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    reason: str = Field(min_length=1, max_length=500)


class OwnershipActionRuleVersionRecord(BaseModel):
    id: UUID
    tenant_id: UUID
    rule_id: UUID
    rule_key: str
    version_number: int
    status: Literal['draft', 'published', 'withdrawn']
    applicability_jurisdiction: str
    effective_from: datetime
    effective_to: datetime | None
    suggested_title: str
    suggested_body: str
    source_label: str
    source_url: str | None
    source_context: str
    acknowledgment_text: str
    mandatory_claim: Literal[False] = False
    legal_effect: Literal['none'] = 'none'
    created_by: str
    created_at: datetime
    published_by: str | None
    published_at: datetime | None
    withdrawn_by: str | None
    withdrawn_at: datetime | None
    withdrawal_reason: str | None
    notice: Literal[OWNERSHIP_ACTION_RULE_NOTICE] = OWNERSHIP_ACTION_RULE_NOTICE


class OwnershipActionRuleVersionPage(BaseModel):
    items: list[OwnershipActionRuleVersionRecord]
    next_cursor: str | None
    notice: Literal[OWNERSHIP_ACTION_RULE_NOTICE] = OWNERSHIP_ACTION_RULE_NOTICE


class OwnershipActionSuggestionRecord(OwnershipActionRuleVersionRecord):
    already_open: bool
    notice: Literal[OWNERSHIP_ACTION_SUGGESTION_NOTICE] = OWNERSHIP_ACTION_SUGGESTION_NOTICE


class OwnershipActionSuggestionPage(BaseModel):
    items: list[OwnershipActionSuggestionRecord]
    notice: Literal[OWNERSHIP_ACTION_SUGGESTION_NOTICE] = OWNERSHIP_ACTION_SUGGESTION_NOTICE


class OwnershipActionSuggestionAccept(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    rule_version_id: UUID
    acknowledgment_text: str = Field(min_length=1, max_length=1000)
    assignee_subject: str | None = Field(default=None, min_length=1, max_length=255)
    due_at: AwareDatetime | None = None


class NotificationPreferenceUpsert(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    channel: Literal['email', 'in_app']
    opted_in: bool
    quiet_start_minute: int | None = Field(default=None, ge=0, le=1439)
    quiet_end_minute: int | None = Field(default=None, ge=0, le=1439)
    timezone: Literal['UTC', 'Asia/Kolkata'] = 'Asia/Kolkata'


class NotificationPreferenceRecord(BaseModel):
    id: UUID
    tenant_id: UUID
    subject_id: str
    channel: Literal['email', 'in_app']
    opted_in: bool
    quiet_start_minute: int | None
    quiet_end_minute: int | None
    timezone: Literal['UTC', 'Asia/Kolkata']
    updated_at: datetime
    notice: Literal[NOTIFICATION_NOTICE] = NOTIFICATION_NOTICE


class NotificationPreferencePage(BaseModel):
    items: list[NotificationPreferenceRecord]
    notice: Literal[NOTIFICATION_NOTICE] = NOTIFICATION_NOTICE


class OwnershipActionNotificationRecord(BaseModel):
    id: UUID
    tenant_id: UUID
    property_id: UUID
    task_id: UUID
    rule_id: UUID
    recipient_subject: str
    channel: Literal['email', 'in_app']
    event_kind: Literal['assignment', 'due_reminder']
    dedupe_key: str
    preview_text: Literal[
        'OYDP workspace task assignment reminder',
        'OYDP workspace task due reminder',
    ]
    status: Literal['pending', 'deferred', 'delivered', 'failed', 'cancelled']
    scheduled_for: datetime
    attempt_count: int
    max_attempts: int
    last_attempt_at: datetime | None
    delivered_at: datetime | None
    cancelled_at: datetime | None
    cancel_reason: Literal[
        'opt_out', 'task_cancelled', 'task_completed', 'assignee_revoked',
        'membership_revoked', 'stale_rule', 'withdrawn_rule', 'duplicate', 'region_unsupported',
    ] | None
    created_at: datetime
    notice: Literal[NOTIFICATION_NOTICE] = NOTIFICATION_NOTICE


class OwnershipActionNotificationPage(BaseModel):
    items: list[OwnershipActionNotificationRecord]
    next_cursor: str | None
    notice: Literal[NOTIFICATION_NOTICE] = NOTIFICATION_NOTICE


class NotificationProcessResult(BaseModel):
    processed: int
    notice: Literal[NOTIFICATION_NOTICE] = NOTIFICATION_NOTICE


class ReminderRuleRecord(BaseModel):
    id: UUID
    tenant_id: UUID
    property_id: UUID
    task_id: UUID
    rule_kind: Literal['assignment', 'due_reminder']
    channel: Literal['email', 'in_app']
    recipient_subject: str
    status: Literal['active', 'withdrawn', 'stale']
    effective_at: datetime
    withdrawn_at: datetime | None
    stale_at: datetime | None
    notice: Literal[NOTIFICATION_NOTICE] = NOTIFICATION_NOTICE


class OwnershipActionInboxPage(BaseModel):
    items: list[OwnershipActionRecord]
    next_cursor: str | None
    scope: Literal['assigned', 'created', 'all']
    notice: Literal[OWNERSHIP_ACTION_NOTICE] = OWNERSHIP_ACTION_NOTICE


class AuditPage(BaseModel):
    items: list[AuditRecord]
    next_cursor: str | None


class DocumentPage(BaseModel):
    items: list[DocumentRecord]
    next_cursor: str | None


def present_review(row):
    return {**row, 'title_effect': 'none'}


def packet_rows(conn, statement, params):
    rows = conn.execute(statement, (*params, _PACKET_CAP + 1)).fetchall()
    if len(rows) > _PACKET_CAP:
        raise HTTPException(422, 'Export packet is too large')
    return rows


@app.post('/v1/properties/{property_id}/identifiers', response_model=IdentifierResult)
def record_identifier(property_id: UUID, payload: IdentifierCreate, access=Depends(authorized_db, scope='function'),
                      mfa=Depends(require_mfa)):
    """Record one identifier. Changing its value or jurisdiction tag requires supersede or conflict."""
    conn, role = access
    writable_property(conn, property_id)
    require_writer_role(role)
    return call_trusted(conn, f"""SELECT * FROM public.record_property_identifier({_TENANT}, %s, %s, %s, %s)""",
                        (property_id, payload.scheme, payload.identifier_value, payload.resolution))


@app.get('/v1/properties/{property_id}/identifiers', response_model=IdentifierPage)
def list_identifiers(property_id: UUID, access=Depends(authorized_db, scope='function'), limit: int = Query(25, ge=1, le=100),
                     cursor: str | None = Query(None, max_length=512)):
    conn, _role = access
    readable_property(conn, property_id)
    scope, at, record_id = cursor_context(conn, 'identifiers', cursor, property_id)
    rows = conn.execute(f"""SELECT id, tenant_id, property_id, scheme, identifier_value, jurisdiction_tag,
        version, status, recorded_by, recorded_at
      FROM property_identifiers
      WHERE property_id=%s AND tenant_id={_TENANT}
        AND (%s::timestamptz IS NULL OR (recorded_at, id)<(%s::timestamptz, %s::uuid))
      ORDER BY recorded_at DESC, id DESC LIMIT %s""",
                        (property_id, at, at, record_id, limit + 1)).fetchall()
    return page_result(rows, limit, scope, 'recorded_at')


@app.post('/v1/sources', status_code=201, response_model=SourceRecord)
def register_source(payload: SourceCreate, access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    """Register a source. The caller cannot choose rights_status; the database keeps it unknown."""
    conn, role = access
    require_writer_role(role)
    return call_trusted(conn, f"""SELECT * FROM public.register_evidence_source({_TENANT}, %s, %s, %s)""",
                        (payload.name, payload.origin, payload.jurisdiction))


@app.get('/v1/sources', response_model=SourcePage)
def list_sources(access=Depends(authorized_db, scope='function'), limit: int = Query(25, ge=1, le=100),
                 cursor: str | None = Query(None, max_length=512)):
    conn, _role = access
    scope, at, record_id = cursor_context(conn, 'sources', cursor)
    rows = conn.execute(f"""SELECT id, tenant_id, name, origin, jurisdiction, rights_status, created_by, created_at,
        withdrawn_at, withdrawal_reason
      FROM evidence_sources
      WHERE tenant_id={_TENANT}
        AND (%s::timestamptz IS NULL OR (created_at, id)<(%s::timestamptz, %s::uuid))
      ORDER BY created_at DESC, id DESC LIMIT %s""",
                        (at, at, record_id, limit + 1)).fetchall()
    return page_result(rows, limit, scope, 'created_at')


@app.post('/v1/sources/{source_id}/withdrawal', response_model=AccessResult)
def withdraw_source(source_id: UUID, payload: SourceWithdrawal, access=Depends(authorized_db, scope='function'),
                    mfa=Depends(require_mfa)):
    conn, role = access
    require_writer_role(role)
    return call_trusted(conn, f"""SELECT public.withdraw_evidence_source({_TENANT}, %s, %s) AS changed""",
                        (source_id, payload.reason))


@app.post('/v1/properties/{property_id}/reviews', status_code=201, response_model=ReviewRecord)
def record_review(property_id: UUID, payload: ReviewCreate, access=Depends(authorized_db, scope='function'),
                  mfa=Depends(require_mfa)):
    """Store a review. Optional source/claim/document/identifier citations stay non-title."""
    conn, role = access
    writable_property(conn, property_id)
    require_writer_role(role)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.record_professional_review({_TENANT}, %s, %s, %s, %s, %s, %s, %s)""",
        (property_id, payload.disposition, payload.statement, payload.source_id, payload.claim_id,
         payload.document_id, payload.identifier_id),
    )
    return present_review(row)


@app.get('/v1/properties/{property_id}/reviews', response_model=ReviewPage)
def list_reviews(property_id: UUID, access=Depends(authorized_db, scope='function'), limit: int = Query(25, ge=1, le=100),
                 cursor: str | None = Query(None, max_length=512)):
    conn, _role = access
    readable_property(conn, property_id)
    scope, at, record_id = cursor_context(conn, 'reviews', cursor, property_id)
    rows = conn.execute(f"""SELECT id, tenant_id, property_id, reviewer_subject, disposition, statement,
        source_id, claim_id, document_id, identifier_id, recorded_at
      FROM professional_reviews
      WHERE property_id=%s AND tenant_id={_TENANT}
        AND (%s::timestamptz IS NULL OR (recorded_at, id)<(%s::timestamptz, %s::uuid))
      ORDER BY recorded_at DESC, id DESC LIMIT %s""",
                        (property_id, at, at, record_id, limit + 1)).fetchall()
    page = page_result(rows, limit, scope, 'recorded_at')
    page['items'] = [present_review(row) for row in page['items']]
    return page


@app.get('/v1/properties/{property_id}/evidence-graph', response_model=EvidenceGraph)
def get_evidence_graph(property_id: UUID, access=Depends(authorized_db, scope='function')):
    """Read-only projection of existing attribution edges. Never asserts title or verification."""
    conn, _role = access
    readable_property(conn, property_id)
    edges: list[dict] = []

    def _add(from_kind, from_id, to_kind, to_id, relation):
        edges.append({
            'from_kind': from_kind,
            'from_id': from_id,
            'to_kind': to_kind,
            'to_id': to_id,
            'relation': relation,
        })
        if len(edges) > _GRAPH_EDGE_CAP:
            raise HTTPException(422, 'Evidence graph is too large')

    for row in conn.execute(
        f"""SELECT id, source_id FROM property_claims
            WHERE property_id=%s AND tenant_id={_TENANT} AND source_id IS NOT NULL
            ORDER BY recorded_at DESC, id DESC LIMIT %s""",
        (property_id, _GRAPH_EDGE_CAP + 1),
    ):
        _add('claim', row['id'], 'source', row['source_id'], 'cites_source')

    for row in conn.execute(
        f"""SELECT id, claim_id, source_id, identifier_id FROM property_documents
            WHERE property_id=%s AND tenant_id={_TENANT}
              AND (claim_id IS NOT NULL OR source_id IS NOT NULL OR identifier_id IS NOT NULL)
            ORDER BY created_at DESC, id DESC LIMIT %s""",
        (property_id, _GRAPH_EDGE_CAP + 1),
    ):
        if row['claim_id'] is not None:
            _add('document', row['id'], 'claim', row['claim_id'], 'attributed_to_claim')
        if row['source_id'] is not None:
            _add('document', row['id'], 'source', row['source_id'], 'attributed_to_source')
        if row['identifier_id'] is not None:
            _add('document', row['id'], 'identifier', row['identifier_id'], 'attributed_to_identifier')

    for row in conn.execute(
        f"""SELECT id, source_id, claim_id, document_id, identifier_id FROM professional_reviews
            WHERE property_id=%s AND tenant_id={_TENANT}
              AND (source_id IS NOT NULL OR claim_id IS NOT NULL
                   OR document_id IS NOT NULL OR identifier_id IS NOT NULL)
            ORDER BY recorded_at DESC, id DESC LIMIT %s""",
        (property_id, _GRAPH_EDGE_CAP + 1),
    ):
        if row['source_id'] is not None:
            _add('review', row['id'], 'source', row['source_id'], 'cites_source')
        if row['claim_id'] is not None:
            _add('review', row['id'], 'claim', row['claim_id'], 'cites_claim')
        if row['document_id'] is not None:
            _add('review', row['id'], 'document', row['document_id'], 'cites_document')
        if row['identifier_id'] is not None:
            _add('review', row['id'], 'identifier', row['identifier_id'], 'cites_identifier')

    for row in conn.execute(
        f"""SELECT id, related_id, status FROM property_identifiers
            WHERE property_id=%s AND tenant_id={_TENANT} AND related_id IS NOT NULL
            ORDER BY recorded_at DESC, id DESC LIMIT %s""",
        (property_id, _GRAPH_EDGE_CAP + 1),
    ):
        relation = 'conflicts_with_identifier' if row['status'] == 'conflict' else 'supersedes_identifier'
        _add('identifier', row['id'], 'identifier', row['related_id'], relation)

    for row in conn.execute(
        f"""SELECT id FROM property_corrections
            WHERE property_id=%s AND tenant_id={_TENANT}
            ORDER BY recorded_at DESC, id DESC LIMIT %s""",
        (property_id, _GRAPH_EDGE_CAP + 1),
    ):
        _add('correction', row['id'], 'property', property_id, 'corrects_property')

    for row in conn.execute(
        f"""SELECT id, applied_correction_id FROM property_correction_requests
            WHERE property_id=%s AND tenant_id={_TENANT}
            ORDER BY requested_at DESC, id DESC LIMIT %s""",
        (property_id, _GRAPH_EDGE_CAP + 1),
    ):
        _add('correction_request', row['id'], 'property', property_id, 'requests_correction')
        if row['applied_correction_id'] is not None:
            _add(
                'correction_request',
                row['id'],
                'correction',
                row['applied_correction_id'],
                'applies_correction',
            )

    return {
        'property_id': property_id,
        'title_verified': False,
        'notice': GRAPH_NOTICE,
        'edges': edges,
    }


@app.get('/v1/properties/{property_id}/evidence-conflicts', response_model=EvidenceConflicts)
def get_evidence_conflicts(property_id: UUID, access=Depends(authorized_db, scope='function')):
    """Surface unresolved evidence signals without adjudicating title or claim truth."""
    conn, _role = access
    readable_property(conn, property_id)
    claim_rows = conn.execute(
        f"""SELECT id FROM property_claims
            WHERE property_id=%s AND tenant_id={_TENANT}
              AND kind='user_claim' AND verification_status='unverified'
            ORDER BY recorded_at DESC, id DESC LIMIT %s""",
        (property_id, _CONFLICT_CLAIM_CAP + 1),
    ).fetchall()
    if len(claim_rows) > _CONFLICT_CLAIM_CAP:
        raise HTTPException(422, 'Evidence conflict set is too large')
    claim_ids = [row['id'] for row in claim_rows]
    identifier_conflicts = conn.execute(
        f"""SELECT id, tenant_id, property_id, scheme, identifier_value, jurisdiction_tag, version, status,
               recorded_by, recorded_at
            FROM property_identifiers
            WHERE property_id=%s AND tenant_id={_TENANT} AND status='conflict'
            ORDER BY recorded_at DESC, id DESC LIMIT %s""",
        (property_id, _PACKET_CAP),
    ).fetchall()
    withdrawn_claim_ids = [
        row['id']
        for row in conn.execute(
            f"""SELECT c.id
                FROM property_claims c
                JOIN evidence_sources s ON s.tenant_id=c.tenant_id AND s.id=c.source_id
                WHERE c.property_id=%s AND c.tenant_id={_TENANT}
                  AND c.kind='user_claim' AND c.verification_status='unverified'
                  AND c.source_id IS NOT NULL AND s.withdrawn_at IS NOT NULL
                ORDER BY c.recorded_at DESC, c.id DESC LIMIT %s""",
            (property_id, _CONFLICT_CLAIM_CAP),
        )
    ]
    withdrawn_document_ids = [
        row['id']
        for row in conn.execute(
            f"""SELECT d.id
                FROM property_documents d
                JOIN evidence_sources s ON s.tenant_id=d.tenant_id AND s.id=d.source_id
                WHERE d.property_id=%s AND d.tenant_id={_TENANT}
                  AND d.source_id IS NOT NULL AND s.withdrawn_at IS NOT NULL
                ORDER BY d.created_at DESC, d.id DESC LIMIT %s""",
            (property_id, _CONFLICT_CLAIM_CAP),
        )
    ]
    withdrawn_review_ids = [
        row['id']
        for row in conn.execute(
            f"""SELECT r.id
                FROM professional_reviews r
                JOIN evidence_sources s ON s.tenant_id=r.tenant_id AND s.id=r.source_id
                WHERE r.property_id=%s AND r.tenant_id={_TENANT}
                  AND r.source_id IS NOT NULL AND s.withdrawn_at IS NOT NULL
                ORDER BY r.recorded_at DESC, r.id DESC LIMIT %s""",
            (property_id, _CONFLICT_CLAIM_CAP),
        )
    ]
    unresolved = (
        len(claim_ids) >= 2
        or bool(identifier_conflicts)
        or bool(withdrawn_claim_ids)
        or bool(withdrawn_document_ids)
        or bool(withdrawn_review_ids)
    )
    dispositions = conn.execute(
        f"""SELECT id, signal_kind, signal_id, outcome, recorded_at
            FROM evidence_conflict_dispositions
            WHERE property_id=%s AND tenant_id={_TENANT}
            ORDER BY recorded_at DESC, id DESC LIMIT %s""",
        (property_id, _PACKET_CAP),
    ).fetchall()
    evidence_states: list[dict] = []
    for claim_id in claim_ids:
        evidence_states.append({
            'code': 'unverified_assertion',
            'message': 'Claim remains an unverified assertion; not title proof.',
            'related_kind': 'claim',
            'related_id': claim_id,
        })
    has_current_identifier = conn.execute(
        f"""SELECT 1 FROM property_identifiers
            WHERE property_id=%s AND tenant_id={_TENANT} AND status='current'
            LIMIT 1""",
        (property_id,),
    ).fetchone()
    if has_current_identifier is None:
        evidence_states.append({
            'code': 'missing_identifier_scheme',
            'message': 'No current jurisdiction-tagged identifier on this property.',
            'related_kind': 'property',
            'related_id': property_id,
        })
    for row in identifier_conflicts:
        evidence_states.append({
            'code': 'identifier_conflict',
            'message': 'Identifier value is disputed against a prior version.',
            'related_kind': 'identifier',
            'related_id': row['id'],
        })
    for claim_id in withdrawn_claim_ids:
        evidence_states.append({
            'code': 'withdrawn_source_citation',
            'message': 'Claim cites a withdrawn source.',
            'related_kind': 'claim',
            'related_id': claim_id,
        })
    for document_id in withdrawn_document_ids:
        evidence_states.append({
            'code': 'withdrawn_source_citation',
            'message': 'Document cites a withdrawn source.',
            'related_kind': 'document',
            'related_id': document_id,
        })
    for review_id in withdrawn_review_ids:
        evidence_states.append({
            'code': 'withdrawn_source_citation',
            'message': 'Review cites a withdrawn source.',
            'related_kind': 'review',
            'related_id': review_id,
        })
    claims_without_source = conn.execute(
        f"""SELECT id FROM property_claims
            WHERE property_id=%s AND tenant_id={_TENANT}
              AND kind='user_claim' AND verification_status='unverified' AND source_id IS NULL
            ORDER BY recorded_at DESC, id DESC LIMIT %s""",
        (property_id, _CONFLICT_CLAIM_CAP),
    ).fetchall()
    for row in claims_without_source:
        evidence_states.append({
            'code': 'no_source_citation',
            'message': 'Unverified claim has no source citation.',
            'related_kind': 'claim',
            'related_id': row['id'],
        })
    open_requests = conn.execute(
        f"""SELECT id FROM property_correction_requests
            WHERE property_id=%s AND tenant_id={_TENANT} AND status='requested'
            ORDER BY requested_at DESC, id DESC LIMIT %s""",
        (property_id, _PACKET_CAP),
    ).fetchall()
    for row in open_requests:
        evidence_states.append({
            'code': 'open_correction_request',
            'message': 'A correction request is awaiting creator decision.',
            'related_kind': 'correction_request',
            'related_id': row['id'],
        })
    evidence_states.append({
        'code': 'source_expiry_unknown',
        'message': 'Source effective and expiry dates are not modeled until BB-06.',
        'related_kind': 'property',
        'related_id': property_id,
    })
    return {
        'property_id': property_id,
        'title_verified': False,
        'notice': CONFLICT_NOTICE,
        'evidence_state_notice': EVIDENCE_STATE_NOTICE,
        'unresolved': unresolved,
        'open_unverified_claim_count': len(claim_ids),
        'open_unverified_claim_ids': claim_ids,
        'multiple_open_unverified_claims': len(claim_ids) >= 2,
        'identifier_conflicts': identifier_conflicts,
        'claims_citing_withdrawn_sources': withdrawn_claim_ids,
        'documents_citing_withdrawn_sources': withdrawn_document_ids,
        'reviews_citing_withdrawn_sources': withdrawn_review_ids,
        'dispositions': dispositions,
        'evidence_states': evidence_states,
    }


def present_conflict_disposition(row):
    return {
        **row,
        'title_effect': 'none',
        'verification_unchanged': True,
        'notice': DISPOSITION_NOTICE,
    }


@app.post(
    '/v1/properties/{property_id}/evidence-conflict-dispositions',
    status_code=201,
    response_model=EvidenceConflictDispositionRecord,
)
def record_evidence_conflict_disposition(
    property_id: UUID,
    payload: EvidenceConflictDispositionCreate,
    access=Depends(authorized_db, scope='function'),
    mfa=Depends(require_mfa),
):
    """Append a human note or keep-unresolved mark. Does not verify claims or clear conflicts."""
    conn, role = access
    writable_property(conn, property_id)
    require_writer_role(role)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.record_evidence_conflict_disposition(
              {_TENANT}, %s, %s, %s, %s, %s)""",
        (property_id, payload.signal_kind, payload.signal_id, payload.outcome, payload.reason),
    )
    return present_conflict_disposition(row)


@app.get(
    '/v1/properties/{property_id}/evidence-conflict-dispositions',
    response_model=EvidenceConflictDispositionPage,
)
def list_evidence_conflict_dispositions(
    property_id: UUID,
    access=Depends(authorized_db, scope='function'),
    limit: int = Query(25, ge=1, le=100),
    cursor: str | None = Query(None, max_length=512),
):
    conn, _role = access
    readable_property(conn, property_id)
    scope, at, record_id = cursor_context(conn, 'conflict_dispositions', cursor, property_id)
    rows = conn.execute(
        f"""SELECT id, tenant_id, property_id, signal_kind, signal_id, outcome, reason,
               recorded_by, recorded_at
            FROM evidence_conflict_dispositions
            WHERE property_id=%s AND tenant_id={_TENANT}
              AND (%s::timestamptz IS NULL OR (recorded_at, id)<(%s::timestamptz, %s::uuid))
            ORDER BY recorded_at DESC, id DESC LIMIT %s""",
        (property_id, at, at, record_id, limit + 1),
    ).fetchall()
    page = page_result(rows, limit, scope, 'recorded_at')
    page['items'] = [present_conflict_disposition(row) for row in page['items']]
    return page


def present_dedup_candidate(row):
    return {
        **row,
        'properties_merged': False,
        'title_effect': 'none',
        'notice': DEDUP_NOTICE,
    }


def present_dedup_review(row):
    return {
        **row,
        'properties_merged': False,
        'title_effect': 'none',
        'verification_unchanged': True,
        'notice': DEDUP_REVIEW_NOTICE,
    }


def load_readable_dedup_candidate(conn, candidate_id):
    row = conn.execute(
        f"""SELECT id, tenant_id, property_a_id, property_b_id, match_basis, match_scheme,
               match_value_normalized, status, generated_by, generated_at
            FROM property_dedup_candidates
            WHERE id=%s AND tenant_id={_TENANT}""",
        (candidate_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(404, 'Not found')
    # Fail closed if either property is not readable under private RLS.
    readable_property(conn, row['property_a_id'])
    readable_property(conn, row['property_b_id'])
    return row


def dedup_evidence_side(conn, property_id):
    prop = readable_property(conn, property_id)
    identifiers = conn.execute(
        f"""SELECT id, tenant_id, property_id, scheme, identifier_value, jurisdiction_tag, version, status,
               recorded_by, recorded_at
            FROM property_identifiers
            WHERE property_id=%s AND tenant_id={_TENANT}
            ORDER BY recorded_at DESC, id DESC LIMIT %s""",
        (property_id, _PACKET_CAP),
    ).fetchall()
    return {
        'property_id': prop['id'],
        'label': prop['label'],
        'jurisdiction': prop['jurisdiction'],
        'created_by': prop['created_by'],
        'identifiers': identifiers,
    }


def present_correction_request(row):
    return {**row, 'notice': CORRECTION_REQUEST_NOTICE}


@app.post(
    '/v1/properties/{property_id}/correction-requests',
    status_code=201,
    response_model=CorrectionRequestRecord,
)
def request_correction(
    property_id: UUID,
    payload: CorrectionRequestCreate,
    access=Depends(authorized_db, scope='function'),
    mfa=Depends(require_mfa),
):
    """Request a label/jurisdiction correction. Decision stays with the property creator."""
    conn, role = access
    writable_property(conn, property_id)
    require_writer_role(role)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.request_property_correction({_TENANT}, %s, %s, %s, %s)""",
        (property_id, payload.label, payload.jurisdiction, payload.reason),
    )
    return present_correction_request(row)


@app.get(
    '/v1/properties/{property_id}/correction-requests',
    response_model=CorrectionRequestPage,
)
def list_correction_requests(
    property_id: UUID,
    access=Depends(authorized_db, scope='function'),
    limit: int = Query(25, ge=1, le=100),
    cursor: str | None = Query(None, max_length=512),
):
    conn, _ = access
    readable_property(conn, property_id)
    scope, at, record_id = cursor_context(conn, 'correction_requests', cursor, property_id)
    rows = conn.execute(
        f"""SELECT id, tenant_id, property_id, requested_label, requested_jurisdiction, request_reason,
               status, requested_by, requested_at, decided_by, decided_at, decision_reason,
               applied_correction_id
            FROM property_correction_requests
            WHERE property_id=%s AND tenant_id={_TENANT}
              AND (%s::timestamptz IS NULL OR (requested_at, id)<(%s::timestamptz, %s::uuid))
            ORDER BY requested_at DESC, id DESC LIMIT %s""",
        (property_id, at, at, record_id, limit + 1),
    ).fetchall()
    page = page_result(rows, limit, scope, 'requested_at')
    page['items'] = [present_correction_request(row) for row in page['items']]
    page['notice'] = CORRECTION_REQUEST_NOTICE
    return page


@app.post(
    '/v1/properties/{property_id}/correction-requests/{request_id}/decision',
    response_model=CorrectionRequestRecord,
)
def decide_correction_request(
    property_id: UUID,
    request_id: UUID,
    payload: CorrectionDecisionCreate,
    access=Depends(authorized_db, scope='function'),
    mfa=Depends(require_mfa),
):
    """Creator-only approve/reject. Approve applies history-preserving correction."""
    conn, role = access
    readable_property(conn, property_id, creator_only=True)
    require_writer_role(role)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.decide_property_correction({_TENANT}, %s, %s, %s, %s)""",
        (property_id, request_id, payload.outcome, payload.reason),
    )
    return present_correction_request(row)


@app.get('/v1/property-candidates', response_model=PropertyCandidatePage)
def search_property_candidates(
    access=Depends(authorized_db, scope='function'),
    scheme: Literal['internal', 'survey', 'municipal', 'khata'] = Query(...),
    value: str = Query(..., min_length=1, max_length=120),
    jurisdiction: str = Query(..., min_length=1, max_length=100),
    limit: int = Query(25, ge=1, le=100),
    cursor: str | None = Query(None, max_length=512),
):
    """Bounded search by normalized jurisdiction-tagged identifiers. Not automatic geo scope."""
    conn, _ = access
    value_normalized = value.strip().lower()
    jurisdiction_tag = jurisdiction.strip()
    if not value_normalized or not jurisdiction_tag:
        raise HTTPException(422, 'Invalid request')
    scope, at, record_id = cursor_context(conn, f'property_candidates:{scheme}', cursor)
    rows = conn.execute(
        f"""SELECT i.id, i.property_id, i.scheme, i.identifier_value, i.jurisdiction_tag, i.status,
               i.version, i.recorded_at, p.label, p.jurisdiction,
               (
                 SELECT COUNT(DISTINCT i2.property_id)::int
                 FROM property_identifiers i2
                 WHERE i2.tenant_id = i.tenant_id
                   AND i2.scheme = i.scheme
                   AND lower(btrim(i2.identifier_value)) = lower(btrim(i.identifier_value))
                   AND lower(btrim(i2.jurisdiction_tag)) = lower(btrim(i.jurisdiction_tag))
                   AND i2.status IN ('current', 'conflict')
               ) AS peer_property_count,
               NOT EXISTS (
                 SELECT 1 FROM property_identifiers cur
                 WHERE cur.tenant_id = i.tenant_id
                   AND cur.property_id = i.property_id
                   AND cur.scheme = i.scheme
                   AND cur.status = 'current'
               ) AS missing_current_identifier,
               (
                 SELECT c.id FROM property_dedup_candidates c
                 WHERE c.tenant_id = i.tenant_id
                   AND c.match_basis = 'shared_identifier'
                   AND c.match_scheme = i.scheme
                   AND c.match_value_normalized = lower(btrim(i.identifier_value))
                   AND (c.property_a_id = i.property_id OR c.property_b_id = i.property_id)
                   AND c.status = 'open'
                   AND EXISTS (
                     SELECT 1
                     FROM property_identifiers other
                     WHERE other.tenant_id = i.tenant_id
                       AND other.property_id = CASE WHEN c.property_a_id = i.property_id
                           THEN c.property_b_id ELSE c.property_a_id END
                       AND other.scheme = i.scheme
                       AND lower(btrim(other.identifier_value)) = lower(btrim(i.identifier_value))
                       AND lower(btrim(other.jurisdiction_tag)) = lower(btrim(i.jurisdiction_tag))
                       AND other.status IN ('current', 'conflict')
                   )
                 ORDER BY c.generated_at DESC, c.id DESC
                 LIMIT 1
               ) AS open_dedup_candidate_id
            FROM property_identifiers i
            JOIN properties p ON p.tenant_id = i.tenant_id AND p.id = i.property_id
            WHERE i.tenant_id = {_TENANT}
              AND i.scheme = %s
              AND lower(btrim(i.identifier_value)) = %s
              AND lower(btrim(i.jurisdiction_tag)) = lower(btrim(%s))
              AND i.status IN ('current', 'conflict')
              AND (%s::timestamptz IS NULL OR (i.recorded_at, i.id)<(%s::timestamptz, %s::uuid))
            ORDER BY i.recorded_at DESC, i.id DESC
            LIMIT %s""",
        (scheme, value_normalized, jurisdiction_tag, at, at, record_id, limit + 1),
    ).fetchall()
    page = page_result(rows, limit, scope, 'recorded_at')
    items = []
    for row in page['items']:
        peer_count = int(row['peer_property_count'] or 0)
        items.append({
            'property_id': row['property_id'],
            'label': row['label'],
            'jurisdiction': row['jurisdiction'],
            'identifier_id': row['id'],
            'scheme': row['scheme'],
            'identifier_value': row['identifier_value'],
            'jurisdiction_tag': row['jurisdiction_tag'],
            'identifier_status': row['status'],
            'identifier_version': row['version'],
            'identifier_recorded_at': row['recorded_at'],
            'peer_property_count': peer_count,
            'ambiguous': peer_count > 1 or row['status'] == 'conflict',
            'missing_current_identifier': bool(row['missing_current_identifier']),
            'open_dedup_candidate_id': row['open_dedup_candidate_id'],
            'title_verified': False,
        })
    return {
        'items': items,
        'next_cursor': page['next_cursor'],
        'scheme': scheme,
        'value_normalized': value_normalized,
        'jurisdiction_tag': jurisdiction_tag,
        'geographic_scope': 'caller_supplied',
        'automatic_geo_scope': 'blocked_pending_bb06',
        'notice': CANDIDATE_SEARCH_NOTICE,
    }


@app.post('/v1/dedup-candidates/generate', response_model=DedupGenerateResult)
def generate_dedup_candidates(access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    """Scan editable same-tenant properties for evidence similarity. Never merges records."""
    conn, role = access
    require_writer_role(role)
    row = call_trusted(conn, f"""SELECT * FROM public.generate_property_dedup_candidates({_TENANT})""", ())
    return {
        **row,
        'properties_merged': False,
        'title_effect': 'none',
        'notice': DEDUP_NOTICE,
    }


@app.get('/v1/dedup-candidates', response_model=DedupCandidatePage)
def list_dedup_candidates(
    access=Depends(authorized_db, scope='function'),
    limit: int = Query(25, ge=1, le=100),
    cursor: str | None = Query(None, max_length=512),
):
    conn, _role = access
    scope, at, record_id = cursor_context(conn, 'dedup_candidates', cursor)
    rows = conn.execute(
        f"""SELECT id, tenant_id, property_a_id, property_b_id, match_basis, match_scheme,
               match_value_normalized, status, generated_by, generated_at
            FROM property_dedup_candidates
            WHERE tenant_id={_TENANT}
              AND (%s::timestamptz IS NULL OR (generated_at, id)<(%s::timestamptz, %s::uuid))
            ORDER BY generated_at DESC, id DESC LIMIT %s""",
        (at, at, record_id, limit + 1),
    ).fetchall()
    page = page_result(rows, limit, scope, 'generated_at')
    page['items'] = [present_dedup_candidate(row) for row in page['items']]
    page['notice'] = DEDUP_NOTICE
    return page


@app.get('/v1/dedup-candidates/{candidate_id}', response_model=DedupComparison)
def compare_dedup_candidate(candidate_id: UUID, access=Depends(authorized_db, scope='function')):
    """Evidence comparison for one candidate. Similarity is not title proof."""
    conn, _role = access
    candidate = present_dedup_candidate(load_readable_dedup_candidate(conn, candidate_id))
    side_a = dedup_evidence_side(conn, candidate['property_a_id'])
    side_b = dedup_evidence_side(conn, candidate['property_b_id'])
    values_a = {
        (row['scheme'], row['identifier_value'].strip().lower())
        for row in side_a['identifiers']
        if row['status'] in ('current', 'conflict')
    }
    values_b = {
        (row['scheme'], row['identifier_value'].strip().lower())
        for row in side_b['identifiers']
        if row['status'] in ('current', 'conflict')
    }
    shared = sorted(f'{scheme}:{value}' for scheme, value in (values_a & values_b))
    return {
        'candidate': candidate,
        'property_a': side_a,
        'property_b': side_b,
        'shared_identifier_values': shared,
        'properties_merged': False,
        'title_verified': False,
        'notice': DEDUP_NOTICE,
    }


@app.post(
    '/v1/dedup-candidates/{candidate_id}/reviews',
    status_code=201,
    response_model=DedupReviewRecord,
)
def record_dedup_review(
    candidate_id: UUID,
    payload: DedupReviewCreate,
    access=Depends(authorized_db, scope='function'),
    mfa=Depends(require_mfa),
):
    """Append a human review. Never merges properties or verifies claims."""
    conn, role = access
    require_writer_role(role)
    load_readable_dedup_candidate(conn, candidate_id)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.record_property_dedup_review({_TENANT}, %s, %s, %s)""",
        (candidate_id, payload.outcome, payload.reason),
    )
    return present_dedup_review(row)


@app.get('/v1/dedup-candidates/{candidate_id}/reviews', response_model=DedupReviewPage)
def list_dedup_reviews(
    candidate_id: UUID,
    access=Depends(authorized_db, scope='function'),
    limit: int = Query(25, ge=1, le=100),
    cursor: str | None = Query(None, max_length=512),
):
    conn, _role = access
    load_readable_dedup_candidate(conn, candidate_id)
    scope, at, record_id = cursor_context(conn, 'dedup_reviews', cursor, candidate_id)
    rows = conn.execute(
        f"""SELECT id, tenant_id, candidate_id, outcome, reason, recorded_by, recorded_at,
               CASE outcome
                 WHEN 'keep_separate' THEN 'reviewed_keep_separate'
                 WHEN 'flag_possible_duplicate' THEN 'reviewed_possible_duplicate'
                 ELSE 'reviewed_needs_more_evidence'
               END AS candidate_status
            FROM property_dedup_reviews
            WHERE candidate_id=%s AND tenant_id={_TENANT}
              AND (%s::timestamptz IS NULL OR (recorded_at, id)<(%s::timestamptz, %s::uuid))
            ORDER BY recorded_at DESC, id DESC LIMIT %s""",
        (candidate_id, at, at, record_id, limit + 1),
    ).fetchall()
    page = page_result(rows, limit, scope, 'recorded_at')
    page['items'] = [present_dedup_review(row) for row in page['items']]
    return page


@app.post('/v1/properties/{property_id}/consents', response_model=ConsentRecord)
def grant_consent(property_id: UUID, payload: ConsentCreate, access=Depends(authorized_db, scope='function'),
                  mfa=Depends(require_mfa)):
    conn, role = access
    creator_gate(conn, property_id, role)
    return call_trusted(conn, f"""SELECT * FROM public.record_property_consent({_TENANT}, %s, %s)""",
                        (property_id, payload.purpose))


@app.delete('/v1/properties/{property_id}/consents', response_model=AccessResult)
def revoke_consent(property_id: UUID, payload: ConsentCreate, access=Depends(authorized_db, scope='function'),
                   mfa=Depends(require_mfa)):
    conn, role = access
    creator_gate(conn, property_id, role)
    return call_trusted(conn, f"""SELECT public.revoke_property_consent({_TENANT}, %s, %s) AS changed""",
                        (property_id, payload.purpose))


@app.post('/v1/properties/{property_id}/exports', response_model=EvidencePacket)
def export_property(property_id: UUID, access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa),
                    payload: ExportRequest | None = None):
    """Build the caller's packet only after the database records a live creator consent."""
    del payload
    conn, role = access
    creator_gate(conn, property_id, role)
    try:
        conn.execute(f"SELECT public.authorize_property_export({_TENANT}, %s)", (property_id,)).fetchone()
    except psycopg.Error as exc:
        raise trusted_http_error(exc) from None
    claims = packet_rows(conn, f"""SELECT id, statement, created_by, kind, verification_status, source_id, recorded_at
      FROM property_claims
      WHERE property_id=%s AND tenant_id={_TENANT}
      ORDER BY recorded_at DESC, id DESC LIMIT %s""", (property_id,))
    for claim in claims:
        if claim['kind'] != 'user_claim' or claim['verification_status'] != 'unverified':
            raise HTTPException(503, 'Database operation unavailable')
    identifiers = packet_rows(conn, f"""SELECT id, tenant_id, property_id, scheme, identifier_value, jurisdiction_tag,
        version, status, recorded_by, recorded_at
      FROM property_identifiers
      WHERE property_id=%s AND tenant_id={_TENANT}
      ORDER BY recorded_at DESC, id DESC LIMIT %s""", (property_id,))
    reviews = [present_review(row) for row in packet_rows(conn, f"""SELECT id, tenant_id, property_id, reviewer_subject,
        disposition, statement, source_id, claim_id, document_id, identifier_id, recorded_at
      FROM professional_reviews
      WHERE property_id=%s AND tenant_id={_TENANT}
      ORDER BY recorded_at DESC, id DESC LIMIT %s""", (property_id,))]
    documents = [document_view(row) for row in packet_rows(conn, f"""SELECT {_DOCUMENT_META}
      FROM property_documents
      WHERE property_id=%s AND tenant_id={_TENANT}
      ORDER BY created_at DESC, id DESC LIMIT %s""", (property_id,))]
    for document in documents:
        document.pop('ciphertext', None)
        document.pop('nonce', None)
    cited_source_ids = {
        *(claim['source_id'] for claim in claims if claim.get('source_id') is not None),
        *(document['source_id'] for document in documents if document.get('source_id') is not None),
        *(review['source_id'] for review in reviews if review.get('source_id') is not None),
    }
    sources = []
    if cited_source_ids:
        sources = packet_rows(
            conn,
            f"""SELECT id, tenant_id, name, origin, jurisdiction, rights_status, created_by, created_at,
                   withdrawn_at, withdrawal_reason
                 FROM evidence_sources
                 WHERE tenant_id={_TENANT} AND id = ANY(%s)
                 ORDER BY created_at DESC, id DESC LIMIT %s""",
            (list(cited_source_ids),),
        )
        for source in sources:
            if source['rights_status'] != 'unknown':
                raise HTTPException(503, 'Database operation unavailable')
    return {
        'property_id': property_id,
        'title_verified': False,
        'notice': PACKET_NOTICE,
        'claims': claims,
        'identifiers': identifiers,
        'reviews': reviews,
        'documents': documents,
        'sources': sources,
    }


@app.get('/v1/properties/{property_id}/documents', response_model=DocumentPage)
def list_documents(property_id: UUID, access=Depends(authorized_db, scope='function'), limit: int = Query(25, ge=1, le=100),
                   cursor: str | None = Query(None, max_length=512)):
    """Metadata only. Ciphertext stays in the database and is not selected."""
    conn, _role = access
    readable_property(conn, property_id)
    scope, at, record_id = cursor_context(conn, 'documents', cursor, property_id)
    rows = conn.execute(f"""SELECT {_DOCUMENT_META} FROM property_documents
      WHERE property_id=%s AND tenant_id={_TENANT}
        AND (%s::timestamptz IS NULL OR (created_at, id)<(%s::timestamptz, %s::uuid))
      ORDER BY created_at DESC, id DESC LIMIT %s""",
                        (property_id, at, at, record_id, limit + 1)).fetchall()
    page = page_result(rows, limit, scope, 'created_at')
    page['items'] = [document_view(row) for row in page['items']]
    return page


@app.get('/v1/properties/{property_id}/audit', response_model=AuditPage)
def list_property_audit(property_id: UUID, access=Depends(authorized_db, scope='function'), limit: int = Query(25, ge=1, le=100),
                        cursor: str | None = Query(None, max_length=512)):
    """Delivered ledger rows for one visible property. The response has no claim text or document bytes."""
    conn, _role = access
    readable_property(conn, property_id)
    scope, at, record_id = cursor_context(conn, 'audit', cursor, property_id)
    rows = conn.execute(f"""SELECT id, event_type, actor_subject, recorded_at, delivered_at
      FROM audit_ledger
      WHERE property_id=%s AND tenant_id={_TENANT}
        AND (%s::timestamptz IS NULL OR (recorded_at, id)<(%s::timestamptz, %s::uuid))
      ORDER BY recorded_at DESC, id DESC LIMIT %s""",
                        (property_id, at, at, record_id, limit + 1)).fetchall()
    return page_result(rows, limit, scope, 'recorded_at')


class RequestCreate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=10000)


class RequestRecord(RequestCreate):
    id: UUID
    tenant_id: UUID
    property_id: UUID
    created_by: str
    status: Literal['open', 'closed']
    created_at: datetime
    closed_at: datetime | None


class RequestPage(BaseModel):
    items: list[RequestRecord]
    next_cursor: str | None


class NoteCreate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    body: str = Field(min_length=1, max_length=10000)


class NoteRecord(NoteCreate):
    id: UUID
    tenant_id: UUID
    property_id: UUID
    request_id: UUID
    created_by: str
    created_at: datetime


class NotePage(BaseModel):
    items: list[NoteRecord]
    next_cursor: str | None


def audit_diligence(conn, tenant_id, property_id, event_type):
    conn.execute("SELECT public.record_diligence_audit(%s, %s, %s)", (tenant_id, property_id, event_type))


@app.post('/v1/properties/{property_id}/requests', status_code=201, response_model=RequestRecord)
def open_request(property_id: UUID, payload: RequestCreate, access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    conn, role = access
    parent = creator_gate(conn, property_id, role)
    try:
        row = conn.execute("""INSERT INTO diligence_requests(tenant_id,property_id,title,body)
          VALUES(%s,%s,%s,%s) RETURNING *""", (parent['tenant_id'], property_id, payload.title, payload.body)).fetchone()
    except (psycopg.errors.InsufficientPrivilege, psycopg.errors.ForeignKeyViolation):
        raise HTTPException(404, 'Property not found') from None
    audit_diligence(conn, parent['tenant_id'], property_id, 'diligence.opened')
    return row


@app.get('/v1/properties/{property_id}/requests', response_model=RequestPage)
def list_requests(property_id: UUID, access=Depends(authorized_db, scope='function'), limit: int = Query(25, ge=1, le=100),
                  cursor: str | None = Query(None, max_length=512)):
    conn, _role = access
    readable_property(conn, property_id)
    scope, at, record_id = cursor_context(conn, 'requests', cursor, property_id)
    rows = conn.execute(f"""SELECT * FROM diligence_requests WHERE property_id=%s AND tenant_id={_TENANT}
      AND (%s::timestamptz IS NULL OR (created_at,id)<(%s::timestamptz,%s::uuid))
      ORDER BY created_at DESC, id DESC LIMIT %s""", (property_id, at, at, record_id, limit + 1)).fetchall()
    return page_result(rows, limit, scope, 'created_at')


@app.post('/v1/properties/{property_id}/requests/{request_id}/notes', status_code=201, response_model=NoteRecord)
def add_note(property_id: UUID, request_id: UUID, payload: NoteCreate, access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    conn, _role = access
    parent = readable_property(conn, property_id)
    try:
        row = conn.execute("""INSERT INTO diligence_notes(tenant_id,property_id,request_id,body)
          VALUES(%s,%s,%s,%s) RETURNING *""", (parent['tenant_id'], property_id, request_id, payload.body)).fetchone()
    except (psycopg.errors.InsufficientPrivilege, psycopg.errors.ForeignKeyViolation):
        raise HTTPException(404, 'Property not found') from None
    audit_diligence(conn, parent['tenant_id'], property_id, 'diligence.noted')
    return row


@app.get('/v1/properties/{property_id}/requests/{request_id}/notes', response_model=NotePage)
def list_notes(property_id: UUID, request_id: UUID, access=Depends(authorized_db, scope='function'), limit: int = Query(25, ge=1, le=100),
               cursor: str | None = Query(None, max_length=512)):
    conn, _role = access
    readable_property(conn, property_id)
    scope, at, record_id = cursor_context(conn, 'notes', cursor, request_id)
    rows = conn.execute(f"""SELECT * FROM diligence_notes WHERE property_id=%s AND request_id=%s AND tenant_id={_TENANT}
      AND (%s::timestamptz IS NULL OR (created_at,id)<(%s::timestamptz,%s::uuid))
      ORDER BY created_at DESC, id DESC LIMIT %s""", (property_id, request_id, at, at, record_id, limit + 1)).fetchall()
    return page_result(rows, limit, scope, 'created_at')


@app.post('/v1/properties/{property_id}/requests/{request_id}/close', response_model=RequestRecord)
def close_request(property_id: UUID, request_id: UUID, access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    conn, role = access
    parent = creator_gate(conn, property_id, role)
    row = conn.execute("""UPDATE diligence_requests SET status='closed', closed_at=clock_timestamp()
      WHERE id=%s AND property_id=%s AND status='open' RETURNING *""", (request_id, property_id)).fetchone()
    if row is None:
        raise HTTPException(404, 'Property not found')
    audit_diligence(conn, parent['tenant_id'], property_id, 'diligence.closed')
    return row

def present_passport_version(row):
    return {
        **row,
        'claim_ids': list(row['claim_ids'] or []),
        'identifier_ids': list(row['identifier_ids'] or []),
        'review_ids': list(row['review_ids'] or []),
        'document_ids': list(row['document_ids'] or []),
        'source_ids': list(row['source_ids'] or []),
        'legal_ownership_asserted': False,
        'title_verified': False,
        'notice': PASSPORT_NOTICE,
    }


def present_ownership_action(row, conn=None):
    visible = row.get('visible_status')
    if visible is None and conn is not None:
        visible = conn.execute(
            'SELECT public.ownership_action_visible_status(%s, %s) AS visible_status',
            (row['status'], row.get('due_at')),
        ).fetchone()['visible_status']
    elif visible is None:
        status = row['status']
        due_at = row.get('due_at')
        if status in ('completed', 'cancelled'):
            visible = status
        elif due_at is not None:
            now = datetime.now(timezone.utc)
            due = due_at if due_at.tzinfo else due_at.replace(tzinfo=timezone.utc)
            if due < now:
                visible = 'overdue'
            elif due <= now + timedelta(hours=48):
                visible = 'due_soon'
            else:
                visible = 'open'
        else:
            visible = 'open'
    return {
        **row,
        'due_timezone': row.get('due_timezone'),
        'visible_status': visible,
        'ownership_changed': False,
        'legal_effect': 'none',
        'rule_version_id': row.get('rule_version_id'),
        'acknowledgment_text': row.get('acknowledgment_text'),
        'acknowledged_at': row.get('acknowledged_at'),
        'source_context_snapshot': row.get('source_context_snapshot'),
        'source_label_snapshot': row.get('source_label_snapshot'),
        'source_url_snapshot': row.get('source_url_snapshot'),
        'notice': OWNERSHIP_ACTION_NOTICE,
    }


def present_ownership_action_rule(row):
    return {
        **row,
        'mandatory_claim': False,
        'legal_effect': 'none',
        'notice': OWNERSHIP_ACTION_RULE_NOTICE,
    }


def present_ownership_action_suggestion(row):
    return {
        **present_ownership_action_rule(row),
        'already_open': bool(row.get('already_open')),
        'notice': OWNERSHIP_ACTION_SUGGESTION_NOTICE,
    }


def present_notification_preference(row):
    return {**row, 'notice': NOTIFICATION_NOTICE}


def present_ownership_notification(row):
    return {**row, 'notice': NOTIFICATION_NOTICE}


def present_reminder_rule(row):
    return {**row, 'notice': NOTIFICATION_NOTICE}


@app.post('/v1/properties/{property_id}/passport-versions', status_code=201, response_model=PassportVersionRecord)
def create_passport_version(property_id: UUID, access=Depends(authorized_db, scope='function'),
                            mfa=Depends(require_mfa)):
    """Append a consented evidence snapshot. Not a title certificate or legal ownership assertion."""
    conn, role = access
    creator_gate(conn, property_id, role)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.record_property_passport_version({_TENANT}, %s)""",
        (property_id,),
    )
    return present_passport_version(row)


@app.get('/v1/properties/{property_id}/passport-versions', response_model=PassportVersionPage)
def list_passport_versions(
    property_id: UUID,
    access=Depends(authorized_db, scope='function'),
    limit: int = Query(25, ge=1, le=100),
    cursor: str | None = Query(None, max_length=512),
):
    conn, _role = access
    readable_property(conn, property_id)
    scope, at, record_id = cursor_context(conn, 'passport_versions', cursor, property_id)
    rows = conn.execute(
        f"""SELECT * FROM property_passport_versions
          WHERE property_id=%s AND tenant_id={_TENANT}
            AND (%s::timestamptz IS NULL OR (created_at, id)<(%s::timestamptz, %s::uuid))
          ORDER BY created_at DESC, id DESC LIMIT %s""",
        (property_id, at, at, record_id, limit + 1),
    ).fetchall()
    page = page_result(rows, limit, scope, 'created_at')
    page['items'] = [present_passport_version(row) for row in page['items']]
    page['notice'] = PASSPORT_NOTICE
    return page


@app.get('/v1/properties/{property_id}/passport-versions/{version_id}', response_model=PassportVersionRecord)
def get_passport_version(property_id: UUID, version_id: UUID, access=Depends(authorized_db, scope='function')):
    conn, _role = access
    readable_property(conn, property_id)
    row = conn.execute(
        f"""SELECT * FROM property_passport_versions
          WHERE id=%s AND property_id=%s AND tenant_id={_TENANT}""",
        (version_id, property_id),
    ).fetchone()
    if row is None:
        raise HTTPException(404, 'Not found')
    return present_passport_version(row)


def enqueue_task_notifications(conn, property_id: UUID, task_id: UUID) -> None:
    call_trusted(
        conn,
        f"""SELECT public.enqueue_ownership_action_notifications({_TENANT}, %s, %s) AS enqueued""",
        (property_id, task_id),
    )


class PassportShareCreate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    passport_version_id: UUID
    recipient_subject: str = Field(min_length=1, max_length=255)
    purpose: Literal['diligence_review', 'lender_packet', 'professional_advice', 'owner_archive']
    selected_fields: list[Literal[
        'property_label', 'property_jurisdiction', 'claims', 'identifiers',
        'reviews', 'documents', 'sources', 'scan_state',
    ]] = Field(min_length=1, max_length=8)
    selected_claim_ids: list[UUID] = Field(default_factory=list, max_length=100)
    selected_identifier_ids: list[UUID] = Field(default_factory=list, max_length=100)
    selected_review_ids: list[UUID] = Field(default_factory=list, max_length=100)
    selected_document_ids: list[UUID] = Field(default_factory=list, max_length=100)
    selected_source_ids: list[UUID] = Field(default_factory=list, max_length=100)
    valid_until: AwareDatetime


class PassportManifestRecord(BaseModel):
    id: UUID
    tenant_id: UUID
    property_id: UUID
    share_id: UUID
    manifest_schema: Literal['oydp.passport.manifest.v1']
    key_id: str
    report_date: date
    canonical_json: str
    digest: str
    signature: str
    verification_instructions: str
    evidence_scope: Literal['oydp_held_evidence'] = 'oydp_held_evidence'
    created_at: datetime
    legal_ownership_asserted: Literal[False] = False
    title_verified: Literal[False] = False
    notice: Literal[PASSPORT_MANIFEST_NOTICE] = PASSPORT_MANIFEST_NOTICE


class PassportShareRecord(BaseModel):
    id: UUID
    tenant_id: UUID
    property_id: UUID
    passport_version_id: UUID
    recipient_subject: str
    purpose: Literal['diligence_review', 'lender_packet', 'professional_advice', 'owner_archive']
    selected_fields: list[str]
    selected_claim_ids: list[UUID]
    selected_identifier_ids: list[UUID]
    selected_review_ids: list[UUID]
    selected_document_ids: list[UUID]
    selected_source_ids: list[UUID]
    consent_id: UUID
    valid_from: datetime
    valid_until: datetime
    created_by: str
    created_at: datetime
    revoked_at: datetime | None
    revoked_by: str | None
    retrieval_count: int
    last_retrieved_at: datetime | None
    retrieval_token: str | None = None
    status: Literal['active', 'revoked', 'expired']
    manifest: PassportManifestRecord | None = None
    legal_ownership_asserted: Literal[False] = False
    title_verified: Literal[False] = False
    notice: Literal[PASSPORT_SHARE_NOTICE] = PASSPORT_SHARE_NOTICE


class PassportSharePage(BaseModel):
    items: list[PassportShareRecord]
    next_cursor: str | None
    notice: Literal[PASSPORT_SHARE_NOTICE] = PASSPORT_SHARE_NOTICE


class PassportRetrieveRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    retrieval_token: str = Field(min_length=16, max_length=128)


class PassportRetrievePackage(BaseModel):
    share: PassportShareRecord
    manifest: PassportManifestRecord
    property_label: str | None = None
    property_jurisdiction: str | None = None
    claims: list[dict] = Field(default_factory=list)
    identifiers: list[dict] = Field(default_factory=list)
    reviews: list[dict] = Field(default_factory=list)
    documents: list[dict] = Field(default_factory=list)
    sources: list[dict] = Field(default_factory=list)
    old_export_policy: Literal[
        'fresh_retrieval_blocked_after_revoke_or_expiry; prior recipient copies are not re-issued'
    ] = 'fresh_retrieval_blocked_after_revoke_or_expiry; prior recipient copies are not re-issued'
    legal_ownership_asserted: Literal[False] = False
    title_verified: Literal[False] = False
    notice: Literal[PASSPORT_SHARE_NOTICE] = PASSPORT_SHARE_NOTICE


class PassportManifestVerifyRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    key_id: str = Field(min_length=1, max_length=64)
    canonical_json: str = Field(min_length=1, max_length=200000)
    digest: str = Field(min_length=64, max_length=64)
    signature: str = Field(min_length=64, max_length=256)


class PassportManifestVerifyResult(BaseModel):
    valid: bool
    digest_matches: bool
    signature_valid: bool
    known_key: bool
    evidence_scope: Literal['oydp_held_evidence'] = 'oydp_held_evidence'
    notice: Literal[PASSPORT_MANIFEST_NOTICE] = PASSPORT_MANIFEST_NOTICE


class PassportSigningKeyRecord(BaseModel):
    key_id: str
    algorithm: Literal['Ed25519']
    public_key: str
    evidence_scope: Literal['oydp_held_evidence'] = 'oydp_held_evidence'
    notice: str


class PassportLifecycleCreate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    request_kind: Literal['access', 'deletion', 'hold']
    reason: str = Field(min_length=1, max_length=2000)
    hold_until: AwareDatetime | None = None


class PassportLifecycleDecide(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    decision: Literal['complete', 'deny', 'cancel']
    decision_note: str = Field(min_length=1, max_length=2000)


class PassportLifecycleRecord(BaseModel):
    id: UUID
    tenant_id: UUID
    property_id: UUID
    request_kind: Literal['access', 'deletion', 'hold']
    status: Literal['open', 'held', 'completed', 'denied', 'cancelled']
    reason: str
    created_by: str
    created_at: datetime
    hold_until: datetime | None
    decision_note: str | None
    decided_by: str | None
    decided_at: datetime | None
    active_shares_revoked: int | None
    ciphertext_cleared: int | None
    indices_retained: Literal[True] = True
    backup_policy: Literal[
        'retain_encrypted_backup_until_policy_window',
        'no_eligible_erasure_under_hold',
        'erasure_applied_primary_store',
    ]
    legal_ownership_asserted: Literal[False] = False
    notice: Literal[PASSPORT_LIFECYCLE_NOTICE] = PASSPORT_LIFECYCLE_NOTICE


class PassportLifecyclePage(BaseModel):
    items: list[PassportLifecycleRecord]
    next_cursor: str | None
    notice: Literal[PASSPORT_LIFECYCLE_NOTICE] = PASSPORT_LIFECYCLE_NOTICE


class PassportTimelineEvent(BaseModel):
    occurred_at: datetime
    event_type: str
    actor_subject: str | None = None
    summary: str
    passport_version_id: UUID | None = None
    passport_version_number: int | None = None
    parent_version_number: int | None = None
    document_id: UUID | None = None
    document_scan_state: str | None = None
    document_sha256: str | None = None
    bytes_erased_at: datetime | None = None
    share_id: UUID | None = None
    lifecycle_request_id: UUID | None = None
    consent_id: UUID | None = None
    evidence_document_ids: list[UUID] = Field(default_factory=list)
    provenance: str


class PassportTimelinePage(BaseModel):
    items: list[PassportTimelineEvent]
    next_cursor: str | None = None
    notice: Literal[PASSPORT_TIMELINE_NOTICE] = PASSPORT_TIMELINE_NOTICE


class PassportNotificationRecord(BaseModel):
    id: UUID
    tenant_id: UUID
    property_id: UUID
    audience_subject: str
    event_kind: str
    body: str
    share_id: UUID | None
    lifecycle_request_id: UUID | None
    created_at: datetime
    read_at: datetime | None


class PassportNotificationPage(BaseModel):
    items: list[PassportNotificationRecord]
    next_cursor: str | None


def _share_status(row) -> str:
    if row.get('revoked_at') is not None:
        return 'revoked'
    until = row['valid_until']
    if until.tzinfo is None:
        until = until.replace(tzinfo=timezone.utc)
    if until <= datetime.now(timezone.utc):
        return 'expired'
    return 'active'


def present_passport_manifest(row):
    return {
        'id': row['id'],
        'tenant_id': row['tenant_id'],
        'property_id': row['property_id'],
        'share_id': row['share_id'],
        'manifest_schema': row['manifest_schema'],
        'key_id': row['key_id'],
        'report_date': row['report_date'],
        'canonical_json': row['canonical_json'],
        'digest': bytes(row['digest']).hex(),
        'signature': bytes(row['signature']).hex(),
        'verification_instructions': row['verification_instructions'],
        'evidence_scope': 'oydp_held_evidence',
        'created_at': row['created_at'],
        'legal_ownership_asserted': False,
        'title_verified': False,
        'notice': PASSPORT_MANIFEST_NOTICE,
    }


def present_passport_share(row, token: str | None = None, manifest=None):
    return {
        'id': row['id'],
        'tenant_id': row['tenant_id'],
        'property_id': row['property_id'],
        'passport_version_id': row['passport_version_id'],
        'recipient_subject': row['recipient_subject'],
        'purpose': row['purpose'],
        'selected_fields': list(row['selected_fields'] or []),
        'selected_claim_ids': list(row['selected_claim_ids'] or []),
        'selected_identifier_ids': list(row['selected_identifier_ids'] or []),
        'selected_review_ids': list(row['selected_review_ids'] or []),
        'selected_document_ids': list(row['selected_document_ids'] or []),
        'selected_source_ids': list(row['selected_source_ids'] or []),
        'consent_id': row['consent_id'],
        'valid_from': row['valid_from'],
        'valid_until': row['valid_until'],
        'created_by': row['created_by'],
        'created_at': row['created_at'],
        'revoked_at': row['revoked_at'],
        'revoked_by': row['revoked_by'],
        'retrieval_count': row['retrieval_count'],
        'last_retrieved_at': row['last_retrieved_at'],
        'retrieval_token': token,
        'status': _share_status(row),
        'manifest': manifest,
        'legal_ownership_asserted': False,
        'title_verified': False,
        'notice': PASSPORT_SHARE_NOTICE,
    }


def present_passport_lifecycle(row):
    return {
        **{k: row[k] for k in (
            'id', 'tenant_id', 'property_id', 'request_kind', 'status', 'reason',
            'created_by', 'created_at', 'hold_until', 'decision_note', 'decided_by',
            'decided_at', 'active_shares_revoked', 'ciphertext_cleared', 'backup_policy',
        )},
        'indices_retained': True,
        'legal_ownership_asserted': False,
        'notice': PASSPORT_LIFECYCLE_NOTICE,
    }


def passport_token_hash(token: str) -> bytes:
    return hashlib.sha256(token.encode('utf-8')).digest()


@app.get('/v1/properties/{property_id}/passport-timeline', response_model=PassportTimelinePage)
def list_passport_timeline(
    property_id: UUID,
    access=Depends(authorized_db, scope='function'),
    limit: int = Query(50, ge=1, le=100),
):
    """Owner-facing dated record of document metadata and passport lifecycle events."""
    conn, _role = access
    readable_property(conn, property_id)
    versions = {
        row['id']: row
        for row in conn.execute(
            f"""SELECT id, version_number, created_at, created_by, consent_id, document_ids
                FROM property_passport_versions
                WHERE property_id=%s AND tenant_id={_TENANT}""",
            (property_id,),
        ).fetchall()
    }
    version_by_number = {row['version_number']: row for row in versions.values()}
    documents = {
        row['id']: row
        for row in conn.execute(
            f"""SELECT {_DOCUMENT_META} FROM property_documents
                WHERE property_id=%s AND tenant_id={_TENANT}""",
            (property_id,),
        ).fetchall()
    }
    shares = {
        row['id']: row
        for row in conn.execute(
            f"""SELECT id, created_at, created_by, recipient_subject, passport_version_id, revoked_at
                FROM property_passport_shares
                WHERE property_id=%s AND tenant_id={_TENANT}""",
            (property_id,),
        ).fetchall()
    }
    lifecycle = {
        row['id']: row
        for row in conn.execute(
            f"""SELECT id, created_at, created_by, request_kind, status, decided_at
                FROM property_passport_lifecycle_requests
                WHERE property_id=%s AND tenant_id={_TENANT}""",
            (property_id,),
        ).fetchall()
    }
    audit_rows = conn.execute(
        f"""SELECT id, event_type, actor_subject, created_at, document_id, consent_id, target_subject
            FROM property_audit_events
            WHERE property_id=%s AND tenant_id={_TENANT}
              AND event_type IN (
                'document.quarantined','document.scan_passed','document.scan_failed',
                'document.attributed','consent.recorded','consent.revoked','packet.exported',
                'passport.version_recorded','passport.share_created','passport.share_revoked',
                'passport.manifest_signed','passport.share_retrieved','passport.lifecycle_requested',
                'passport.lifecycle_held','passport.lifecycle_completed','passport.lifecycle_denied',
                'passport.erasure_applied','passport.notification_recorded')
            ORDER BY created_at DESC, id DESC
            LIMIT %s""",
        (property_id, limit),
    ).fetchall()
    items = []
    for row in audit_rows:
        event_type = row['event_type']
        occurred_at = row['created_at']
        doc = documents.get(row['document_id']) if row['document_id'] else None
        version = None
        parent_version = None
        share_id = None
        life_id = None
        if event_type == 'passport.version_recorded':
            for candidate in versions.values():
                if candidate['consent_id'] == row['consent_id'] and candidate['created_by'] == row['actor_subject']:
                    if version is None or abs((candidate['created_at'] - occurred_at).total_seconds()) < abs((version['created_at'] - occurred_at).total_seconds()):
                        version = candidate
            if version is not None:
                parent_version = version_by_number.get(version['version_number'] - 1)
        if event_type in {'passport.share_created', 'passport.share_revoked', 'passport.share_retrieved'}:
            for sid, share in shares.items():
                if share['recipient_subject'] == row['target_subject'] or share['created_by'] == row['actor_subject']:
                    if abs((share['created_at'] - occurred_at).total_seconds()) < 5 or (
                        share.get('revoked_at') and abs((share['revoked_at'] - occurred_at).total_seconds()) < 5
                    ):
                        share_id = sid
                        version = versions.get(share['passport_version_id'])
                        break
        if event_type.startswith('passport.lifecycle') or event_type == 'passport.erasure_applied':
            for lid, life in lifecycle.items():
                stamp = life['decided_at'] or life['created_at']
                if abs((stamp - occurred_at).total_seconds()) < 5 and life['created_by'] == row['actor_subject']:
                    life_id = lid
                    break
        evidence_docs = []
        if version is not None:
            evidence_docs = list(version.get('document_ids') or [])
        elif doc is not None:
            evidence_docs = [doc['id']]
        summary = event_type.replace('.', ' ')
        if doc is not None:
            summary = f"{event_type} document scan_state={doc['scan_state']}"
        if version is not None:
            summary = f"{event_type} passport version {version['version_number']}"
        items.append({
            'occurred_at': occurred_at,
            'event_type': event_type,
            'actor_subject': row['actor_subject'],
            'summary': summary,
            'passport_version_id': None if version is None else version['id'],
            'passport_version_number': None if version is None else version['version_number'],
            'parent_version_number': None if parent_version is None else parent_version['version_number'],
            'document_id': None if doc is None else doc['id'],
            'document_scan_state': None if doc is None else doc['scan_state'],
            'document_sha256': None if doc is None else bytes(doc['sha256']).hex(),
            'bytes_erased_at': None if doc is None else doc.get('ciphertext_erased_at'),
            'share_id': share_id,
            'lifecycle_request_id': life_id,
            'consent_id': row['consent_id'],
            'evidence_document_ids': evidence_docs,
            'provenance': 'property_audit_events+passport_lineage',
        })
    return {'items': items, 'next_cursor': None, 'notice': PASSPORT_TIMELINE_NOTICE}


@app.post('/v1/properties/{property_id}/passport-shares', status_code=201, response_model=PassportShareRecord)
def create_passport_share_route(property_id: UUID, payload: PassportShareCreate,
                                access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    conn, role = access
    creator_gate(conn, property_id, role)
    try:
        signing_key = load_active_signing_key()
    except PassportSigningUnavailable:
        raise HTTPException(503, 'Passport signing unavailable') from None
    plaintext = secrets.token_urlsafe(32)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.create_passport_share(
          {_TENANT}, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
        (
            property_id, payload.passport_version_id, payload.recipient_subject, payload.purpose,
            list(payload.selected_fields), payload.selected_claim_ids, payload.selected_identifier_ids,
            payload.selected_review_ids, payload.selected_document_ids, payload.selected_source_ids,
            payload.valid_until, passport_token_hash(plaintext),
        ),
    )
    version = conn.execute(
        f"""SELECT * FROM property_passport_versions
            WHERE id=%s AND property_id=%s AND tenant_id={_TENANT}""",
        (payload.passport_version_id, property_id),
    ).fetchone()
    if version is None:
        raise HTTPException(503, 'Database operation unavailable')
    fields = set(payload.selected_fields)
    label = version['property_label'] if 'property_label' in fields else None
    jurisdiction = version['property_jurisdiction'] if 'property_jurisdiction' in fields else None
    scan_states = {}
    if payload.selected_document_ids:
        docs = conn.execute(
            f"""SELECT id, scan_state FROM property_documents
                WHERE property_id=%s AND tenant_id={_TENANT} AND id = ANY(%s)""",
            (property_id, payload.selected_document_ids),
        ).fetchall()
        if 'scan_state' in fields or 'documents' in fields:
            scan_states = {str(doc['id']): doc['scan_state'] for doc in docs}
    report_date = datetime.now(timezone.utc).date()
    manifest_payload = build_manifest_payload(
        share_id=str(row['id']),
        property_id=str(property_id),
        passport_version_id=str(payload.passport_version_id),
        version_number=version['version_number'],
        recipient_subject=payload.recipient_subject,
        purpose=payload.purpose,
        selected_fields=list(payload.selected_fields),
        selected_claim_ids=[str(x) for x in payload.selected_claim_ids],
        selected_identifier_ids=[str(x) for x in payload.selected_identifier_ids],
        selected_review_ids=[str(x) for x in payload.selected_review_ids],
        selected_document_ids=[str(x) for x in payload.selected_document_ids],
        selected_source_ids=[str(x) for x in payload.selected_source_ids],
        valid_from=row['valid_from'],
        valid_until=row['valid_until'],
        report_date=report_date,
        key_id=signing_key.key_id,
        property_label=label,
        property_jurisdiction=jurisdiction,
        document_scan_states=scan_states,
    )
    canonical = canonical_manifest_json(manifest_payload)
    digest = digest_canonical(canonical)
    signature = sign_digest(signing_key.private_key, digest)
    manifest_row = call_trusted(
        conn,
        f"""SELECT * FROM public.record_passport_manifest(
          {_TENANT}, %s, %s, %s, %s, %s, %s, %s, %s)""",
        (
            property_id, row['id'], signing_key.key_id, report_date, canonical, digest, signature,
            VERIFICATION_INSTRUCTIONS,
        ),
    )
    return present_passport_share(row, token=plaintext, manifest=present_passport_manifest(manifest_row))


@app.get('/v1/properties/{property_id}/passport-shares', response_model=PassportSharePage)
def list_passport_shares(
    property_id: UUID,
    access=Depends(authorized_db, scope='function'),
    limit: int = Query(25, ge=1, le=100),
    cursor: str | None = Query(None, max_length=512),
):
    conn, _role = access
    readable_property(conn, property_id)
    scope, at, record_id = cursor_context(conn, 'passport_shares', cursor, property_id)
    rows = conn.execute(
        f"""SELECT * FROM property_passport_shares
          WHERE property_id=%s AND tenant_id={_TENANT}
            AND (%s::timestamptz IS NULL OR (created_at, id)<(%s::timestamptz, %s::uuid))
          ORDER BY created_at DESC, id DESC LIMIT %s""",
        (property_id, at, at, record_id, limit + 1),
    ).fetchall()
    page = page_result(rows, limit, scope, 'created_at')
    items = []
    for row in page['items']:
        manifest = conn.execute(
            f"""SELECT * FROM property_passport_manifests
                WHERE share_id=%s AND property_id=%s AND tenant_id={_TENANT}""",
            (row['id'], property_id),
        ).fetchone()
        items.append(present_passport_share(
            row, manifest=None if manifest is None else present_passport_manifest(manifest),
        ))
    page['items'] = items
    page['notice'] = PASSPORT_SHARE_NOTICE
    return page


@app.post('/v1/properties/{property_id}/passport-shares/{share_id}/revoke', response_model=PassportShareRecord)
def revoke_passport_share_route(property_id: UUID, share_id: UUID,
                                access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    conn, role = access
    creator_gate(conn, property_id, role)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.revoke_passport_share({_TENANT}, %s, %s)""",
        (property_id, share_id),
    )
    manifest = conn.execute(
        f"""SELECT * FROM property_passport_manifests
            WHERE share_id=%s AND property_id=%s AND tenant_id={_TENANT}""",
        (share_id, property_id),
    ).fetchone()
    return present_passport_share(
        row, manifest=None if manifest is None else present_passport_manifest(manifest),
    )


@app.post('/v1/passport-shares/{share_id}/retrieve', response_model=PassportRetrievePackage)
def retrieve_passport_share_route(share_id: UUID, payload: PassportRetrieveRequest,
                                  access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    conn, _role = access
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.retrieve_passport_share({_TENANT}, %s, %s)""",
        (share_id, passport_token_hash(payload.retrieval_token)),
    )
    packed = call_trusted(
        conn,
        f"""SELECT * FROM public.read_passport_share_package({_TENANT}, %s)""",
        (share_id,),
    )
    manifest = {
        **packed['manifest'],
        'legal_ownership_asserted': False,
        'title_verified': False,
        'notice': PASSPORT_MANIFEST_NOTICE,
        'evidence_scope': 'oydp_held_evidence',
    }
    reviews = [present_review(item) for item in (packed['reviews'] or [])]
    return {
        'share': present_passport_share(row, manifest=manifest),
        'manifest': manifest,
        'property_label': packed['property_label'],
        'property_jurisdiction': packed['property_jurisdiction'],
        'claims': list(packed['claims'] or []),
        'identifiers': list(packed['identifiers'] or []),
        'reviews': reviews,
        'documents': list(packed['documents'] or []),
        'sources': list(packed['sources'] or []),
        'old_export_policy': 'fresh_retrieval_blocked_after_revoke_or_expiry; prior recipient copies are not re-issued',
        'legal_ownership_asserted': False,
        'title_verified': False,
        'notice': PASSPORT_SHARE_NOTICE,
    }


@app.post('/v1/passport-manifests/verify', response_model=PassportManifestVerifyResult)
def verify_passport_manifest(payload: PassportManifestVerifyRequest):
    """Confirm digest and Ed25519 signature for an OYDP-held evidence manifest."""
    try:
        digest = bytes.fromhex(payload.digest)
        signature = bytes.fromhex(payload.signature)
    except ValueError:
        raise HTTPException(422, 'Invalid request') from None
    if len(digest) != 32:
        raise HTTPException(422, 'Invalid request')
    import hmac as _hmac
    expected = digest_canonical(payload.canonical_json)
    digest_matches = _hmac.compare_digest(expected, digest)
    known = public_key_record(payload.key_id) is not None
    signature_valid = False
    if known and digest_matches:
        signature_valid = verify_manifest_signature(
            key_id=payload.key_id, digest=digest, signature=signature,
        )
    return {
        'valid': bool(digest_matches and signature_valid and known),
        'digest_matches': bool(digest_matches),
        'signature_valid': bool(signature_valid),
        'known_key': bool(known),
        'evidence_scope': 'oydp_held_evidence',
        'notice': PASSPORT_MANIFEST_NOTICE,
    }


@app.get('/v1/passport-signing-keys/{key_id}', response_model=PassportSigningKeyRecord)
def get_passport_signing_key(key_id: str):
    record = public_key_record(key_id)
    if record is None:
        raise HTTPException(404, 'Not found')
    return record


@app.post('/v1/properties/{property_id}/passport-lifecycle-requests', status_code=201,
          response_model=PassportLifecycleRecord)
def open_passport_lifecycle(property_id: UUID, payload: PassportLifecycleCreate,
                            access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    conn, role = access
    creator_gate(conn, property_id, role)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.open_passport_lifecycle_request({_TENANT}, %s, %s, %s, %s)""",
        (property_id, payload.request_kind, payload.reason, payload.hold_until),
    )
    return present_passport_lifecycle(row)


@app.get('/v1/properties/{property_id}/passport-lifecycle-requests', response_model=PassportLifecyclePage)
def list_passport_lifecycle(
    property_id: UUID,
    access=Depends(authorized_db, scope='function'),
    limit: int = Query(25, ge=1, le=100),
    cursor: str | None = Query(None, max_length=512),
):
    conn, _role = access
    readable_property(conn, property_id)
    scope, at, record_id = cursor_context(conn, 'passport_lifecycle', cursor, property_id)
    rows = conn.execute(
        f"""SELECT * FROM property_passport_lifecycle_requests
          WHERE property_id=%s AND tenant_id={_TENANT}
            AND (%s::timestamptz IS NULL OR (created_at, id)<(%s::timestamptz, %s::uuid))
          ORDER BY created_at DESC, id DESC LIMIT %s""",
        (property_id, at, at, record_id, limit + 1),
    ).fetchall()
    page = page_result(rows, limit, scope, 'created_at')
    page['items'] = [present_passport_lifecycle(row) for row in page['items']]
    page['notice'] = PASSPORT_LIFECYCLE_NOTICE
    return page


@app.post('/v1/properties/{property_id}/passport-lifecycle-requests/{request_id}/decide',
          response_model=PassportLifecycleRecord)
def decide_passport_lifecycle(property_id: UUID, request_id: UUID, payload: PassportLifecycleDecide,
                              access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    conn, role = access
    creator_gate(conn, property_id, role)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.decide_passport_lifecycle_request({_TENANT}, %s, %s, %s, %s)""",
        (property_id, request_id, payload.decision, payload.decision_note),
    )
    return present_passport_lifecycle(row)


@app.get('/v1/passport-notifications', response_model=PassportNotificationPage)
def list_passport_notifications(
    access=Depends(authorized_db, scope='function'),
    limit: int = Query(25, ge=1, le=100),
    cursor: str | None = Query(None, max_length=512),
):
    conn, _role = access
    scope, at, record_id = cursor_context(conn, 'passport_notifications', cursor, None)
    rows = conn.execute(
        f"""SELECT * FROM property_passport_notifications
          WHERE tenant_id={_TENANT}
            AND audience_subject = nullif(current_setting('app.subject_id', true), '')
            AND (%s::timestamptz IS NULL OR (created_at, id)<(%s::timestamptz, %s::uuid))
          ORDER BY created_at DESC, id DESC LIMIT %s""",
        (at, at, record_id, limit + 1),
    ).fetchall()
    return page_result(rows, limit, scope, 'created_at')


@app.post('/v1/passport-notifications/{notification_id}/read', response_model=PassportNotificationRecord)
def read_passport_notification(notification_id: UUID, access=Depends(authorized_db, scope='function')):
    conn, _role = access
    return call_trusted(
        conn,
        f"""SELECT * FROM public.mark_passport_notification_read({_TENANT}, %s)""",
        (notification_id,),
    )


@app.post('/v1/properties/{property_id}/ownership-actions', status_code=201, response_model=OwnershipActionRecord)
def open_ownership_action(property_id: UUID, payload: OwnershipActionCreate,
                          access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    """Open a workspace ownership-action task. Does not change legal ownership."""
    if payload.due_at is None and payload.due_timezone is not None:
        raise HTTPException(422, 'Invalid ownership action')
    conn, role = access
    writable_property(conn, property_id)
    require_writer_role(role)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.open_ownership_action_task({_TENANT}, %s, %s, %s, %s, %s, %s)""",
        (
            property_id,
            payload.title,
            payload.body,
            payload.assignee_subject,
            payload.due_at,
            payload.due_timezone,
        ),
    )
    enqueue_task_notifications(conn, property_id, row['id'])
    return present_ownership_action(row, conn)


@app.get('/v1/properties/{property_id}/ownership-actions', response_model=OwnershipActionPage)
def list_ownership_actions(
    property_id: UUID,
    access=Depends(authorized_db, scope='function'),
    limit: int = Query(25, ge=1, le=100),
    cursor: str | None = Query(None, max_length=512),
):
    conn, _role = access
    readable_property(conn, property_id)
    scope, at, record_id = cursor_context(conn, 'ownership_actions', cursor, property_id)
    rows = conn.execute(
        f"""SELECT a.*, public.ownership_action_visible_status(a.status, a.due_at) AS visible_status
          FROM ownership_action_tasks a
          WHERE a.property_id=%s AND a.tenant_id={_TENANT}
            AND (%s::timestamptz IS NULL OR (a.created_at, a.id)<(%s::timestamptz, %s::uuid))
          ORDER BY a.created_at DESC, a.id DESC LIMIT %s""",
        (property_id, at, at, record_id, limit + 1),
    ).fetchall()
    page = page_result(rows, limit, scope, 'created_at')
    page['items'] = [present_ownership_action(row) for row in page['items']]
    page['notice'] = OWNERSHIP_ACTION_NOTICE
    return page


@app.get('/v1/ownership-actions/inbox', response_model=OwnershipActionInboxPage)
def ownership_action_inbox(
    access=Depends(authorized_db, scope='function'),
    limit: int = Query(25, ge=1, le=100),
    cursor: str | None = Query(None, max_length=512),
    scope: Literal['assigned', 'created', 'all'] = Query('assigned'),
    status: Literal['open', 'completed', 'cancelled'] | None = Query(None),
):
    """Scoped activity inbox for ownership-action tasks the caller created or was assigned.

    Property RLS still hides tasks on properties the caller cannot read.
    """
    conn, _role = access
    subject = current_subject(conn)
    page_kind = f'ownership_action_inbox_{scope}'
    if status:
        page_kind = f'{page_kind}_{status}'
    page_scope, at, record_id = cursor_context(conn, page_kind, cursor)
    if scope == 'assigned':
        actor_filter = 'a.assignee_subject=%s'
        actor_arg = subject
    elif scope == 'created':
        actor_filter = 'a.created_by=%s'
        actor_arg = subject
    else:
        actor_filter = '(a.assignee_subject=%s OR a.created_by=%s)'
        actor_arg = None
    status_filter = 'AND a.status=%s' if status else ''
    params: list = []
    if actor_arg is None:
        params.extend([subject, subject])
    else:
        params.append(actor_arg)
    if status:
        params.append(status)
    params.extend([at, at, record_id, limit + 1])
    rows = conn.execute(
        f"""SELECT a.*, public.ownership_action_visible_status(a.status, a.due_at) AS visible_status
          FROM ownership_action_tasks a
          WHERE a.tenant_id={_TENANT}
            AND {actor_filter}
            {status_filter}
            AND (%s::timestamptz IS NULL OR (a.created_at, a.id)<(%s::timestamptz, %s::uuid))
          ORDER BY a.created_at DESC, a.id DESC LIMIT %s""",
        tuple(params),
    ).fetchall()
    page = page_result(rows, limit, page_scope, 'created_at')
    page['items'] = [present_ownership_action(row) for row in page['items']]
    page['scope'] = scope
    page['notice'] = OWNERSHIP_ACTION_NOTICE
    return page


@app.post(
    '/v1/properties/{property_id}/ownership-actions/{action_id}/complete',
    response_model=OwnershipActionRecord,
)
def complete_ownership_action(property_id: UUID, action_id: UUID, payload: OwnershipActionComplete,
                              access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    """Complete with evidence. Writers or the assignee (with property read) may complete."""
    conn, _role = access
    readable_property(conn, property_id)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.complete_ownership_action_task({_TENANT}, %s, %s, %s, %s)""",
        (property_id, action_id, payload.completion_note, payload.completion_document_id),
    )
    return present_ownership_action(row, conn)


@app.post(
    '/v1/properties/{property_id}/ownership-actions/{action_id}/cancel',
    response_model=OwnershipActionRecord,
)
def cancel_ownership_action(property_id: UUID, action_id: UUID,
                            access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    conn, role = access
    writable_property(conn, property_id)
    require_writer_role(role)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.cancel_ownership_action_task({_TENANT}, %s, %s)""",
        (property_id, action_id),
    )
    return present_ownership_action(row, conn)


@app.post(
    '/v1/ownership-action-rules',
    status_code=201,
    response_model=OwnershipActionRuleVersionRecord,
)
def create_ownership_action_rule(
    payload: OwnershipActionRuleCreate,
    access=Depends(authorized_db, scope='function'),
    mfa=Depends(require_mfa),
):
    """Create a draft rule version. Publish before it can suggest tasks."""
    conn, role = access
    require_writer_role(role)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.create_ownership_action_rule_version(
              {_TENANT}, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
        (
            payload.rule_key,
            payload.applicability_jurisdiction,
            payload.effective_from,
            payload.effective_to,
            payload.suggested_title,
            payload.suggested_body,
            payload.source_label,
            payload.source_url,
            payload.source_context,
            payload.acknowledgment_text,
        ),
    )
    return present_ownership_action_rule(row)


@app.get('/v1/ownership-action-rules', response_model=OwnershipActionRuleVersionPage)
def list_ownership_action_rules(
    access=Depends(authorized_db, scope='function'),
    limit: int = Query(25, ge=1, le=100),
    cursor: str | None = Query(None, max_length=512),
):
    conn, _ = access
    scope, at, record_id = cursor_context(conn, 'ownership_action_rules', cursor)
    rows = conn.execute(
        f"""SELECT v.id, v.tenant_id, v.rule_id, r.rule_key, v.version_number, v.status,
               v.applicability_jurisdiction, v.effective_from, v.effective_to,
               v.suggested_title, v.suggested_body,
               v.source_label, v.source_url, v.source_context, v.acknowledgment_text,
               v.mandatory_claim, v.legal_effect,
               v.created_by, v.created_at, v.published_by, v.published_at,
               v.withdrawn_by, v.withdrawn_at, v.withdrawal_reason, v.notice
            FROM ownership_action_rule_versions v
            JOIN ownership_action_rules r ON r.tenant_id = v.tenant_id AND r.id = v.rule_id
            WHERE v.tenant_id = {_TENANT}
              AND (%s::timestamptz IS NULL OR (v.created_at, v.id)<(%s::timestamptz, %s::uuid))
            ORDER BY v.created_at DESC, v.id DESC LIMIT %s""",
        (at, at, record_id, limit + 1),
    ).fetchall()
    page = page_result(rows, limit, scope, 'created_at')
    page['items'] = [present_ownership_action_rule(row) for row in page['items']]
    page['notice'] = OWNERSHIP_ACTION_RULE_NOTICE
    return page


@app.post(
    '/v1/ownership-action-rules/versions/{version_id}/publish',
    response_model=OwnershipActionRuleVersionRecord,
)
def publish_ownership_action_rule(
    version_id: UUID,
    access=Depends(authorized_db, scope='function'),
    mfa=Depends(require_mfa),
):
    conn, role = access
    require_writer_role(role)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.publish_ownership_action_rule_version({_TENANT}, %s)""",
        (version_id,),
    )
    return present_ownership_action_rule(row)


@app.post(
    '/v1/ownership-action-rules/versions/{version_id}/withdraw',
    response_model=OwnershipActionRuleVersionRecord,
)
def withdraw_ownership_action_rule(
    version_id: UUID,
    payload: OwnershipActionRuleWithdraw,
    access=Depends(authorized_db, scope='function'),
    mfa=Depends(require_mfa),
):
    conn, role = access
    require_writer_role(role)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.withdraw_ownership_action_rule_version({_TENANT}, %s, %s)""",
        (version_id, payload.reason),
    )
    return present_ownership_action_rule(row)


@app.get(
    '/v1/properties/{property_id}/ownership-action-suggestions',
    response_model=OwnershipActionSuggestionPage,
)
def list_ownership_action_suggestions(
    property_id: UUID,
    access=Depends(authorized_db, scope='function'),
):
    """Return published, currently effective rules for this property jurisdiction with source context."""
    conn, _ = access
    readable_property(conn, property_id)
    rows = call_trusted_rows(
        conn,
        f"""SELECT * FROM public.list_applicable_ownership_action_suggestions({_TENANT}, %s)""",
        (property_id,),
    )
    return {
        'items': [present_ownership_action_suggestion(row) for row in rows],
        'notice': OWNERSHIP_ACTION_SUGGESTION_NOTICE,
    }


@app.post(
    '/v1/properties/{property_id}/ownership-actions/from-suggestion',
    status_code=201,
    response_model=OwnershipActionRecord,
)
def accept_ownership_action_suggestion(
    property_id: UUID,
    payload: OwnershipActionSuggestionAccept,
    access=Depends(authorized_db, scope='function'),
    mfa=Depends(require_mfa),
):
    """Create a suggested task only after exact acknowledgment of the published rule source context."""
    conn, role = access
    writable_property(conn, property_id)
    require_writer_role(role)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.accept_ownership_action_suggestion(
              {_TENANT}, %s, %s, %s, %s, %s)""",
        (
            property_id,
            payload.rule_version_id,
            payload.acknowledgment_text,
            payload.assignee_subject,
            payload.due_at,
        ),
    )
    enqueue_task_notifications(conn, property_id, row['id'])
    return present_ownership_action(row)


@app.put('/v1/notification-preferences', response_model=NotificationPreferenceRecord)
def upsert_notification_preference(payload: NotificationPreferenceUpsert,
                                   access=Depends(authorized_db, scope='function'),
                                   mfa=Depends(require_mfa)):
    """Explicit channel opt-in/out with optional quiet period. Opt-out cancels undelivered rows."""
    conn, _role = access
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.upsert_notification_channel_preference(
              {_TENANT}, %s, %s, %s, %s, %s)""",
        (payload.channel, payload.opted_in, payload.quiet_start_minute,
         payload.quiet_end_minute, payload.timezone),
    )
    return present_notification_preference(row)


@app.get('/v1/notification-preferences', response_model=NotificationPreferencePage)
def list_notification_preferences(access=Depends(authorized_db, scope='function')):
    conn, _role = access
    rows = conn.execute(
        f"""SELECT id, tenant_id, subject_id, channel, opted_in, quiet_start_minute,
                  quiet_end_minute, timezone, updated_at
             FROM notification_channel_preferences
            WHERE tenant_id={_TENANT}
              AND subject_id = nullif(current_setting('app.subject_id', true), '')
            ORDER BY channel"""
    ).fetchall()
    return {
        'items': [present_notification_preference(row) for row in rows],
        'notice': NOTIFICATION_NOTICE,
    }


@app.get('/v1/notifications', response_model=OwnershipActionNotificationPage)
def list_my_notifications(
    access=Depends(authorized_db, scope='function'),
    limit: int = Query(25, ge=1, le=100),
    cursor: str | None = Query(None, max_length=512),
):
    """Recipient-scoped notification inbox. Responses expose privacy-safe preview_text only."""
    conn, _role = access
    scope, at, record_id = cursor_context(conn, 'ownership_notifications', cursor)
    rows = conn.execute(
        f"""SELECT id, tenant_id, property_id, task_id, rule_id, recipient_subject, channel,
                  event_kind, dedupe_key, preview_text, status, scheduled_for, attempt_count,
                  max_attempts, last_attempt_at, delivered_at, cancelled_at, cancel_reason, created_at
             FROM ownership_action_notifications
            WHERE tenant_id={_TENANT}
              AND recipient_subject = nullif(current_setting('app.subject_id', true), '')
              AND (%s::timestamptz IS NULL OR (created_at, id)<(%s::timestamptz, %s::uuid))
            ORDER BY created_at DESC, id DESC LIMIT %s""",
        (at, at, record_id, limit + 1),
    ).fetchall()
    page = page_result(rows, limit, scope, 'created_at')
    page['items'] = [present_ownership_notification(row) for row in page['items']]
    page['notice'] = NOTIFICATION_NOTICE
    return page


@app.post('/v1/notifications/process', response_model=NotificationProcessResult)
def process_due_notifications(
    access=Depends(authorized_db, scope='function'),
    mfa=Depends(require_mfa),
    limit: int = Query(50, ge=1, le=500),
):
    """Process due opted-in notifications for the caller (quiet-period deferral and cancellation)."""
    conn, _role = access
    row = call_trusted(
        conn,
        f"""SELECT public.process_due_ownership_action_notifications({_TENANT}, %s) AS processed""",
        (limit,),
    )
    return {'processed': int(row['processed']), 'notice': NOTIFICATION_NOTICE}


@app.post('/v1/notifications/{notification_id}/process', response_model=OwnershipActionNotificationRecord)
def process_one_notification(notification_id: UUID,
                             access=Depends(authorized_db, scope='function'),
                             mfa=Depends(require_mfa)):
    conn, _role = access
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.process_ownership_action_notification({_TENANT}, %s)""",
        (notification_id,),
    )
    return present_ownership_notification(row)


@app.post('/v1/notifications/{notification_id}/retry', response_model=OwnershipActionNotificationRecord)
def retry_notification(notification_id: UUID,
                       access=Depends(authorized_db, scope='function'),
                       mfa=Depends(require_mfa)):
    """Schedule a retry of a failed delivery when attempts remain."""
    conn, _role = access
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.retry_failed_ownership_action_notification({_TENANT}, %s)""",
        (notification_id,),
    )
    return present_ownership_notification(row)


@app.post(
    '/v1/properties/{property_id}/ownership-actions/{action_id}/reminder-rules/{rule_id}/withdraw',
    response_model=ReminderRuleRecord,
)
def withdraw_reminder_rule(property_id: UUID, action_id: UUID, rule_id: UUID,
                           access=Depends(authorized_db, scope='function'),
                           mfa=Depends(require_mfa)):
    """Withdraw a reminder rule (stale-rule path). Cancels undelivered notifications for the rule."""
    conn, role = access
    writable_property(conn, property_id)
    require_writer_role(role)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.withdraw_ownership_action_reminder_rule({_TENANT}, %s)""",
        (rule_id,),
    )
    if row['property_id'] != property_id or row['task_id'] != action_id:
        raise HTTPException(404, 'Not found')
    return present_reminder_rule(row)


class InvitationCreate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    invitee_subject: str = Field(min_length=1, max_length=255)
    expires_at: AwareDatetime
    permission_scope: Literal['read', 'write'] = 'read'
    participant_role: Literal['viewer', 'diligence_collaborator', 'professional_reviewer'] = 'viewer'


class InvitationTokenPayload(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    invitation_token: str = Field(min_length=16, max_length=128)


class InvitationRecord(BaseModel):
    id: UUID
    tenant_id: UUID
    property_id: UUID
    invitee_subject: str
    invited_by: str
    permission_scope: Literal['read', 'write']
    participant_role: Literal['viewer', 'diligence_collaborator', 'professional_reviewer']
    status: Literal['pending', 'accepted', 'rejected', 'revoked', 'expired']
    expires_at: datetime
    created_at: datetime
    responded_at: datetime | None
    revoked_at: datetime | None
    invitation_token: str | None = None
    notice: Literal[INVITATION_NOTICE] = INVITATION_NOTICE


class InvitationPage(BaseModel):
    items: list[InvitationRecord]
    next_cursor: str | None
    notice: Literal[INVITATION_NOTICE] = INVITATION_NOTICE


class EvidenceRequestCreate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    diligence_request_id: UUID
    category: Literal['title_document', 'survey', 'tax', 'identity', 'other']
    description: str = Field(min_length=1, max_length=10000)
    responsible_subject: str = Field(min_length=1, max_length=255)
    due_at: AwareDatetime | None = None


class EvidenceRequestRecord(BaseModel):
    id: UUID
    tenant_id: UUID
    property_id: UUID
    diligence_request_id: UUID
    category: Literal['title_document', 'survey', 'tax', 'identity', 'other']
    description: str
    responsible_subject: str
    due_at: datetime | None
    status: Literal['open', 'submitted', 'reviewed', 'closed', 'cancelled']
    created_by: str
    created_at: datetime
    submitted_at: datetime | None
    reviewed_at: datetime | None
    closed_at: datetime | None
    cancelled_at: datetime | None
    legal_verification_claimed: Literal[False] = False
    notice: Literal[EVIDENCE_REQUEST_NOTICE] = EVIDENCE_REQUEST_NOTICE


class EvidenceRequestPage(BaseModel):
    items: list[EvidenceRequestRecord]
    next_cursor: str | None
    notice: Literal[EVIDENCE_REQUEST_NOTICE] = EVIDENCE_REQUEST_NOTICE


class EvidenceSubmissionCreate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    document_id: UUID | None = None
    claim_id: UUID | None = None
    note: str | None = Field(default=None, min_length=1, max_length=5000)


class EvidenceSubmissionRecord(BaseModel):
    id: UUID
    tenant_id: UUID
    property_id: UUID
    evidence_request_id: UUID
    submitted_by: str
    document_id: UUID | None
    claim_id: UUID | None
    note: str | None
    submitted_at: datetime
    legal_verification_claimed: Literal[False] = False
    request_status: Literal['submitted'] = 'submitted'


class EvidenceRequestReviewCreate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    findings: str = Field(min_length=1, max_length=5000)
    review_status: Literal['noted', 'needs_more', 'accepted_workspace']
    document_id: UUID | None = None
    claim_id: UUID | None = None
    professional_review_id: UUID | None = None


class EvidenceRequestReviewRecord(BaseModel):
    id: UUID
    tenant_id: UUID
    property_id: UUID
    evidence_request_id: UUID
    reviewer_subject: str
    findings: str
    review_status: Literal['noted', 'needs_more', 'accepted_workspace']
    document_id: UUID | None
    claim_id: UUID | None
    professional_review_id: UUID | None
    recorded_at: datetime
    legal_conclusion: Literal[False] = False
    request_status: Literal['reviewed'] = 'reviewed'
    notice: Literal[EVIDENCE_REQUEST_REVIEW_NOTICE] = EVIDENCE_REQUEST_REVIEW_NOTICE


class EvidenceRequestHistory(BaseModel):
    request: EvidenceRequestRecord
    submissions: list[EvidenceSubmissionRecord]
    reviews: list[EvidenceRequestReviewRecord]
    notice: Literal[EVIDENCE_REQUEST_NOTICE] = EVIDENCE_REQUEST_NOTICE


def invitation_token_hash(token: str) -> bytes:
    return hashlib.sha256(token.encode('utf-8')).digest()


def present_invitation(row, token: str | None = None):
    status = row['status']
    expires_at = row['expires_at']
    if status == 'pending' and expires_at is not None:
        now = datetime.now(timezone.utc)
        exp = expires_at if expires_at.tzinfo else expires_at.replace(tzinfo=timezone.utc)
        if exp <= now:
            status = 'expired'
    return {
        'id': row['id'],
        'tenant_id': row['tenant_id'],
        'property_id': row['property_id'],
        'invitee_subject': row['invitee_subject'],
        'invited_by': row['invited_by'],
        'permission_scope': row['permission_scope'],
        'participant_role': row['participant_role'],
        'status': status,
        'expires_at': row['expires_at'],
        'created_at': row['created_at'],
        'responded_at': row['responded_at'],
        'revoked_at': row['revoked_at'],
        'invitation_token': token,
        'notice': INVITATION_NOTICE,
    }


def present_evidence_request(row):
    return {
        **{k: row[k] for k in (
            'id', 'tenant_id', 'property_id', 'diligence_request_id', 'category', 'description',
            'responsible_subject', 'due_at', 'status', 'created_by', 'created_at',
            'submitted_at', 'reviewed_at', 'closed_at', 'cancelled_at',
        )},
        'legal_verification_claimed': False,
        'notice': EVIDENCE_REQUEST_NOTICE,
    }


def present_evidence_submission(row):
    return {
        **{k: row[k] for k in (
            'id', 'tenant_id', 'property_id', 'evidence_request_id', 'submitted_by',
            'document_id', 'claim_id', 'note', 'submitted_at',
        )},
        'legal_verification_claimed': False,
        'request_status': 'submitted',
    }


def present_evidence_request_review(row):
    return {
        **{k: row[k] for k in (
            'id', 'tenant_id', 'property_id', 'evidence_request_id', 'reviewer_subject',
            'findings', 'review_status', 'document_id', 'claim_id', 'professional_review_id',
            'recorded_at',
        )},
        'legal_conclusion': False,
        'request_status': 'reviewed',
        'notice': EVIDENCE_REQUEST_REVIEW_NOTICE,
    }


@app.post('/v1/properties/{property_id}/invitations', status_code=201, response_model=InvitationRecord)
def create_invitation(property_id: UUID, payload: InvitationCreate,
                      access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    """Create a hashed-token participant invitation. Plaintext token is returned once."""
    conn, role = access
    creator_gate(conn, property_id, role)
    plaintext = secrets.token_urlsafe(32)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.create_property_invitation(
          {_TENANT}, %s, %s, %s, %s, %s, %s)""",
        (
            property_id, payload.invitee_subject, payload.permission_scope,
            payload.participant_role, invitation_token_hash(plaintext), payload.expires_at,
        ),
    )
    return present_invitation(row, token=plaintext)


@app.get('/v1/properties/{property_id}/invitations', response_model=InvitationPage)
def list_property_invitations(
    property_id: UUID,
    access=Depends(authorized_db, scope='function'),
    limit: int = Query(25, ge=1, le=100),
    cursor: str | None = Query(None, max_length=512),
):
    conn, _role = access
    readable_property(conn, property_id)
    scope, at, record_id = cursor_context(conn, 'invitations', cursor, property_id)
    rows = conn.execute(
        f"""SELECT id, tenant_id, property_id, invitee_subject, invited_by, permission_scope,
              participant_role, status, expires_at, created_at, responded_at, revoked_at
          FROM property_participant_invitations
          WHERE property_id=%s AND tenant_id={_TENANT}
            AND (%s::timestamptz IS NULL OR (created_at, id)<(%s::timestamptz, %s::uuid))
          ORDER BY created_at DESC, id DESC LIMIT %s""",
        (property_id, at, at, record_id, limit + 1),
    ).fetchall()
    page = page_result(rows, limit, scope, 'created_at')
    page['items'] = [present_invitation(row) for row in page['items']]
    page['notice'] = INVITATION_NOTICE
    return page


@app.post(
    '/v1/properties/{property_id}/invitations/{invitation_id}/revoke',
    response_model=InvitationRecord,
)
def revoke_invitation(property_id: UUID, invitation_id: UUID,
                      access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    conn, role = access
    creator_gate(conn, property_id, role)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.revoke_property_invitation({_TENANT}, %s, %s)""",
        (property_id, invitation_id),
    )
    return present_invitation(row)


@app.get('/v1/participant-invitations', response_model=InvitationPage)
def list_my_invitations(
    access=Depends(authorized_db, scope='function'),
    limit: int = Query(25, ge=1, le=100),
    cursor: str | None = Query(None, max_length=512),
):
    """Pending and historical invitations addressed to the caller (no property ACL required)."""
    conn, _role = access
    subject = current_subject(conn)
    scope, at, record_id = cursor_context(conn, 'my_invitations', cursor)
    rows = conn.execute(
        f"""SELECT id, tenant_id, property_id, invitee_subject, invited_by, permission_scope,
              participant_role, status, expires_at, created_at, responded_at, revoked_at
          FROM property_participant_invitations
          WHERE invitee_subject=%s AND tenant_id={_TENANT}
            AND (%s::timestamptz IS NULL OR (created_at, id)<(%s::timestamptz, %s::uuid))
          ORDER BY created_at DESC, id DESC LIMIT %s""",
        (subject, at, at, record_id, limit + 1),
    ).fetchall()
    page = page_result(rows, limit, scope, 'created_at')
    page['items'] = [present_invitation(row) for row in page['items']]
    page['notice'] = INVITATION_NOTICE
    return page


@app.post('/v1/participant-invitations/{invitation_id}/accept', response_model=InvitationRecord)
def accept_invitation(invitation_id: UUID, payload: InvitationTokenPayload,
                      access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    """Accept invitation atomically and grant scoped read/write access. Wrong tenant/property denied."""
    conn, _role = access
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.accept_property_invitation({_TENANT}, %s, %s)""",
        (invitation_id, invitation_token_hash(payload.invitation_token)),
    )
    return present_invitation(row)


@app.post('/v1/participant-invitations/{invitation_id}/reject', response_model=InvitationRecord)
def reject_invitation(invitation_id: UUID, payload: InvitationTokenPayload,
                      access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    conn, _role = access
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.reject_property_invitation({_TENANT}, %s, %s)""",
        (invitation_id, invitation_token_hash(payload.invitation_token)),
    )
    return present_invitation(row)


@app.post(
    '/v1/properties/{property_id}/evidence-requests',
    status_code=201,
    response_model=EvidenceRequestRecord,
)
def open_evidence_request(property_id: UUID, payload: EvidenceRequestCreate,
                          access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    conn, role = access
    creator_gate(conn, property_id, role)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.open_diligence_evidence_request(
          {_TENANT}, %s, %s, %s, %s, %s, %s)""",
        (
            property_id, payload.diligence_request_id, payload.category,
            payload.description, payload.responsible_subject, payload.due_at,
        ),
    )
    return present_evidence_request(row)


@app.get('/v1/properties/{property_id}/evidence-requests', response_model=EvidenceRequestPage)
def list_evidence_requests(
    property_id: UUID,
    access=Depends(authorized_db, scope='function'),
    limit: int = Query(25, ge=1, le=100),
    cursor: str | None = Query(None, max_length=512),
):
    conn, _role = access
    readable_property(conn, property_id)
    scope, at, record_id = cursor_context(conn, 'evidence_requests', cursor, property_id)
    rows = conn.execute(
        f"""SELECT * FROM diligence_evidence_requests
          WHERE property_id=%s AND tenant_id={_TENANT}
            AND (%s::timestamptz IS NULL OR (created_at, id)<(%s::timestamptz, %s::uuid))
          ORDER BY created_at DESC, id DESC LIMIT %s""",
        (property_id, at, at, record_id, limit + 1),
    ).fetchall()
    page = page_result(rows, limit, scope, 'created_at')
    page['items'] = [present_evidence_request(row) for row in page['items']]
    page['notice'] = EVIDENCE_REQUEST_NOTICE
    return page


@app.get(
    '/v1/properties/{property_id}/evidence-requests/{request_id}',
    response_model=EvidenceRequestHistory,
)
def get_evidence_request_history(property_id: UUID, request_id: UUID,
                                 access=Depends(authorized_db, scope='function')):
    conn, _role = access
    readable_property(conn, property_id)
    request = conn.execute(
        f"""SELECT * FROM diligence_evidence_requests
          WHERE id=%s AND property_id=%s AND tenant_id={_TENANT}""",
        (request_id, property_id),
    ).fetchone()
    if request is None:
        raise HTTPException(404, 'Not found')
    submissions = conn.execute(
        f"""SELECT * FROM diligence_evidence_submissions
          WHERE evidence_request_id=%s AND property_id=%s AND tenant_id={_TENANT}
          ORDER BY submitted_at DESC, id DESC LIMIT 100""",
        (request_id, property_id),
    ).fetchall()
    reviews = conn.execute(
        f"""SELECT * FROM diligence_evidence_request_reviews
          WHERE evidence_request_id=%s AND property_id=%s AND tenant_id={_TENANT}
          ORDER BY recorded_at DESC, id DESC LIMIT 100""",
        (request_id, property_id),
    ).fetchall()
    return {
        'request': present_evidence_request(request),
        'submissions': [present_evidence_submission(row) for row in submissions],
        'reviews': [present_evidence_request_review(row) for row in reviews],
        'notice': EVIDENCE_REQUEST_NOTICE,
    }


@app.post(
    '/v1/properties/{property_id}/evidence-requests/{request_id}/submit',
    response_model=EvidenceSubmissionRecord,
)
def submit_evidence_request(property_id: UUID, request_id: UUID, payload: EvidenceSubmissionCreate,
                            access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    conn, _role = access
    readable_property(conn, property_id)
    if payload.document_id is None and payload.claim_id is None:
        raise HTTPException(422, 'Invalid evidence submission')
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.submit_diligence_evidence(
          {_TENANT}, %s, %s, %s, %s, %s)""",
        (property_id, request_id, payload.document_id, payload.claim_id, payload.note),
    )
    return present_evidence_submission(row)


@app.post(
    '/v1/properties/{property_id}/evidence-requests/{request_id}/reviews',
    response_model=EvidenceRequestReviewRecord,
)
def review_evidence_request(property_id: UUID, request_id: UUID, payload: EvidenceRequestReviewCreate,
                            access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    conn, role = access
    writable_property(conn, property_id)
    require_writer_role(role)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.record_diligence_evidence_review(
          {_TENANT}, %s, %s, %s, %s, %s, %s, %s)""",
        (
            property_id, request_id, payload.findings, payload.review_status,
            payload.document_id, payload.claim_id, payload.professional_review_id,
        ),
    )
    return present_evidence_request_review(row)


@app.post(
    '/v1/properties/{property_id}/evidence-requests/{request_id}/close',
    response_model=EvidenceRequestRecord,
)
def close_evidence_request(property_id: UUID, request_id: UUID,
                           access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    conn, role = access
    creator_gate(conn, property_id, role)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.close_diligence_evidence_request({_TENANT}, %s, %s)""",
        (property_id, request_id),
    )
    return present_evidence_request(row)


@app.post(
    '/v1/properties/{property_id}/evidence-requests/{request_id}/cancel',
    response_model=EvidenceRequestRecord,
)
def cancel_evidence_request(property_id: UUID, request_id: UUID,
                            access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    conn, role = access
    creator_gate(conn, property_id, role)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.cancel_diligence_evidence_request({_TENANT}, %s, %s)""",
        (property_id, request_id),
    )
    return present_evidence_request(row)


def case_visibility(conn, property_id: UUID, case_id: UUID) -> str | None:
    row = conn.execute(
        f"SELECT public.case_actor_visibility({_TENANT}, %s, %s) AS vis",
        (property_id, case_id),
    ).fetchone()
    return row['vis'] if row else None


def require_case_access(conn, property_id: UUID, case_id: UUID) -> str:
    vis = case_visibility(conn, property_id, case_id)
    if vis is None:
        raise HTTPException(404, 'Not found')
    return vis


def present_transaction_case(row, vis: str | None = None):
    return {
        **{k: row[k] for k in (
            'id', 'tenant_id', 'property_id', 'title', 'summary', 'status',
            'diligence_request_id', 'created_by', 'created_at', 'opened_at',
            'closed_at', 'cancelled_at',
        )},
        'legal_binding': False,
        'title_verified': False,
        'notice': CASE_NOTICE,
        'actor_visibility': vis,
    }


class TransactionCaseCreate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=200)
    summary: str = Field(min_length=1, max_length=10000)
    diligence_request_id: UUID | None = None


class TransactionCaseTransition(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    status: Literal['open', 'in_review', 'offer_pending', 'closed', 'cancelled']


class TransactionCaseRecord(BaseModel):
    id: UUID
    tenant_id: UUID
    property_id: UUID
    title: str
    summary: str
    status: Literal['draft', 'open', 'in_review', 'offer_pending', 'closed', 'cancelled']
    diligence_request_id: UUID | None
    created_by: str
    created_at: datetime
    opened_at: datetime | None
    closed_at: datetime | None
    cancelled_at: datetime | None
    legal_binding: Literal[False] = False
    title_verified: Literal[False] = False
    notice: Literal[CASE_NOTICE] = CASE_NOTICE
    actor_visibility: str | None = None


class TransactionCasePage(BaseModel):
    items: list[TransactionCaseRecord]
    next_cursor: str | None
    notice: Literal[CASE_NOTICE] = CASE_NOTICE


class CaseParticipantInvite(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    invitee_subject: str = Field(min_length=1, max_length=255)
    expires_at: AwareDatetime
    permission_scope: Literal['read', 'write'] = 'read'
    participant_role: Literal['viewer', 'diligence_collaborator', 'professional_reviewer', 'offer_party']


class CaseParticipantReplace(CaseParticipantInvite):
    pass


class CaseParticipantRecord(BaseModel):
    id: UUID
    tenant_id: UUID
    property_id: UUID
    case_id: UUID
    subject_id: str
    participant_role: Literal['case_admin', 'viewer', 'diligence_collaborator', 'professional_reviewer', 'offer_party']
    visibility_scope: Literal['full', 'collaboration', 'review', 'offers', 'summary']
    status: Literal['pending', 'active', 'revoked', 'replaced', 'expired']
    invitation_id: UUID | None
    attributed_by: str
    created_at: datetime
    activated_at: datetime | None
    expires_at: datetime | None
    revoked_at: datetime | None
    replaced_at: datetime | None
    replaced_by_participant_id: UUID | None
    invitation_token: str | None = None
    notice: Literal[INVITATION_NOTICE] = INVITATION_NOTICE


class CaseParticipantPage(BaseModel):
    items: list[CaseParticipantRecord]
    next_cursor: str | None
    notice: Literal[INVITATION_NOTICE] = INVITATION_NOTICE


class CaseCommentCreate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    body: str = Field(min_length=1, max_length=10000)
    parent_comment_id: UUID | None = None


class CaseCommentRecord(BaseModel):
    id: UUID
    tenant_id: UUID
    property_id: UUID
    case_id: UUID
    parent_comment_id: UUID | None
    author_subject: str
    body: str
    created_at: datetime
    notice: Literal[CASE_COMMENT_NOTICE] = CASE_COMMENT_NOTICE


class CaseCommentPage(BaseModel):
    items: list[CaseCommentRecord]
    next_cursor: str | None
    notice: Literal[CASE_COMMENT_NOTICE] = CASE_COMMENT_NOTICE


class CaseReviewOpen(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    requested_of_subject: str = Field(min_length=1, max_length=255)
    review_scope: Literal['evidence', 'documents', 'offers', 'full_case']
    instructions: str = Field(min_length=1, max_length=5000)


class CaseReviewComplete(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    outcome_findings: str = Field(min_length=1, max_length=10000)
    outcome_status: Literal['noted', 'needs_more', 'accepted_workspace']


class CaseReviewRecord(BaseModel):
    id: UUID
    tenant_id: UUID
    property_id: UUID
    case_id: UUID
    requested_of_subject: str
    review_scope: Literal['evidence', 'documents', 'offers', 'full_case']
    status: Literal['open', 'completed', 'cancelled']
    instructions: str
    created_by: str
    created_at: datetime
    completed_at: datetime | None
    cancelled_at: datetime | None
    outcome_findings: str | None
    outcome_status: Literal['noted', 'needs_more', 'accepted_workspace'] | None
    legal_conclusion: Literal[False] = False
    notice: Literal[CASE_REVIEW_NOTICE] = CASE_REVIEW_NOTICE


class CaseReviewPage(BaseModel):
    items: list[CaseReviewRecord]
    next_cursor: str | None
    notice: Literal[CASE_REVIEW_NOTICE] = CASE_REVIEW_NOTICE


class CaseOfferMutate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    amount_minor: int = Field(ge=0)
    currency_code: str = Field(default='INR', min_length=3, max_length=3)
    valid_until: AwareDatetime
    settlement_dependency: Literal['none', 'external_settlement_required'] = 'none'
    terms_summary: str = Field(min_length=1, max_length=10000)
    expected_version: int = Field(ge=0)


class CaseOfferCounter(CaseOfferMutate):
    expected_version: int = Field(ge=1)


class CaseOfferVersionAction(BaseModel):
    model_config = ConfigDict(extra='forbid')
    expected_version: int = Field(ge=1)


class CaseOfferRecord(BaseModel):
    id: UUID
    tenant_id: UUID
    property_id: UUID
    case_id: UUID
    version_number: int
    parent_offer_id: UUID | None
    status: Literal['submitted', 'countered', 'withdrawn', 'accepted', 'expired', 'superseded']
    amount_minor: int
    currency_code: str
    valid_until: datetime
    offer_effect: Literal['workspace_intent_only'] = 'workspace_intent_only'
    settlement_dependency: Literal['none', 'external_settlement_required']
    legal_binding: Literal[False] = False
    terms_summary: str
    created_by: str
    created_at: datetime
    countered_at: datetime | None
    withdrawn_at: datetime | None
    accepted_at: datetime | None
    expired_at: datetime | None
    notice: Literal[CASE_OFFER_NOTICE] = CASE_OFFER_NOTICE
    redacted: bool = False


class CaseOfferPage(BaseModel):
    items: list[CaseOfferRecord]
    next_cursor: str | None
    notice: Literal[CASE_OFFER_NOTICE] = CASE_OFFER_NOTICE


class CaseHistoryExportRow(BaseModel):
    event_type: str
    actor_subject: str
    recorded_at: datetime
    target_subject: str | None
    disclosure: str
    evidence_ref: str | None
    consent_id: UUID


class CaseHistoryExport(BaseModel):
    legal_binding: Literal[False] = False
    title_verified: Literal[False] = False
    events: list[CaseHistoryExportRow]
    notice: Literal[CASE_HISTORY_NOTICE] = CASE_HISTORY_NOTICE


def present_case_participant(row, token: str | None = None):
    return {
        **{k: row[k] for k in (
            'id', 'tenant_id', 'property_id', 'case_id', 'subject_id', 'participant_role',
            'visibility_scope', 'status', 'invitation_id', 'attributed_by', 'created_at',
            'activated_at', 'expires_at', 'revoked_at', 'replaced_at', 'replaced_by_participant_id',
        )},
        'invitation_token': token,
        'notice': INVITATION_NOTICE,
    }


def present_case_comment(row):
    return {
        **{k: row[k] for k in (
            'id', 'tenant_id', 'property_id', 'case_id', 'parent_comment_id',
            'author_subject', 'body', 'created_at',
        )},
        'notice': CASE_COMMENT_NOTICE,
    }


def present_case_review(row):
    return {
        **{k: row[k] for k in (
            'id', 'tenant_id', 'property_id', 'case_id', 'requested_of_subject', 'review_scope',
            'status', 'instructions', 'created_by', 'created_at', 'completed_at', 'cancelled_at',
            'outcome_findings', 'outcome_status',
        )},
        'legal_conclusion': False,
        'notice': CASE_REVIEW_NOTICE,
    }


def present_case_offer(row, vis: str, redacted: bool = False):
    base = {
        **{k: row[k] for k in (
            'id', 'tenant_id', 'property_id', 'case_id', 'version_number', 'parent_offer_id',
            'status', 'amount_minor', 'currency_code', 'valid_until', 'settlement_dependency',
            'terms_summary', 'created_by', 'created_at', 'countered_at', 'withdrawn_at',
            'accepted_at', 'expired_at',
        )},
        'offer_effect': 'workspace_intent_only',
        'legal_binding': False,
        'notice': CASE_OFFER_NOTICE,
        'redacted': redacted,
    }
    if redacted:
        base['terms_summary'] = '[redacted]'
        base['amount_minor'] = 0
    return base


def filter_case_rows_for_actor(conn, property_id: UUID, rows: list) -> list:
    subject = current_subject(conn)
    prop = readable_property(conn, property_id)
    if prop['created_by'] == subject:
        return rows
    allowed = {
        row['id']
        for row in conn.execute(
            f"""SELECT case_id AS id FROM transaction_case_participants
                WHERE property_id=%s AND tenant_id={_TENANT} AND subject_id=%s
                  AND status IN ('pending','active')""",
            (property_id, subject),
        ).fetchall()
    }
    return [row for row in rows if row['id'] in allowed]


@app.post('/v1/properties/{property_id}/transaction-cases', status_code=201, response_model=TransactionCaseRecord)
def open_transaction_case_route(property_id: UUID, payload: TransactionCaseCreate,
                                access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    conn, role = access
    creator_gate(conn, property_id, role)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.open_transaction_case(
          {_TENANT}, %s, %s, %s, %s)""",
        (property_id, payload.title, payload.summary, payload.diligence_request_id),
    )
    return present_transaction_case(row, vis='full')


@app.get('/v1/properties/{property_id}/transaction-cases', response_model=TransactionCasePage)
def list_transaction_cases(
    property_id: UUID,
    access=Depends(authorized_db, scope='function'),
    limit: int = Query(25, ge=1, le=100),
    cursor: str | None = Query(None, max_length=512),
):
    conn, _role = access
    readable_property(conn, property_id)
    scope, at, record_id = cursor_context(conn, 'transaction_cases', cursor, property_id)
    rows = conn.execute(
        f"""SELECT * FROM transaction_cases
          WHERE property_id=%s AND tenant_id={_TENANT}
            AND (%s::timestamptz IS NULL OR (created_at, id)<(%s::timestamptz, %s::uuid))
          ORDER BY created_at DESC, id DESC LIMIT %s""",
        (property_id, at, at, record_id, limit + 20),
    ).fetchall()
    rows = filter_case_rows_for_actor(conn, property_id, rows)
    page = page_result(rows[: limit + 1], limit, scope, 'created_at')
    page['items'] = [
        present_transaction_case(row, vis=case_visibility(conn, property_id, row['id']))
        for row in page['items']
    ]
    page['notice'] = CASE_NOTICE
    return page


@app.get(
    '/v1/properties/{property_id}/transaction-cases/{case_id}',
    response_model=TransactionCaseRecord,
)
def get_transaction_case(property_id: UUID, case_id: UUID, access=Depends(authorized_db, scope='function')):
    conn, _role = access
    vis = require_case_access(conn, property_id, case_id)
    row = conn.execute(
        f"""SELECT * FROM transaction_cases
          WHERE id=%s AND property_id=%s AND tenant_id={_TENANT}""",
        (case_id, property_id),
    ).fetchone()
    if row is None:
        raise HTTPException(404, 'Not found')
    return present_transaction_case(row, vis=vis)


@app.post(
    '/v1/properties/{property_id}/transaction-cases/{case_id}/transitions',
    response_model=TransactionCaseRecord,
)
def transition_transaction_case_route(property_id: UUID, case_id: UUID, payload: TransactionCaseTransition,
                                      access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    conn, _role = access
    vis = require_case_access(conn, property_id, case_id)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.transition_transaction_case({_TENANT}, %s, %s, %s)""",
        (property_id, case_id, payload.status),
    )
    return present_transaction_case(row, vis=vis)


@app.post(
    '/v1/properties/{property_id}/transaction-cases/{case_id}/participants',
    status_code=201,
    response_model=CaseParticipantRecord,
)
def invite_case_participant(property_id: UUID, case_id: UUID, payload: CaseParticipantInvite,
                            access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    conn, _role = access
    require_case_access(conn, property_id, case_id)
    plaintext = secrets.token_urlsafe(32)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.invite_transaction_case_participant(
          {_TENANT}, %s, %s, %s, %s, %s, %s, %s)""",
        (
            property_id, case_id, payload.invitee_subject, payload.permission_scope,
            payload.participant_role, invitation_token_hash(plaintext), payload.expires_at,
        ),
    )
    part = conn.execute(
        f"""SELECT * FROM transaction_case_participants
          WHERE id=%s AND property_id=%s AND tenant_id={_TENANT}""",
        (row['participant_id'], property_id),
    ).fetchone()
    if part is None:
        raise HTTPException(503, 'Database operation unavailable')
    return present_case_participant(part, token=plaintext)


@app.get(
    '/v1/properties/{property_id}/transaction-cases/{case_id}/participants',
    response_model=CaseParticipantPage,
)
def list_case_participants(
    property_id: UUID,
    case_id: UUID,
    access=Depends(authorized_db, scope='function'),
    limit: int = Query(25, ge=1, le=100),
    cursor: str | None = Query(None, max_length=512),
):
    conn, _role = access
    vis = require_case_access(conn, property_id, case_id)
    scope, at, record_id = cursor_context(conn, 'case_participants', cursor, property_id)
    rows = conn.execute(
        f"""SELECT * FROM transaction_case_participants
          WHERE property_id=%s AND case_id=%s AND tenant_id={_TENANT}
            AND (%s::timestamptz IS NULL OR (created_at, id)<(%s::timestamptz, %s::uuid))
          ORDER BY created_at DESC, id DESC LIMIT %s""",
        (property_id, case_id, at, at, record_id, limit + 1),
    ).fetchall()
    if vis == 'summary':
        rows = []
    page = page_result(rows, limit, scope, 'created_at')
    page['items'] = [present_case_participant(row) for row in page['items']]
    page['notice'] = INVITATION_NOTICE
    return page


@app.post(
    '/v1/properties/{property_id}/transaction-cases/{case_id}/participants/{participant_id}/revoke',
    response_model=CaseParticipantRecord,
)
def revoke_case_participant(property_id: UUID, case_id: UUID, participant_id: UUID,
                            access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    conn, _role = access
    require_case_access(conn, property_id, case_id)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.revoke_transaction_case_participant({_TENANT}, %s, %s, %s)""",
        (property_id, case_id, participant_id),
    )
    return present_case_participant(row)


@app.post(
    '/v1/properties/{property_id}/transaction-cases/{case_id}/participants/{participant_id}/replace',
    response_model=CaseParticipantRecord,
)
def replace_case_participant(property_id: UUID, case_id: UUID, participant_id: UUID,
                             payload: CaseParticipantReplace,
                             access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    conn, _role = access
    require_case_access(conn, property_id, case_id)
    plaintext = secrets.token_urlsafe(32)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.replace_transaction_case_participant(
          {_TENANT}, %s, %s, %s, %s, %s, %s, %s, %s)""",
        (
            property_id, case_id, participant_id, payload.invitee_subject,
            payload.permission_scope, payload.participant_role,
            invitation_token_hash(plaintext), payload.expires_at,
        ),
    )
    part = conn.execute(
        f"""SELECT * FROM transaction_case_participants
          WHERE id=%s AND property_id=%s AND tenant_id={_TENANT}""",
        (row['participant_id'], property_id),
    ).fetchone()
    if part is None:
        raise HTTPException(503, 'Database operation unavailable')
    return present_case_participant(part, token=plaintext)


@app.post(
    '/v1/properties/{property_id}/transaction-cases/{case_id}/comments',
    status_code=201,
    response_model=CaseCommentRecord,
)
def add_case_comment(property_id: UUID, case_id: UUID, payload: CaseCommentCreate,
                     access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    conn, _role = access
    require_case_access(conn, property_id, case_id)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.add_transaction_case_comment(
          {_TENANT}, %s, %s, %s, %s)""",
        (property_id, case_id, payload.parent_comment_id, payload.body),
    )
    return present_case_comment(row)


@app.get(
    '/v1/properties/{property_id}/transaction-cases/{case_id}/comments',
    response_model=CaseCommentPage,
)
def list_case_comments(
    property_id: UUID,
    case_id: UUID,
    access=Depends(authorized_db, scope='function'),
    limit: int = Query(25, ge=1, le=100),
    cursor: str | None = Query(None, max_length=512),
):
    conn, _role = access
    vis = require_case_access(conn, property_id, case_id)
    if vis == 'summary':
        return {'items': [], 'next_cursor': None, 'notice': CASE_COMMENT_NOTICE}
    scope, at, record_id = cursor_context(conn, 'case_comments', cursor, property_id)
    rows = conn.execute(
        f"""SELECT * FROM transaction_case_comments
          WHERE property_id=%s AND case_id=%s AND tenant_id={_TENANT}
            AND (%s::timestamptz IS NULL OR (created_at, id)<(%s::timestamptz, %s::uuid))
          ORDER BY created_at DESC, id DESC LIMIT %s""",
        (property_id, case_id, at, at, record_id, limit + 1),
    ).fetchall()
    page = page_result(rows, limit, scope, 'created_at')
    page['items'] = [present_case_comment(row) for row in page['items']]
    page['notice'] = CASE_COMMENT_NOTICE
    return page


@app.post(
    '/v1/properties/{property_id}/transaction-cases/{case_id}/reviews',
    status_code=201,
    response_model=CaseReviewRecord,
)
def open_case_review(property_id: UUID, case_id: UUID, payload: CaseReviewOpen,
                     access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    conn, _role = access
    require_case_access(conn, property_id, case_id)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.open_transaction_case_review(
          {_TENANT}, %s, %s, %s, %s, %s)""",
        (property_id, case_id, payload.requested_of_subject, payload.review_scope, payload.instructions),
    )
    return present_case_review(row)


@app.get(
    '/v1/properties/{property_id}/transaction-cases/{case_id}/reviews',
    response_model=CaseReviewPage,
)
def list_case_reviews(
    property_id: UUID,
    case_id: UUID,
    access=Depends(authorized_db, scope='function'),
    limit: int = Query(25, ge=1, le=100),
    cursor: str | None = Query(None, max_length=512),
):
    conn, _role = access
    require_case_access(conn, property_id, case_id)
    scope, at, record_id = cursor_context(conn, 'case_reviews', cursor, property_id)
    rows = conn.execute(
        f"""SELECT * FROM transaction_case_review_requests
          WHERE property_id=%s AND case_id=%s AND tenant_id={_TENANT}
            AND (%s::timestamptz IS NULL OR (created_at, id)<(%s::timestamptz, %s::uuid))
          ORDER BY created_at DESC, id DESC LIMIT %s""",
        (property_id, case_id, at, at, record_id, limit + 1),
    ).fetchall()
    page = page_result(rows, limit, scope, 'created_at')
    page['items'] = [present_case_review(row) for row in page['items']]
    page['notice'] = CASE_REVIEW_NOTICE
    return page


@app.post(
    '/v1/properties/{property_id}/transaction-cases/{case_id}/reviews/{review_id}/complete',
    response_model=CaseReviewRecord,
)
def complete_case_review(property_id: UUID, case_id: UUID, review_id: UUID, payload: CaseReviewComplete,
                         access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    conn, _role = access
    require_case_access(conn, property_id, case_id)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.complete_transaction_case_review(
          {_TENANT}, %s, %s, %s, %s, %s)""",
        (property_id, case_id, review_id, payload.outcome_findings, payload.outcome_status),
    )
    return present_case_review(row)


@app.post(
    '/v1/properties/{property_id}/transaction-cases/{case_id}/reviews/{review_id}/cancel',
    response_model=CaseReviewRecord,
)
def cancel_case_review(property_id: UUID, case_id: UUID, review_id: UUID,
                       access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    conn, _role = access
    require_case_access(conn, property_id, case_id)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.cancel_transaction_case_review({_TENANT}, %s, %s, %s)""",
        (property_id, case_id, review_id),
    )
    return present_case_review(row)


@app.post(
    '/v1/properties/{property_id}/transaction-cases/{case_id}/offers',
    status_code=201,
    response_model=CaseOfferRecord,
)
def submit_case_offer(property_id: UUID, case_id: UUID, payload: CaseOfferMutate,
                      access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    conn, _role = access
    vis = require_case_access(conn, property_id, case_id)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.submit_transaction_case_offer(
          {_TENANT}, %s, %s, %s, %s, %s, %s, %s, %s)""",
        (
            property_id, case_id, payload.amount_minor, payload.currency_code,
            payload.valid_until, payload.settlement_dependency, payload.terms_summary,
            payload.expected_version,
        ),
    )
    return present_case_offer(row, vis)


@app.post(
    '/v1/properties/{property_id}/transaction-cases/{case_id}/offers/{offer_id}/counter',
    response_model=CaseOfferRecord,
)
def counter_case_offer(property_id: UUID, case_id: UUID, offer_id: UUID, payload: CaseOfferCounter,
                       access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    conn, _role = access
    vis = require_case_access(conn, property_id, case_id)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.counter_transaction_case_offer(
          {_TENANT}, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
        (
            property_id, case_id, offer_id, payload.amount_minor, payload.currency_code,
            payload.valid_until, payload.settlement_dependency, payload.terms_summary,
            payload.expected_version,
        ),
    )
    return present_case_offer(row, vis)


@app.post(
    '/v1/properties/{property_id}/transaction-cases/{case_id}/offers/{offer_id}/withdraw',
    response_model=CaseOfferRecord,
)
def withdraw_case_offer(property_id: UUID, case_id: UUID, offer_id: UUID, payload: CaseOfferVersionAction,
                        access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    conn, _role = access
    vis = require_case_access(conn, property_id, case_id)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.withdraw_transaction_case_offer(
          {_TENANT}, %s, %s, %s, %s)""",
        (property_id, case_id, offer_id, payload.expected_version),
    )
    return present_case_offer(row, vis)


@app.post(
    '/v1/properties/{property_id}/transaction-cases/{case_id}/offers/{offer_id}/accept',
    response_model=CaseOfferRecord,
)
def accept_case_offer(property_id: UUID, case_id: UUID, offer_id: UUID, payload: CaseOfferVersionAction,
                      access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    conn, _role = access
    vis = require_case_access(conn, property_id, case_id)
    row = call_trusted(
        conn,
        f"""SELECT * FROM public.accept_transaction_case_offer(
          {_TENANT}, %s, %s, %s, %s)""",
        (property_id, case_id, offer_id, payload.expected_version),
    )
    return present_case_offer(row, vis)


@app.get(
    '/v1/properties/{property_id}/transaction-cases/{case_id}/offers',
    response_model=CaseOfferPage,
)
def list_case_offers(
    property_id: UUID,
    case_id: UUID,
    access=Depends(authorized_db, scope='function'),
    limit: int = Query(25, ge=1, le=100),
    cursor: str | None = Query(None, max_length=512),
):
    conn, _role = access
    vis = require_case_access(conn, property_id, case_id)
    if vis in {'summary', 'collaboration'}:
        return {'items': [], 'next_cursor': None, 'notice': CASE_OFFER_NOTICE}
    scope, at, record_id = cursor_context(conn, 'case_offers', cursor, property_id)
    rows = conn.execute(
        f"""SELECT * FROM transaction_case_offers
          WHERE property_id=%s AND case_id=%s AND tenant_id={_TENANT}
            AND (%s::timestamptz IS NULL OR (created_at, id)<(%s::timestamptz, %s::uuid))
          ORDER BY version_number DESC, id DESC LIMIT %s""",
        (property_id, case_id, at, at, record_id, limit + 1),
    ).fetchall()
    page = page_result(rows, limit, scope, 'created_at')
    page['items'] = [present_case_offer(row, vis) for row in page['items']]
    page['notice'] = CASE_OFFER_NOTICE
    return page


@app.post(
    '/v1/properties/{property_id}/transaction-cases/{case_id}/case-history-export',
    response_model=CaseHistoryExport,
)
def export_case_history(property_id: UUID, case_id: UUID,
                        access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
    conn, role = access
    require_case_access(conn, property_id, case_id)
    creator_gate(conn, property_id, role)
    try:
        rows = conn.execute(
            f"""SELECT * FROM public.export_transaction_case_history({_TENANT}, %s, %s)""",
            (property_id, case_id),
        ).fetchall()
    except psycopg.Error as exc:
        raise trusted_http_error(exc) from None
    return {
        'property_id': property_id,
        'case_id': case_id,
        'legal_binding': False,
        'title_verified': False,
        'events': rows,
        'notice': CASE_HISTORY_NOTICE,
    }

register_academy_routes(
    app,
    authorized_db=authorized_db,
    require_mfa=require_mfa,
    call_trusted=call_trusted,
    tenant_placeholder=_TENANT,
)

register_advisor_routes(
    app,
    authorized_db=authorized_db,
    require_mfa=require_mfa,
    require_writer_role=require_writer_role,
    call_trusted=call_trusted,
    readable_property=readable_property,
    cursor_context=cursor_context,
    page_result=page_result,
)

app.include_router(
    mount_academy_routes(
        authorized_db=authorized_db,
        require_mfa=require_mfa,
        call_trusted=call_trusted,
        cursor_context=cursor_context,
        page_result=page_result,
        tenant_sql=_TENANT,
    )
)

register_spatial_routes(
    app,
    deps={
        'authorized_db': authorized_db,
        'require_mfa': require_mfa,
        'require_writer_role': require_writer_role,
        'readable_property': readable_property,
        'call_trusted': call_trusted,
        'tenant_expr': _TENANT,
        'page_result': page_result,
        'cursor_context': cursor_context,
    },
)
