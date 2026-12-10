"""Run only against a disposable empty PostgreSQL database; never production."""
import os
from pathlib import Path
from uuid import uuid4
import shutil

import psycopg
import pytest

from scripts.migrate import migrate, provision_runtime, ROOT

DSN = os.getenv('TEST_DATABASE_URL')
pytestmark = pytest.mark.skipif(not DSN, reason='TEST_DATABASE_URL is required for real PostgreSQL tests')
A, B = uuid4(), uuid4()
PA, PB = uuid4(), uuid4()
PASSWORD = 'synthetic-test-only-password-32-chars'


@pytest.fixture(scope='module', autouse=True)
def database():
    assert migrate(DSN)
    assert migrate(DSN) == []
    provision_runtime(DSN, PASSWORD)
    with psycopg.connect(DSN) as conn:
        conn.execute('INSERT INTO properties(id,tenant_id,label,jurisdiction,created_by) VALUES (%s,%s,\'A\',\'KA\',\'alice\'),(%s,%s,\'B\',\'KA\',\'bob\')', (PA,A,PB,B))
        conn.execute("INSERT INTO tenant_memberships VALUES (%s,'alice','owner'),(%s,'bob','viewer')", (A,B))


def runtime(tenant=None, subject='alice'):
    from psycopg.conninfo import make_conninfo
    conn = psycopg.connect(make_conninfo(DSN, user='oydp_app', password=PASSWORD))
    if tenant:
        conn.execute("SELECT set_config('app.tenant_id', %s, true)", (str(tenant),))
    conn.execute("SELECT set_config('app.subject_id', %s, true)", (subject,))
    return conn


def test_runtime_role_has_no_bypass_or_ownership():
    with runtime(A) as conn:
        assert conn.execute('SELECT current_user').fetchone()[0] == 'oydp_app'
        assert conn.execute("SELECT rolsuper,rolbypassrls,rolcreaterole,rolcreatedb FROM pg_roles WHERE rolname=current_user").fetchone() == (False,False,False,False)
        assert not conn.execute('SELECT 1 FROM pg_class WHERE relowner=(SELECT oid FROM pg_roles WHERE rolname=current_user)').fetchone()


def test_no_context_sees_nothing():
    with runtime() as conn:
        assert conn.execute('SELECT id FROM properties').fetchall() == []


def test_cross_tenant_read_update_delete():
    with runtime(A) as conn:
        assert conn.execute('SELECT id FROM properties').fetchall() == [(PA,)]
        assert conn.execute("UPDATE properties SET label='stolen' WHERE id=%s", (PB,)).rowcount == 0
        assert conn.execute('DELETE FROM properties WHERE id=%s', (PB,)).rowcount == 0


def test_cross_tenant_insert_denied():
    with pytest.raises(psycopg.errors.InsufficientPrivilege), runtime(A) as conn:
        conn.execute("INSERT INTO properties(tenant_id,label,jurisdiction) VALUES (%s,'bad','KA')", (B,))


def test_tenant_reassignment_denied():
    with pytest.raises(psycopg.errors.InsufficientPrivilege), runtime(A) as conn:
        conn.execute('UPDATE properties SET tenant_id=%s WHERE id=%s', (B,PA))


def test_membership_subject_filter():
    with runtime(B, 'alice') as conn:
        assert conn.execute('SELECT role FROM tenant_memberships').fetchall() == []
    with runtime(B, 'bob') as conn:
        assert conn.execute('SELECT role FROM tenant_memberships').fetchall() == [('viewer',)]


def test_membership_self_grant_denied():
    with pytest.raises(psycopg.errors.InsufficientPrivilege), runtime(A) as conn:
        conn.execute("INSERT INTO tenant_memberships VALUES (%s,'mallory','owner')", (A,))


def test_context_clears_after_commit():
    with runtime(A) as conn:
        conn.commit()
        assert conn.execute('SELECT id FROM properties').fetchall() == []


def test_legacy_evidence_assertions_frozen_for_runtime():
    # Active claims use record_property_claim; evidence_assertions DML is revoked.
    with pytest.raises(psycopg.errors.InsufficientPrivilege), runtime(A) as conn:
        conn.execute("INSERT INTO evidence_assertions(tenant_id,property_id,assertion_type,assertion_text,source_kind) VALUES (%s,%s,'claim','test','user_claim')", (A,PA))
    with pytest.raises(psycopg.errors.InsufficientPrivilege), runtime(A) as conn:
        conn.execute("INSERT INTO evidence_assertions(tenant_id,property_id,assertion_type,assertion_text,source_kind) VALUES (%s,%s,'claim','test','user_claim')", (A,PB))


def test_privileged_path_cannot_break_lineage():
    with pytest.raises(psycopg.errors.ForeignKeyViolation), psycopg.connect(DSN) as conn:
        conn.execute("INSERT INTO evidence_assertions(tenant_id,property_id,assertion_type,assertion_text,source_kind) VALUES (%s,%s,'claim','test','user_claim')", (A,PB))


def test_checksum_drift_rejected(tmp_path):
    for p in ROOT.glob('*.sql'):
        shutil.copy(p, tmp_path)
    path = tmp_path / '001_property_identity.sql'
    path.write_text(path.read_text() + '\n-- changed\n')
    with pytest.raises(ValueError, match='checksum mismatch'):
        migrate(DSN, tmp_path)


def test_failed_migration_rolls_back(tmp_path):
    for p in ROOT.glob('*.sql'):
        shutil.copy(p, tmp_path)
    (tmp_path / '999_failure.sql').write_text('CREATE TABLE rollback_probe(id int); SELECT missing_column;')
    with pytest.raises(psycopg.errors.UndefinedColumn):
        migrate(DSN, tmp_path)
    with psycopg.connect(DSN) as conn:
        assert conn.execute("SELECT to_regclass('public.rollback_probe')").fetchone() == (None,)
        assert not conn.execute("SELECT 1 FROM schema_migrations WHERE name='999_failure.sql'").fetchone()


@pytest.fixture
def api(monkeypatch):
    from fastapi.testclient import TestClient
    from psycopg.conninfo import make_conninfo
    from app.main import app, access_token_iat
    from app.auth import verified_subject, require_mfa
    monkeypatch.setenv('DATABASE_URL', make_conninfo(DSN, user='oydp_app', password=PASSWORD))
    # Cryptographic validation has separate RSA tests. These exercise the real API,
    # trusted membership lookup and PostgreSQL RLS using an injected verified subject.
    # Fresh synthetic iat keeps membership session posture from blocking fixture subjects.
    app.dependency_overrides[verified_subject] = lambda: 'alice'
    app.dependency_overrides[access_token_iat] = lambda: 2**31 - 1
    app.dependency_overrides[require_mfa] = lambda: True
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def test_api_create_read_and_cross_tenant(api):
    headers = {'X-Tenant-ID': str(A)}
    r = api.post('/v1/properties', headers=headers, json={'label':'New property','jurisdiction':'KA'})
    assert r.status_code == 201, r.text
    property_id = r.json()['id']
    assert r.json()['tenant_id'] == str(A)
    with runtime(A) as conn:
        assert conn.execute("SELECT actor_subject,event_type FROM property_audit_events WHERE property_id=%s", (property_id,)).fetchall() == [('alice','property.created')]
    with runtime(B) as conn:
        assert conn.execute('SELECT id FROM property_audit_events').fetchall() == []
    assert api.get('/v1/properties/'+property_id, headers=headers).json()['label'] == 'New property'
    assert api.get('/v1/properties/'+str(PB), headers=headers).status_code == 404
    assert api.get('/v1/properties/'+property_id, headers={'X-Tenant-ID':str(B)}).status_code == 403
    assert api.post('/v1/properties', headers={'X-Tenant-ID':str(B)}, json={'label':'bad','jurisdiction':'KA'}).status_code == 403


def test_feasibility_requires_active_tenant_membership_and_returns_a_private_calculation(api):
    url = '/v1/feasibility/worksheets/calculate'
    payload = {
        'initial_capital_paise': 10000,
        'years': [{'capital_paise': 0, 'operating_paise': 0, 'revenue_paise': 11000}],
        'discount_bps': 1000,
        'sensitivity_bps': 1000,
    }
    denied = api.post(url, headers={'X-Tenant-ID': str(B)}, json=payload)
    assert denied.status_code == 403
    assert 'base' not in denied.json()

    allowed = api.post(url, headers={'X-Tenant-ID': str(A)}, json=payload)
    assert allowed.status_code == 200, allowed.text
    assert allowed.headers['cache-control'] == 'no-store'
    assert allowed.json()['base']['npv_paise'] == 0
    assert allowed.json()['base']['break_even_year'] == 1
    assert allowed.json()['base']['irr_pct'] == '10.0000'

    malformed = api.post(url, headers={'X-Tenant-ID': str(A)}, json=payload | {'years': []})
    assert malformed.status_code == 422
    assert malformed.json() == {'detail': 'Invalid request'}


def test_market_comparables_enforces_membership_and_authorized_observations(api):
    url = '/v1/market-comparables/range'
    subject = {
        'region': 'hyderabad', 'market_area': 'Hyderabad / Jubilee Hills',
        'property_type': 'plot', 'area': '100', 'area_unit': 'sqm', 'area_basis': 'plot',
    }
    comparable = subject | {
        'observed_on': '2026-01-10', 'consideration_paise': 10_000_000,
        'observation_type': 'closed_sale', 'source_kind': 'manual_authorized',
        'record_reference': 'Synthetic record A', 'authorized_use': True,
    }
    payload = {
        'subject': subject, 'as_of': '2026-04-01', 'lookback_days': 365,
        'observation_type': 'closed_sale', 'comparables': [comparable],
    }
    denied = api.post(url, headers={'X-Tenant-ID': str(B)}, json=payload)
    assert denied.status_code == 403
    allowed = api.post(url, headers={'X-Tenant-ID': str(A)}, json=payload)
    assert allowed.status_code == 200, allowed.text
    assert allowed.headers['cache-control'] == 'no-store'
    assert allowed.json()['range'] is None
    assert allowed.json()['matched'][0]['record_reference'] == 'Synthetic record A'
    invalid = payload | {'comparables': [comparable | {'authorized_use': False}]}
    assert api.post(url, headers={'X-Tenant-ID': str(A)}, json=invalid).status_code == 422


def test_api_viewer_cannot_create(api):
    from app.main import app
    from app.auth import verified_subject
    app.dependency_overrides[verified_subject] = lambda: 'bob'
    headers = {'X-Tenant-ID':str(B)}
    assert api.get('/v1/properties/'+str(PB), headers=headers).status_code == 200
    assert api.post('/v1/properties', headers=headers, json={'label':'bad','jurisdiction':'KA'}).status_code == 403


def test_api_revoked_membership_denied(api):
    with psycopg.connect(DSN) as conn:
        conn.execute("INSERT INTO tenant_memberships VALUES (%s,'temporary','viewer')", (B,))
    from app.main import app
    from app.auth import verified_subject
    app.dependency_overrides[verified_subject] = lambda: 'temporary'
    headers = {'X-Tenant-ID':str(B)}
    assert api.get('/v1/properties/'+str(PB), headers=headers).status_code == 404
    with psycopg.connect(DSN) as conn:
        conn.execute("DELETE FROM tenant_memberships WHERE tenant_id=%s AND subject_id='temporary'", (B,))
    assert api.get('/v1/properties/'+str(PB), headers=headers).status_code == 403


@pytest.mark.parametrize('payload', [
    {'label':' ','jurisdiction':'KA'},
    {'label':'ok','jurisdiction':'KA','tenant_id':str(B)},
    {'label':'ok','jurisdiction':'KA','id':str(PB)},
])
def test_api_rejects_invalid_or_server_owned_fields(api, payload):
    assert api.post('/v1/properties', headers={'X-Tenant-ID':str(A)}, json=payload).status_code == 422


def test_api_rejects_privileged_database(api, monkeypatch):
    monkeypatch.setenv('DATABASE_URL', DSN)
    assert api.get('/v1/properties/'+str(PA), headers={'X-Tenant-ID':str(A)}).status_code == 503


def test_api_full_signed_token_journey(api, monkeypatch):
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from cryptography.hazmat.primitives.asymmetric import rsa
    import jwt
    from app.main import app
    app.dependency_overrides.clear()
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setenv('OIDC_ISSUER', 'https://id.example.test')
    monkeypatch.setenv('OIDC_AUDIENCE', 'oydp-api')
    monkeypatch.setenv('OIDC_JWKS_URL', 'https://id.example.test/keys')
    class Keys:
        def get_signing_key_from_jwt(self, token):
            return SimpleNamespace(key=key.public_key())
    monkeypatch.setattr('app.auth.jwks_client', lambda _: Keys())
    now = int(datetime.now(timezone.utc).timestamp())
    token = jwt.encode(dict(iss='https://id.example.test',aud='oydp-api',sub='alice',iat=now,exp=now+300,
                            auth_time=now,amr=['mfa']), key,
                       algorithm='RS256', headers={'kid':'test','typ':'at+jwt'})
    headers = {'X-Tenant-ID':str(A), 'Authorization':'Bearer '+token}
    r = api.post('/v1/properties', headers=headers, json={'label':'Signed request','jurisdiction':'KA'})
    assert r.status_code == 201, r.text
    assert api.get('/v1/properties/'+r.json()['id'], headers=headers).status_code == 200
    claims_url='/v1/properties/'+r.json()['id']+'/claims'
    claim=api.post(claims_url,headers=headers,json={'statement':'Signed and explicitly unverified'})
    assert claim.status_code==201,claim.text
    assert claim.json()['created_by']=='alice' and claim.json()['verification_status']=='unverified'
    assert api.get(claims_url,headers=headers).json()['items'][0]['id']==claim.json()['id']
    assert r.json()['id'] in [item['id'] for item in api.get('/v1/properties',headers=headers).json()['items']]
    assert api.post(claims_url,headers={'X-Tenant-ID':str(A)},json={'statement':'No token'}).status_code==401
    assert api.get('/v1/properties/'+str(PA), headers={'X-Tenant-ID':str(A)}).status_code == 401


@pytest.mark.parametrize('statement', ["UPDATE property_audit_events SET actor_subject='mallory'", "DELETE FROM property_audit_events"])
def test_audit_mutation_denied(statement):
    with pytest.raises(psycopg.errors.InsufficientPrivilege), runtime(A) as conn:
        conn.execute(statement)


def test_audit_failure_rolls_back_property(api):
    # Abort the gated audit helper; verify no orphan property commits.
    with psycopg.connect(DSN) as conn:
        conn.execute('REVOKE EXECUTE ON FUNCTION public.record_property_created_audit(uuid,uuid) FROM oydp_app')
    try:
        r = api.post('/v1/properties', headers={'X-Tenant-ID':str(A)}, json={'label':'must-rollback','jurisdiction':'KA'})
        assert r.status_code == 503
        with runtime(A) as conn:
            assert conn.execute("SELECT id FROM properties WHERE label='must-rollback'").fetchall() == []
    finally:
        with psycopg.connect(DSN) as conn:
            conn.execute('GRANT EXECUTE ON FUNCTION public.record_property_created_audit(uuid,uuid) TO oydp_app')


def test_runtime_cannot_forge_property_audit_events():
    with pytest.raises(psycopg.errors.InsufficientPrivilege), runtime(A) as conn:
        conn.execute(
            "INSERT INTO property_audit_events(tenant_id,property_id,actor_subject,event_type) VALUES(%s,%s,'alice','property.created')",
            (A, PA),
        )


@pytest.fixture
def private_record(api):
    from datetime import datetime, timedelta, timezone
    from app.main import app
    from app.auth import verified_subject
    peer = 'peer-' + str(uuid4())
    with psycopg.connect(DSN) as conn:
        conn.execute("INSERT INTO tenant_memberships VALUES (%s,%s,'viewer')", (A,peer))
    headers = {'X-Tenant-ID':str(A)}
    r = api.post('/v1/properties', headers=headers, json={'label':'Private record','jurisdiction':'KA'})
    assert r.status_code == 201, r.text
    pid = r.json()['id']
    expiry = (datetime.now(timezone.utc)+timedelta(days=1)).isoformat()
    def as_subject(subject):
        app.dependency_overrides[verified_subject] = lambda: subject
    return pid, peer, headers, {'recipient_subject':peer, 'expires_at':expiry}, as_subject


def test_same_tenant_private_and_audit_hidden(api, private_record):
    pid,peer,h,data,as_subject = private_record
    as_subject(peer)
    assert api.get('/v1/properties/'+pid, headers=h).status_code == 404
    with runtime(A,peer) as conn:
        assert conn.execute('SELECT id FROM properties').fetchall() == []
        assert conn.execute('SELECT id FROM property_audit_events').fetchall() == []


def test_canonical_share_read_revoke(api, private_record):
    pid,peer,h,data,as_subject = private_record
    url = '/v1/properties/'+pid+'/access'
    assert api.put(url,headers=h,json=data).json() == {'changed':True}
    assert api.put(url,headers=h,json=data).json() == {'changed':False}
    as_subject(peer)
    assert api.get('/v1/properties/'+pid,headers=h).status_code == 200
    # A read grant cannot authorize evidence writes or resharing.
    with pytest.raises(psycopg.errors.InsufficientPrivilege), runtime(A,peer) as conn:
        conn.execute("INSERT INTO evidence_assertions(tenant_id,property_id,assertion_type,assertion_text,source_kind) VALUES(%s,%s,'claim','not allowed','user_claim')",(A,pid))
    assert api.put(url,headers=h,json={'recipient_subject':'alice','expires_at':data['expires_at']}).status_code == 404
    as_subject('alice')
    assert api.request('DELETE',url,headers=h,json={'recipient_subject':peer}).json() == {'changed':True}
    assert api.request('DELETE',url,headers=h,json={'recipient_subject':peer}).json() == {'changed':False}
    as_subject(peer)
    assert api.get('/v1/properties/'+pid,headers=h).status_code == 404
    with psycopg.connect(DSN) as conn:
        assert conn.execute("SELECT event_type FROM property_audit_events WHERE property_id=%s ORDER BY created_at,id",(pid,)).fetchall() == [('property.created',),('access.granted',),('access.revoked',)]


@pytest.mark.parametrize('recipient', ['alice','nonmember','bob'])
def test_invalid_share_target_denied(api, private_record, recipient):
    pid,peer,h,data,_ = private_record
    data['recipient_subject'] = recipient
    assert api.put('/v1/properties/'+pid+'/access',headers=h,json=data).status_code == 404


@pytest.mark.parametrize('days', [-1,31])
def test_canonical_invalid_expiry(api, private_record, days):
    from datetime import datetime,timedelta,timezone
    pid,peer,h,data,_ = private_record
    data['expires_at']=(datetime.now(timezone.utc)+timedelta(days=days)).isoformat()
    assert api.put('/v1/properties/'+pid+'/access',headers=h,json=data).status_code == 422


def test_expired_grant_denied(api, private_record):
    pid,peer,h,data,as_subject = private_record
    assert api.put('/v1/properties/'+pid+'/access',headers=h,json=data).status_code == 200
    with psycopg.connect(DSN) as conn:
        conn.execute("UPDATE property_read_grants SET expires_at=clock_timestamp()-interval '1 second' WHERE property_id=%s",(pid,))
    as_subject(peer)
    assert api.get('/v1/properties/'+pid,headers=h).status_code == 404


def test_granted_member_removal_denies_access(api, private_record):
    pid,peer,h,data,as_subject = private_record
    assert api.put('/v1/properties/'+pid+'/access',headers=h,json=data).status_code == 200
    with psycopg.connect(DSN) as conn:
        conn.execute('DELETE FROM tenant_memberships WHERE tenant_id=%s AND subject_id=%s',(A,peer))
    as_subject(peer)
    assert api.get('/v1/properties/'+pid,headers=h).status_code == 403
    with psycopg.connect(DSN) as conn:
        conn.execute("INSERT INTO tenant_memberships VALUES(%s,%s,'viewer')",(A,peer))
    assert api.get('/v1/properties/'+pid,headers=h).status_code == 404


def test_no_mfa_sensitive_routes_denied(api, private_record):
    from app.main import app
    from app.auth import require_mfa
    from fastapi import HTTPException
    pid,peer,h,data,_ = private_record
    def denied(): raise HTTPException(403,'MFA required')
    app.dependency_overrides[require_mfa] = denied
    assert api.post('/v1/properties',headers=h,json={'label':'blocked','jurisdiction':'KA'}).status_code == 403
    assert api.put('/v1/properties/'+pid+'/access',headers=h,json=data).status_code == 403
    assert api.request('DELETE','/v1/properties/'+pid+'/access',headers=h,json={'recipient_subject':peer}).status_code == 403
    assert api.patch('/v1/properties/'+pid,headers=h,json={'label':'blocked','jurisdiction':'KA'}).status_code == 403
    assert api.put('/v1/properties/'+pid+'/writers',headers=h,json=data).status_code == 403
    assert api.request('DELETE','/v1/properties/'+pid+'/writers',headers=h,json={'recipient_subject':peer}).status_code == 403
    assert api.post('/v1/properties/'+pid+'/identifiers', headers=h, json={'scheme':'survey','identifier_value':'S-1'}).status_code == 403
    assert api.post('/v1/sources', headers=h, json={'name':'Blocked source','origin':'user_supplied','jurisdiction':'KA'}).status_code == 403
    assert api.post('/v1/sources/'+str(uuid4())+'/withdrawal', headers=h, json={'reason':'Blocked'}).status_code == 403
    assert api.post('/v1/properties/'+pid+'/reviews', headers=h, json={'disposition':'recorded','statement':'Not title'}).status_code == 403
    assert api.post(
        '/v1/properties/'+pid+'/evidence-conflict-dispositions',
        headers=h,
        json={
            'signal_kind': 'identifier_conflict',
            'signal_id': str(uuid4()),
            'outcome': 'noted',
            'reason': 'MFA required for conflict disposition',
        },
    ).status_code == 403
    assert api.post('/v1/dedup-candidates/generate', headers=h).status_code == 403
    assert api.post(
        '/v1/dedup-candidates/'+str(uuid4())+'/reviews',
        headers=h,
        json={'outcome': 'keep_separate', 'reason': 'MFA required for dedup review'},
    ).status_code == 403
    assert api.post('/v1/properties/'+pid+'/consents', headers=h, json={'purpose':'passport_export'}).status_code == 403
    assert api.request('DELETE', '/v1/properties/'+pid+'/consents', headers=h, json={'purpose':'passport_export'}).status_code == 403
    denied_export = api.post('/v1/properties/'+pid+'/exports', headers=h)
    assert denied_export.status_code == 403
    assert 'Private record' not in denied_export.text
    assert api.post(
        '/v1/ownership-action-rules',
        headers=h,
        json={
            'rule_key': 'mfa-blocked',
            'applicability_jurisdiction': 'KA',
            'effective_from': '2020-01-01T00:00:00+00:00',
            'suggested_title': 'Blocked suggestion',
            'suggested_body': 'Must require MFA',
            'source_label': 'Synthetic source',
            'source_context': 'Synthetic advisory context for MFA gate',
            'acknowledgment_text': 'I acknowledge this is advisory only',
        },
    ).status_code == 403
    assert api.post(
        '/v1/properties/'+pid+'/ownership-actions/from-suggestion',
        headers=h,
        json={
            'rule_version_id': str(uuid4()),
            'acknowledgment_text': 'I acknowledge this is advisory only',
        },
    ).status_code == 403
    assert api.put(
        '/v1/notification-preferences',
        headers=h,
        json={'channel': 'in_app', 'opted_in': True},
    ).status_code == 403
    assert api.post('/v1/notifications/process', headers=h).status_code == 403
    assert api.post('/v1/properties/'+pid+'/ownership-actions', headers=h, json={
        'title': 'Blocked task', 'body': 'MFA required for ownership actions',
    }).status_code == 403


def test_share_audit_failure_is_atomic(api, private_record):
    pid,peer,h,data,_ = private_record
    with psycopg.connect(DSN) as conn:
        conn.execute("ALTER TABLE property_audit_events ADD CONSTRAINT injected_grant_failure CHECK(event_type<>'access.granted') NOT VALID")
    try:
        assert api.put('/v1/properties/'+pid+'/access',headers=h,json=data).status_code == 503
        with psycopg.connect(DSN) as conn:
            assert not conn.execute('SELECT 1 FROM property_read_grants WHERE property_id=%s',(pid,)).fetchone()
    finally:
        with psycopg.connect(DSN) as conn:
            conn.execute('ALTER TABLE property_audit_events DROP CONSTRAINT injected_grant_failure')


def test_cannot_forge_grants_directly(api, private_record):
    pid,peer,_,data,_ = private_record
    with pytest.raises(psycopg.errors.InsufficientPrivilege), runtime(A,peer) as conn:
        conn.execute('INSERT INTO property_read_grants VALUES(%s,%s,%s,%s,false)',(A,pid,peer,data['expires_at']))


def test_unattributed_property_fails_closed(api):
    pid=uuid4()
    with psycopg.connect(DSN) as conn:
        conn.execute("INSERT INTO properties(id,tenant_id,label,jurisdiction,created_by) VALUES(%s,%s,'Legacy unknown','KA',NULL)",(pid,A))
    assert api.get('/v1/properties/'+str(pid),headers={'X-Tenant-ID':str(A)}).status_code == 404


def test_access_function_privileges():
    with psycopg.connect(DSN) as conn:
        row=conn.execute("SELECT prosecdef,proconfig,NOT EXISTS(SELECT 1 FROM aclexplode(proacl) a WHERE a.grantee=0 AND a.privilege_type='EXECUTE') FROM pg_proc WHERE oid='public.set_property_read_access(uuid,uuid,text,timestamptz)'::regprocedure").fetchone()
        assert row == (True,['search_path=pg_catalog, pg_temp'],True)


def test_canonical_revocation_waits_for_grant_reader(api, private_record):
    pid,peer,h,data,_ = private_record
    assert api.put('/v1/properties/'+pid+'/access',headers=h,json=data).status_code == 200
    with runtime(A,peer) as reader:
        assert reader.execute('SELECT 1 FROM property_read_grants WHERE property_id=%s FOR SHARE',(pid,)).fetchone()
        with pytest.raises(psycopg.errors.LockNotAvailable), runtime(A) as revoker:
            revoker.execute("SET LOCAL lock_timeout='100ms'")
            revoker.execute('SELECT public.set_property_read_access(%s,%s,%s,NULL)',(A,pid,peer))
    assert api.request('DELETE','/v1/properties/'+pid+'/access',headers=h,json={'recipient_subject':peer}).status_code == 200


def test_migration_attributes_only_audited_records(tmp_path):
    from psycopg import sql
    from psycopg.conninfo import make_conninfo
    name='oydp_upgrade_'+uuid4().hex
    upgrade=make_conninfo(DSN, dbname=name)
    with psycopg.connect(DSN,autocommit=True) as conn:
        conn.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(name)))
    try:
        for path in ROOT.glob('*.sql'):
            if path.name<'006': shutil.copy(path,tmp_path)
        migrate(upgrade,tmp_path)
        known,unknown=uuid4(),uuid4()
        with psycopg.connect(upgrade) as conn:
            conn.execute("INSERT INTO tenant_memberships VALUES(%s,'alice','owner')",(A,))
            for pid in (known,unknown):
                conn.execute("INSERT INTO properties(id,tenant_id,label,jurisdiction) VALUES(%s,%s,'Legacy','KA')",(pid,A))
            conn.execute("INSERT INTO property_audit_events(tenant_id,property_id,actor_subject,event_type) VALUES(%s,%s,'alice','property.created')",(A,known))
        assert migrate(upgrade)==['006_private_property_access.sql','007_attributed_claims.sql','008_property_corrections.sql','009_correction_single_record.sql','010_document_quarantine.sql','011_write_grant_pages.sql','012_trusted_evidence.sql','013_audit_outbox.sql','014_diligence_requests.sql','015_claim_source_attribution.sql','016_document_attribution.sql','017_document_identifier_attribution.sql','018_review_claim_attribution.sql','019_review_document_identifier_attribution.sql','020_runtime_audit_and_source_gates.sql','021_membership_session_posture.sql','022_evidence_conflict_disposition.sql','023_property_dedup_candidates.sql','024_passport_and_ownership_actions.sql','025_collaboration_invitations_evidence_requests.sql','026_ownership_action_rule_suggestions.sql','027_transaction_legal_workspace.sql','028_property_candidate_search_corrections.sql','029_academy_course_completion.sql','030_ownership_action_notifications.sql','031_ownership_action_assignments_inbox.sql','032_ai_property_advisor.sql','033_passport_timeline_shares_lifecycle.sql','034_academy_introductory_tracks.sql','035_spatialledger_gis.sql']
        provision_runtime(upgrade,PASSWORD)
        with psycopg.connect(make_conninfo(upgrade,user='oydp_app',password=PASSWORD)) as conn:
            conn.execute("SELECT set_config('app.tenant_id',%s,true),set_config('app.subject_id','alice',true)",(str(A),))
            assert conn.execute('SELECT id,created_by FROM properties').fetchall()==[(known,'alice')]
    finally:
        with psycopg.connect(DSN,autocommit=True) as conn:
            conn.execute(sql.SQL('DROP DATABASE {} WITH (FORCE)').format(sql.Identifier(name)))



def test_combined_migrations_upgrade_main_028_with_existing_correction_audit(tmp_path):
    from psycopg import sql
    from psycopg.conninfo import make_conninfo

    name = 'oydp_upgrade_028_test_' + uuid4().hex
    upgrade = make_conninfo(DSN, dbname=name)
    with psycopg.connect(DSN, autocommit=True) as conn:
        conn.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(name)))
    try:
        baseline = sorted(path for path in ROOT.glob('[0-9][0-9][0-9]_*.sql') if int(path.name[:3]) <= 28)
        for path in baseline:
            shutil.copy(path, tmp_path)
        assert migrate(upgrade, tmp_path) == [path.name for path in baseline]
        tenant, prop = uuid4(), uuid4()
        with psycopg.connect(upgrade) as conn:
            before = dict(conn.execute('SELECT name, checksum FROM schema_migrations').fetchall())
            conn.execute("INSERT INTO tenant_memberships VALUES (%s, 'upgrade-owner', 'owner')", (tenant,))
            conn.execute(
                "INSERT INTO properties (id, tenant_id, label, jurisdiction, created_by) "
                "VALUES (%s, %s, 'Existing property', 'Bengaluru Urban', 'upgrade-owner')",
                (prop, tenant),
            )
            conn.execute(
                "INSERT INTO property_audit_events (tenant_id, property_id, actor_subject, event_type) "
                "VALUES (%s, %s, 'upgrade-owner', 'correction.requested')",
                (tenant, prop),
            )
        applied = migrate(upgrade)
        assert [int(migration[:3]) for migration in applied] == list(range(29, 36))
        assert migrate(upgrade) == []
        with psycopg.connect(upgrade) as conn:
            after = dict(conn.execute('SELECT name, checksum FROM schema_migrations').fetchall())
            assert {key: after[key] for key in before} == before
            assert conn.execute(
                "SELECT count(*) FROM property_audit_events "
                "WHERE tenant_id=%s AND property_id=%s AND event_type='correction.requested'",
                (tenant, prop),
            ).fetchone() == (1,)
    finally:
        with psycopg.connect(DSN, autocommit=True) as conn:
            conn.execute(sql.SQL('DROP DATABASE {} WITH (FORCE)').format(sql.Identifier(name)))


def test_downgraded_creator_cannot_share_or_write_evidence(api, private_record):
    pid,peer,h,data,_ = private_record
    with psycopg.connect(DSN) as conn:
        conn.execute("UPDATE tenant_memberships SET role='viewer' WHERE tenant_id=%s AND subject_id='alice'",(A,))
    try:
        assert api.get('/v1/properties/'+pid,headers=h).status_code == 200
        assert api.put('/v1/properties/'+pid+'/access',headers=h,json=data).status_code == 404
        with pytest.raises(psycopg.errors.InsufficientPrivilege), runtime(A) as conn:
            conn.execute("INSERT INTO evidence_assertions(tenant_id,property_id,assertion_type,assertion_text,source_kind) VALUES(%s,%s,'claim','denied after downgrade','user_claim')",(A,pid))
        with pytest.raises(psycopg.errors.InsufficientPrivilege), runtime(A) as conn:
            conn.execute("INSERT INTO property_audit_events(tenant_id,property_id,actor_subject,event_type) VALUES(%s,%s,'alice','diligence.noted')",(A,pid))
    finally:
        with psycopg.connect(DSN) as conn:
            conn.execute("UPDATE tenant_memberships SET role='owner' WHERE tenant_id=%s AND subject_id='alice'",(A,))


@pytest.fixture
def discovery(api):
    from app.main import app
    from app.auth import verified_subject
    tenant=uuid4()
    owner='creator-'+str(uuid4());reader='reader-'+str(uuid4())
    with psycopg.connect(DSN) as conn:
        conn.execute("INSERT INTO tenant_memberships VALUES(%s,%s,'owner'),(%s,%s,'viewer')",(tenant,owner,tenant,reader))
    def as_subject(subject): app.dependency_overrides[verified_subject]=lambda:subject
    as_subject(owner)
    h={'X-Tenant-ID':str(tenant)}
    def create(label='Candidate'):
        response=api.post('/v1/properties',headers=h,json={'label':label,'jurisdiction':'KA'})
        assert response.status_code==201,response.text
        return response.json()['id']
    return tenant,owner,reader,h,create,as_subject


def test_property_pages_empty_ties_and_bounded_navigation(api, discovery):
    tenant,owner,reader,h,create,as_subject=discovery
    assert api.get('/v1/properties',headers=h).json()=={'items':[],'next_cursor':None}
    ids=[create(str(i)) for i in range(5)]
    with psycopg.connect(DSN) as conn:
        conn.execute("UPDATE properties SET created_at='2026-01-01T00:00:00Z' WHERE tenant_id=%s",(tenant,))
    found=[];cursor=None
    for _ in range(3):
        params={'limit':2}
        if cursor: params['cursor']=cursor
        response=api.get('/v1/properties',headers=h,params=params)
        assert response.status_code==200,response.text
        page=response.json();found += [r['id'] for r in page['items']];cursor=page['next_cursor']
        assert len(page['items'])<=2 and 'total' not in page
    assert found==sorted(ids,reverse=True) and cursor is None
    for value in [0,101]:
        assert api.get('/v1/properties',headers=h,params={'limit':value}).status_code==422


def test_property_cursor_does_not_duplicate_after_new_insert(api, discovery):
    tenant,_,_,h,create,_=discovery
    ids=[create() for _ in range(3)]
    first=api.get('/v1/properties',headers=h,params={'limit':1}).json()
    new_id=create('Newer after first page')
    after=api.get('/v1/properties',headers=h,params={'limit':100,'cursor':first['next_cursor']}).json()
    assert new_id not in [r['id'] for r in after['items']]
    assert set(ids)=={first['items'][0]['id']}|{r['id'] for r in after['items']}


def test_property_pages_apply_private_grants_and_revocation(api, discovery):
    from datetime import datetime,timedelta,timezone
    tenant,owner,reader,h,create,as_subject=discovery
    hidden,shared=create('Hidden'),create('Shared')
    data={'recipient_subject':reader,'expires_at':(datetime.now(timezone.utc)+timedelta(days=1)).isoformat()}
    assert api.put('/v1/properties/'+shared+'/access',headers=h,json=data).status_code==200
    as_subject(reader)
    page=api.get('/v1/properties',headers=h).json()
    assert [r['id'] for r in page['items']]==[shared] and hidden not in str(page)
    as_subject(owner)
    assert api.request('DELETE','/v1/properties/'+shared+'/access',headers=h,json={'recipient_subject':reader}).status_code==200
    as_subject(reader)
    assert api.get('/v1/properties',headers=h).json()['items']==[]


def test_property_cursor_bound_to_tenant_and_subject(api, discovery):
    tenant,owner,reader,h,create,as_subject=discovery
    create();create()
    cursor=api.get('/v1/properties',headers=h,params={'limit':1}).json()['next_cursor']
    as_subject(reader)
    assert api.get('/v1/properties',headers=h,params={'cursor':cursor}).status_code==422
    with psycopg.connect(DSN) as conn:
        conn.execute("INSERT INTO tenant_memberships VALUES(%s,%s,'owner')",(B,owner))
    as_subject(owner)
    assert api.get('/v1/properties',headers={'X-Tenant-ID':str(B)},params={'cursor':cursor}).status_code==422


def test_claims_are_unverified_attributed_and_audited(api, discovery):
    tenant,owner,reader,h,create,_=discovery
    pid=create();url='/v1/properties/'+pid+'/claims'
    assert api.get(url,headers=h).json()=={'items':[],'next_cursor':None}
    response=api.post(url,headers=h,json={'statement':' Applicant claims an interest; not verified. '})
    assert response.status_code==201,response.text
    claim=response.json()
    assert claim['kind']=='user_claim' and claim['verification_status']=='unverified'
    assert claim['created_by']==owner and claim['property_id']==pid and claim['tenant_id']==str(tenant)
    assert claim['statement']=='Applicant claims an interest; not verified.'
    with runtime(tenant,owner) as conn:
        assert conn.execute("SELECT claim_id,actor_subject FROM property_audit_events WHERE event_type='claim.recorded' AND property_id=%s",(pid,)).fetchall()==[( __import__('uuid').UUID(claim['id']),owner)]
    assert api.get(url,headers=h).json()['items']==[claim]


@pytest.mark.parametrize('extra',[
    {'kind':'official_observation'}, {'verification_status':'verified'}, {'created_by':'forged'},
    {'tenant_id':str(B)}, {'property_id':str(PB)}, {'recorded_at':'2026-01-01T00:00:00Z'},
])
def test_claim_rejects_forged_metadata(api, discovery, extra):
    _,_,_,h,create,_=discovery;pid=create()
    assert api.post('/v1/properties/'+pid+'/claims',headers=h,json={'statement':'Unverified',**extra}).status_code==422


@pytest.mark.parametrize('statement',[' ','x'*10001])
def test_invalid_claim_statements(api, discovery, statement):
    _,_,_,h,create,_=discovery;pid=create()
    response=api.post('/v1/properties/'+pid+'/claims',headers=h,json={'statement':statement})
    assert response.status_code==422
    assert response.json()=={'detail':'Invalid request'}


def test_claim_pages_tied_times_and_cursor_scope(api, discovery):
    tenant,owner,reader,h,create,_=discovery
    pid,other=create(),create();url='/v1/properties/'+pid+'/claims'
    ids=[]
    for i in range(5):
        response=api.post(url,headers=h,json={'statement':str(i)})
        assert response.status_code==201,response.text
        ids.append(response.json()['id'])
    with psycopg.connect(DSN) as conn:
        conn.execute("UPDATE property_claims SET recorded_at='2026-01-01T00:00:00Z' WHERE property_id=%s",(pid,))
    first=api.get(url,headers=h,params={'limit':2}).json()
    assert api.get('/v1/properties/'+other+'/claims',headers=h,params={'cursor':first['next_cursor']}).status_code==422
    assert api.get('/v1/properties',headers=h,params={'cursor':first['next_cursor']}).status_code==422
    found=[r['id'] for r in first['items']];cursor=first['next_cursor']
    while cursor:
        response=api.get(url,headers=h,params={'limit':2,'cursor':cursor})
        assert response.status_code==200,response.text
        page=response.json();found += [r['id'] for r in page['items']];cursor=page['next_cursor']
    assert found==sorted(ids,reverse=True)


def test_claim_readers_cannot_append_and_revocation_denies_history(api, discovery):
    from datetime import datetime,timedelta,timezone
    tenant,owner,reader,h,create,as_subject=discovery
    pid=create();url='/v1/properties/'+pid+'/claims'
    assert api.post(url,headers=h,json={'statement':'User claim only'}).status_code==201
    as_subject(reader)
    assert api.get(url,headers=h).status_code==404
    as_subject(owner)
    assert api.put('/v1/properties/'+pid+'/access',headers=h,json={'recipient_subject':reader,'expires_at':(datetime.now(timezone.utc)+timedelta(days=1)).isoformat()}).status_code==200
    as_subject(reader)
    assert len(api.get(url,headers=h).json()['items'])==1
    assert api.post(url,headers=h,json={'statement':'Forbidden reader claim'}).status_code==404
    with pytest.raises(psycopg.errors.InsufficientPrivilege), runtime(tenant,reader) as conn:
        conn.execute("INSERT INTO property_claims(tenant_id,property_id,statement) VALUES(%s,%s,'forbidden')",(tenant,pid))
    as_subject(owner)
    api.request('DELETE','/v1/properties/'+pid+'/access',headers=h,json={'recipient_subject':reader})
    as_subject(reader)
    assert api.get(url,headers=h).status_code==404


def test_claim_sensitive_actions_require_mfa_and_current_write_role(api, discovery):
    from app.main import app
    from app.auth import require_mfa
    from fastapi import HTTPException
    tenant,owner,_,h,create,_=discovery;pid=create();url='/v1/properties/'+pid+'/claims'
    def denied(): raise HTTPException(403,'MFA required')
    app.dependency_overrides[require_mfa]=denied
    assert api.post(url,headers=h,json={'statement':'No MFA'}).status_code==403
    app.dependency_overrides[require_mfa]=lambda:True
    with psycopg.connect(DSN) as conn:
        conn.execute("UPDATE tenant_memberships SET role='viewer' WHERE tenant_id=%s AND subject_id=%s",(tenant,owner))
    assert api.post(url,headers=h,json={'statement':'No write role'}).status_code==403


def test_claim_audit_failure_rolls_back_ledger(api, discovery):
    tenant,owner,_,h,create,_=discovery;pid=create()
    with psycopg.connect(DSN) as conn:
        conn.execute("ALTER TABLE property_audit_events ADD CONSTRAINT injected_claim_failure CHECK(event_type<>'claim.recorded') NOT VALID")
    try:
        assert api.post('/v1/properties/'+pid+'/claims',headers=h,json={'statement':'Must roll back'}).status_code==503
        with runtime(tenant,owner) as conn:
            assert conn.execute('SELECT id FROM property_claims').fetchall()==[]
    finally:
        with psycopg.connect(DSN) as conn:
            conn.execute('ALTER TABLE property_audit_events DROP CONSTRAINT injected_claim_failure')


@pytest.mark.parametrize('operation',["UPDATE property_claims SET statement='changed'",'DELETE FROM property_claims'])
def test_claims_are_immutable_for_runtime(api, discovery, operation):
    tenant,owner,_,h,create,_=discovery;pid=create()
    assert api.post('/v1/properties/'+pid+'/claims',headers=h,json={'statement':'Original'}).status_code==201
    with pytest.raises(psycopg.errors.InsufficientPrivilege), runtime(tenant,owner) as conn:
        conn.execute(operation)


def test_claim_audit_tenant_integrity_even_for_admin(api, discovery):
    tenant,owner,_,h,create,_=discovery;pid=create()
    claim=api.post('/v1/properties/'+pid+'/claims',headers=h,json={'statement':'Original'}).json()['id']
    with pytest.raises(psycopg.errors.ForeignKeyViolation), psycopg.connect(DSN) as conn:
        conn.execute("INSERT INTO property_audit_events(tenant_id,property_id,actor_subject,event_type,claim_id) VALUES(%s,%s,'bob','claim.recorded',%s)",(B,PB,claim))


def test_claim_database_rejects_official_classification(api, discovery):
    tenant,owner,_,_,create,_=discovery;pid=create()
    # Runtime cannot INSERT claims directly; table CHECK still refuses non-user_claim kinds.
    with pytest.raises(psycopg.errors.InsufficientPrivilege), runtime(tenant,owner) as conn:
        conn.execute("INSERT INTO property_claims(tenant_id,property_id,statement) VALUES(%s,%s,'blocked direct insert')",(tenant,pid))
    with pytest.raises(psycopg.errors.CheckViolation), psycopg.connect(DSN) as conn:
        conn.execute(
            "INSERT INTO property_claims(tenant_id,property_id,created_by,statement,kind) VALUES(%s,%s,%s,'Not official','official_observation')",
            (tenant, pid, owner),
        )


def test_claims_cross_tenant_hidden_even_with_valid_other_membership(api, discovery):
    tenant,owner,_,h,create,as_subject=discovery;pid=create()
    api.post('/v1/properties/'+pid+'/claims',headers=h,json={'statement':'Private claim'})
    with psycopg.connect(DSN) as conn:
        conn.execute("INSERT INTO tenant_memberships VALUES(%s,%s,'owner')",(B,owner))
    assert api.get('/v1/properties/'+pid+'/claims',headers={'X-Tenant-ID':str(B)}).status_code==404
    assert api.post('/v1/properties/'+pid+'/claims',headers={'X-Tenant-ID':str(B)},json={'statement':'Forged tenant'}).status_code==404


def test_valid_forged_navigation_cursor_does_not_authorize_records(api, discovery):
    from app.pagination import page_scope,encode_cursor
    from datetime import datetime,timezone
    tenant,owner,reader,h,create,as_subject=discovery;create()
    token=encode_cursor(page_scope('properties',str(tenant),reader),datetime(2099,1,1,tzinfo=timezone.utc),uuid4())
    as_subject(reader)
    assert api.get('/v1/properties',headers=h,params={'cursor':token}).json()['items']==[]


@pytest.mark.parametrize('kind',['properties','claims'])
def test_paginated_reads_serialize_with_grant_revocation(api, discovery, kind):
    from datetime import datetime,timedelta,timezone
    from app.main import list_properties,list_claims
    tenant,owner,reader,h,create,as_subject=discovery;pid=create()
    api.post('/v1/properties/'+pid+'/claims',headers=h,json={'statement':'Read transaction'})
    assert api.put('/v1/properties/'+pid+'/access',headers=h,json={'recipient_subject':reader,'expires_at':(datetime.now(timezone.utc)+timedelta(days=1)).isoformat()}).status_code==200
    with runtime(tenant,reader) as conn:
        from psycopg.rows import dict_row
        conn.row_factory = dict_row
        if kind=='properties': result=list_properties(access=(conn,'viewer'),limit=1,cursor=None)
        else: result=list_claims(__import__('uuid').UUID(pid),access=(conn,'viewer'),limit=1,cursor=None)
        assert len(result['items'])==1
        with pytest.raises(psycopg.errors.LockNotAvailable), runtime(tenant,owner) as revoker:
            revoker.execute("SET LOCAL lock_timeout='100ms'")
            revoker.execute('SELECT public.set_property_read_access(%s,%s,%s,NULL)',(tenant,pid,reader))
    assert api.request('DELETE','/v1/properties/'+pid+'/access',headers=h,json={'recipient_subject':reader}).status_code==200


def test_deferred_commit_failure_does_not_return_false_created(api, discovery):
    # Simulate a deferred DB constraint that fails only at COMMIT, after SQL succeeds.
    tenant,owner,_,h,create,_=discovery;pid=create()
    with psycopg.connect(DSN) as conn:
        conn.execute("""CREATE FUNCTION public.reject_claim_commit() RETURNS trigger LANGUAGE plpgsql AS $$
          BEGIN RAISE EXCEPTION 'Synthetic deferred commit rejection'; END $$""")
        conn.execute("""CREATE CONSTRAINT TRIGGER reject_claim_commit AFTER INSERT ON property_claims
          DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION public.reject_claim_commit()""")
    try:
        response=api.post('/v1/properties/'+pid+'/claims',headers=h,json={'statement':'Must not acknowledge before commit'})
        assert response.status_code==503,response.text
        with runtime(tenant,owner) as conn:
            assert conn.execute('SELECT id FROM property_claims').fetchall()==[]
            assert conn.execute("SELECT id FROM property_audit_events WHERE event_type='claim.recorded'").fetchall()==[]
    finally:
        with psycopg.connect(DSN) as conn:
            conn.execute('DROP TRIGGER reject_claim_commit ON property_claims')
            conn.execute('DROP FUNCTION public.reject_claim_commit()')


def _editor(name):
    with psycopg.connect(DSN) as conn:
        conn.execute('INSERT INTO tenant_memberships VALUES(%s,%s,\'editor\') ON CONFLICT DO NOTHING', (A, name))
    return name


def test_owner_correction_keeps_prior_values(api, private_record):
    pid, peer, h, data, _ = private_record
    first = api.patch('/v1/properties/'+pid, headers=h, json={'label':'Corrected label','jurisdiction':'Bengaluru Urban'})
    assert first.status_code == 200, first.text
    assert first.json()['changed'] is True and first.json()['label'] == 'Corrected label'
    again = api.patch('/v1/properties/'+pid, headers=h, json={'label':'Corrected label','jurisdiction':'Bengaluru Urban'})
    assert again.json()['changed'] is False
    history = api.get('/v1/properties/'+pid+'/corrections', headers=h).json()['items']
    assert len(history) == 1
    assert history[0]['previous_label'] == 'Private record' and history[0]['actor_subject'] == 'alice'
    with psycopg.connect(DSN) as conn:
        assert conn.execute("SELECT event_type FROM property_audit_events WHERE property_id=%s AND event_type='property.corrected'", (pid,)).fetchall() == [('property.corrected',)]
    assert api.patch('/v1/properties/'+pid, headers=h, json={'label':'x','jurisdiction':'KA','created_by':'mallory'}).status_code == 422


def test_delegated_editor_can_correct_and_append_only_while_granted(api, private_record):
    from datetime import datetime, timedelta, timezone
    pid, peer, h, data, as_subject = private_record
    editor = _editor('editor-'+str(uuid4()))
    expiry = (datetime.now(timezone.utc)+timedelta(days=2)).isoformat()
    grant = {'recipient_subject': editor, 'expires_at': expiry}
    assert api.put('/v1/properties/'+pid+'/writers', headers=h, json={'recipient_subject': peer, 'expires_at': expiry}).status_code == 404
    assert api.put('/v1/properties/'+pid+'/writers', headers=h, json=grant).json() == {'changed': True}
    assert api.put('/v1/properties/'+pid+'/writers', headers=h, json=grant).json() == {'changed': False}
    as_subject(editor)
    assert api.get('/v1/properties/'+pid+'/writers', headers=h).json()['items'][0]['recipient_subject'] == editor
    corrected = api.patch('/v1/properties/'+pid, headers=h, json={'label':'Editor correction','jurisdiction':'KA'})
    assert corrected.status_code == 200 and corrected.json()['changed'] is True
    claim = api.post('/v1/properties/'+pid+'/claims', headers=h, json={'statement':'Recorded by the delegated editor'})
    assert claim.status_code == 201 and claim.json()['created_by'] == editor and claim.json()['verification_status'] == 'unverified'
    assert api.put('/v1/properties/'+pid+'/access', headers=h, json=data).status_code == 404
    assert api.put('/v1/properties/'+pid+'/writers', headers=h, json={'recipient_subject':'alice','expires_at':expiry}).status_code == 404
    as_subject(peer)
    assert api.patch('/v1/properties/'+pid, headers=h, json={'label':'Reader rewrite','jurisdiction':'KA'}).status_code == 404
    assert api.get('/v1/properties/'+pid+'/writers', headers=h).status_code == 404
    as_subject('alice')
    assert api.request('DELETE', '/v1/properties/'+pid+'/writers', headers=h, json={'recipient_subject': editor}).json() == {'changed': True}
    as_subject(editor)
    assert api.patch('/v1/properties/'+pid, headers=h, json={'label':'After revoke','jurisdiction':'KA'}).status_code == 404
    assert api.post('/v1/properties/'+pid+'/claims', headers=h, json={'statement':'After revoke'}).status_code == 404


def test_expired_writer_and_cross_tenant_delegate_denied(api, private_record):
    from datetime import datetime, timedelta, timezone
    pid, peer, h, data, as_subject = private_record
    editor = _editor('temp-editor-'+str(uuid4()))
    expiry = (datetime.now(timezone.utc)+timedelta(days=1)).isoformat()
    assert api.put('/v1/properties/'+pid+'/writers', headers=h, json={'recipient_subject': editor, 'expires_at': expiry}).status_code == 200
    assert api.put('/v1/properties/'+pid+'/writers', headers={'X-Tenant-ID': str(B)}, json={'recipient_subject': editor, 'expires_at': expiry}).status_code == 403
    with psycopg.connect(DSN) as conn:
        conn.execute("UPDATE property_write_grants SET expires_at=clock_timestamp()-interval '1 second' WHERE property_id=%s AND subject_id=%s", (pid, editor))
    as_subject(editor)
    assert api.patch('/v1/properties/'+pid, headers=h, json={'label':'Expired','jurisdiction':'KA'}).status_code == 404
    as_subject('alice')
    with psycopg.connect(DSN) as conn:
        conn.execute("UPDATE tenant_memberships SET role='viewer' WHERE tenant_id=%s AND subject_id='alice'", (A,))
    try:
        assert api.patch('/v1/properties/'+pid, headers=h, json={'label':'Downgraded','jurisdiction':'KA'}).status_code == 403
    finally:
        with psycopg.connect(DSN) as conn:
            conn.execute("UPDATE tenant_memberships SET role='owner' WHERE tenant_id=%s AND subject_id='alice'", (A,))


def test_runtime_cannot_forge_corrections_or_write_grants(api, private_record):
    pid, peer, h, data, _ = private_record
    with pytest.raises(psycopg.errors.InsufficientPrivilege), runtime(A) as conn:
        conn.execute("INSERT INTO property_write_grants(tenant_id,property_id,subject_id,expires_at) VALUES(%s,%s,'alice',clock_timestamp()+interval '1 day')", (A, pid))
    with pytest.raises(psycopg.errors.InsufficientPrivilege), runtime(A) as conn:
        conn.execute("INSERT INTO property_corrections(tenant_id,property_id,actor_subject,previous_label,previous_jurisdiction,label,jurisdiction) VALUES(%s,%s,'alice','a','KA','b','KA')", (A, pid))
    with pytest.raises(psycopg.errors.InsufficientPrivilege), runtime(A) as conn:
        conn.execute("UPDATE properties SET label='forged' WHERE id=%s", (pid,))


def test_correction_failure_rolls_back_label(api, private_record):
    pid, peer, h, data, _ = private_record
    with psycopg.connect(DSN) as conn:
        conn.execute("ALTER TABLE property_audit_events ADD CONSTRAINT injected_correction_failure CHECK(event_type<>'property.corrected') NOT VALID")
    try:
        assert api.patch('/v1/properties/'+pid, headers=h, json={'label':'Must roll back','jurisdiction':'KA'}).status_code == 503
        assert api.get('/v1/properties/'+pid, headers=h).json()['label'] == 'Private record'
        with psycopg.connect(DSN) as conn:
            assert conn.execute('SELECT id FROM property_corrections WHERE property_id=%s', (pid,)).fetchall() == []
    finally:
        with psycopg.connect(DSN) as conn:
            conn.execute('ALTER TABLE property_audit_events DROP CONSTRAINT injected_correction_failure')


def test_write_function_privileges():
    with psycopg.connect(DSN) as conn:
        for name in ('public.set_property_write_access(uuid,uuid,text,timestamptz)', 'public.correct_property(uuid,uuid,text,text)'):
            row = conn.execute("SELECT prosecdef,proconfig,NOT EXISTS(SELECT 1 FROM aclexplode(proacl) a WHERE a.grantee=0 AND a.privilege_type='EXECUTE') FROM pg_proc WHERE oid=%s::regprocedure", (name,)).fetchone()
            assert row == (True, ['search_path=pg_catalog, pg_temp'], True)


def _correction_state(pid):
    with psycopg.connect(DSN) as conn:
        corrections = conn.execute('SELECT id FROM property_corrections WHERE property_id=%s', (pid,)).fetchall()
        audits = conn.execute("SELECT id FROM property_audit_events WHERE property_id=%s AND event_type='property.corrected'", (pid,)).fetchall()
    return corrections, audits


def test_correction_denies_nonmember_cross_tenant_reader_missing_mfa_and_revoked_grant(api, private_record):
    from datetime import datetime, timedelta, timezone
    from fastapi import HTTPException
    from app.main import app
    from app.auth import require_mfa
    pid, peer, h, data, as_subject = private_record
    body = {'label': 'Must not apply', 'jurisdiction': 'Bengaluru Rural'}
    original = api.get('/v1/properties/'+pid, headers=h).json()

    def unchanged():
        as_subject('alice')
        current = api.get('/v1/properties/'+pid, headers=h).json()
        assert current['label'] == original['label'] and current['jurisdiction'] == original['jurisdiction']
        assert _correction_state(pid) == ([], [])

    as_subject('nonmember-'+str(uuid4()))
    assert api.patch('/v1/properties/'+pid, headers=h, json=body).status_code == 403
    assert api.get('/v1/properties/'+pid+'/corrections', headers=h).status_code == 403
    unchanged()

    outsider = 'cross-'+str(uuid4())
    with psycopg.connect(DSN) as conn:
        conn.execute("INSERT INTO tenant_memberships VALUES(%s,%s,'owner')", (B, outsider))
    as_subject(outsider)
    assert api.patch('/v1/properties/'+pid, headers={'X-Tenant-ID': str(B)}, json=body).status_code == 404
    assert api.get('/v1/properties/'+pid+'/corrections', headers={'X-Tenant-ID': str(B)}).status_code == 404
    assert api.patch('/v1/properties/'+pid, headers=h, json=body).status_code == 403
    assert api.get('/v1/properties/'+pid+'/corrections', headers=h).status_code == 403
    as_subject('alice')
    assert api.patch('/v1/properties/'+pid, headers={'X-Tenant-ID': str(B)}, json=body).status_code == 403
    unchanged()

    as_subject(peer)
    assert api.patch('/v1/properties/'+pid, headers=h, json=body).status_code == 404
    assert api.get('/v1/properties/'+pid+'/corrections', headers=h).status_code == 404
    as_subject('alice')
    assert api.put('/v1/properties/'+pid+'/access', headers=h, json=data).status_code == 200
    as_subject(peer)
    assert api.get('/v1/properties/'+pid, headers=h).status_code == 200
    assert api.patch('/v1/properties/'+pid, headers=h, json=body).status_code == 404
    as_subject('alice')
    assert api.request('DELETE', '/v1/properties/'+pid+'/access', headers=h, json={'recipient_subject': peer}).json() == {'changed': True}
    as_subject(peer)
    assert api.patch('/v1/properties/'+pid, headers=h, json=body).status_code == 404
    assert api.get('/v1/properties/'+pid+'/corrections', headers=h).status_code == 404
    unchanged()

    other_owner = 'other-owner-'+str(uuid4())
    with psycopg.connect(DSN) as conn:
        conn.execute("INSERT INTO tenant_memberships VALUES(%s,%s,'owner')", (A, other_owner))
    as_subject(other_owner)
    assert api.patch('/v1/properties/'+pid, headers=h, json=body).status_code == 404
    unchanged()

    as_subject('alice')
    def denied():
        raise HTTPException(403, 'MFA access token required')
    app.dependency_overrides[require_mfa] = denied
    try:
        denied_response = api.patch('/v1/properties/'+pid, headers=h, json=body)
        assert denied_response.status_code == 403
    finally:
        app.dependency_overrides[require_mfa] = lambda: True
    unchanged()

    writer = _editor('revoked-writer-'+str(uuid4()))
    expiry = (datetime.now(timezone.utc)+timedelta(days=2)).isoformat()
    as_subject('alice')
    assert api.put('/v1/properties/'+pid+'/writers', headers=h, json={'recipient_subject': writer, 'expires_at': expiry}).json() == {'changed': True}
    assert api.request('DELETE', '/v1/properties/'+pid+'/writers', headers=h, json={'recipient_subject': writer}).json() == {'changed': True}
    as_subject(writer)
    assert api.patch('/v1/properties/'+pid, headers=h, json=body).status_code == 404
    assert api.get('/v1/properties/'+pid+'/corrections', headers=h).status_code == 404
    unchanged()

    as_subject('alice')
    with psycopg.connect(DSN) as conn:
        conn.execute("UPDATE tenant_memberships SET role='viewer' WHERE tenant_id=%s AND subject_id='alice'", (A,))
    try:
        assert api.patch('/v1/properties/'+pid, headers=h, json=body).status_code == 403
    finally:
        with psycopg.connect(DSN) as conn:
            conn.execute("UPDATE tenant_memberships SET role='owner' WHERE tenant_id=%s AND subject_id='alice'", (A,))
    unchanged()


def test_editor_creator_corrects_label_or_jurisdiction(api, private_record):
    _, _, h, _, as_subject = private_record
    editor = _editor('creator-editor-'+str(uuid4()))
    as_subject(editor)
    created = api.post('/v1/properties', headers=h, json={'label': 'Editor plot', 'jurisdiction': 'KA'})
    assert created.status_code == 201, created.text
    pid = created.json()['id']
    label_only = api.patch('/v1/properties/'+pid, headers=h, json={'label': 'Editor plot renamed', 'jurisdiction': 'KA'})
    assert label_only.status_code == 200, label_only.text
    assert label_only.json()['changed'] is True and label_only.json()['jurisdiction'] == 'KA'
    place_only = api.patch('/v1/properties/'+pid, headers=h, json={'label': 'Editor plot renamed', 'jurisdiction': 'Bengaluru Urban'})
    assert place_only.status_code == 200, place_only.text
    assert place_only.json()['label'] == 'Editor plot renamed' and place_only.json()['jurisdiction'] == 'Bengaluru Urban'
    assert api.patch('/v1/properties/'+pid, headers=h, json={'label': 'Missing jurisdiction'}).status_code == 422
    history = api.get('/v1/properties/'+pid+'/corrections', headers=h).json()['items']
    pairs = {(item['previous_label'], item['label'], item['previous_jurisdiction'], item['jurisdiction']) for item in history}
    assert ('Editor plot', 'Editor plot renamed', 'KA', 'KA') in pairs
    assert ('Editor plot renamed', 'Editor plot renamed', 'KA', 'Bengaluru Urban') in pairs
    with psycopg.connect(DSN) as conn:
        assert conn.execute("SELECT count(*) FROM property_audit_events WHERE property_id=%s AND event_type='property.corrected'", (pid,)).fetchone()[0] == 2


def test_correction_does_not_merge_conflicting_records(api, private_record):
    pid, _, h, _, _ = private_record
    claim = api.post('/v1/properties/'+pid+'/claims', headers=h, json={'statement': 'Stays on the first record'})
    assert claim.status_code == 201, claim.text
    claim_id = claim.json()['id']
    other = api.post('/v1/properties', headers=h, json={'label': 'Shared label', 'jurisdiction': 'Bengaluru Urban'})
    assert other.status_code == 201, other.text
    other_id = other.json()['id']
    assert api.patch('/v1/properties/'+pid, headers=h, json={'label': 'Shared label', 'jurisdiction': 'Bengaluru Urban', 'merge_with': other_id}).status_code == 422
    corrected = api.patch('/v1/properties/'+pid, headers=h, json={'label': 'Shared label', 'jurisdiction': 'Bengaluru Urban'})
    assert corrected.status_code == 200, corrected.text
    assert corrected.json()['id'] == pid and corrected.json()['changed'] is True
    surviving = api.get('/v1/properties/'+other_id, headers=h).json()
    assert surviving['id'] == other_id and surviving['label'] == 'Shared label' and surviving['created_by'] == 'alice'
    assert api.get('/v1/properties/'+pid+'/claims', headers=h).json()['items'][0]['id'] == claim_id
    assert api.get('/v1/properties/'+other_id+'/claims', headers=h).json()['items'] == []
    assert api.get('/v1/properties/'+other_id+'/corrections', headers=h).json()['items'] == []
    assert len(api.get('/v1/properties/'+pid+'/corrections', headers=h).json()['items']) == 1
    with psycopg.connect(DSN) as conn:
        found = {row[0] for row in conn.execute('SELECT id::text FROM properties WHERE id IN (%s,%s)', (pid, other_id)).fetchall()}
        assert found == {pid, other_id}
        assert conn.execute('SELECT property_id::text FROM property_claims WHERE id=%s', (claim_id,)).fetchone()[0] == pid
        assert conn.execute("SELECT property_id::text FROM property_audit_events WHERE event_type='property.corrected' AND property_id IN (%s,%s)", (pid, other_id)).fetchall() == [(pid,)]


def _storage(monkeypatch):
    from base64 import urlsafe_b64encode
    monkeypatch.setenv('DOCUMENT_STORAGE_KEY', urlsafe_b64encode(b'A' * 32).decode())


def _pdf(marker=b'OYDP-SYNTHETIC-CLEAN'):
    return b'%PDF-1.4\n%' + marker + b'\n%%EOF'


def _png():
    return b'\x89PNG\r\n\x1a\n' + b'OYDP-SYNTHETIC-CLEAN'


def _upload(api, headers, property_id, body, media='application/pdf'):
    sent = dict(headers)
    sent['Content-Type'] = media
    return api.post(f'/v1/properties/{property_id}/documents', headers=sent, content=body)


def _docs(property_id):
    with psycopg.connect(DSN) as conn:
        return conn.execute('SELECT scan_state FROM property_documents WHERE property_id=%s ORDER BY created_at', (property_id,)).fetchall()


class _GateScanner:
    """Test double. It passes only generated bytes that carry the clean marker."""

    def scan(self, payload, media_type):
        if b'OYDP-SYNTHETIC-REJECT' in payload:
            return 'fail'
        if b'OYDP-SYNTHETIC-CLEAN' not in payload:
            return 'fail'
        return 'pass'


def _use_scanner():
    from app.documents import get_document_scanner
    from app.main import app
    app.dependency_overrides[get_document_scanner] = lambda: _GateScanner()


def test_oversize_document_is_not_stored(api, private_record, monkeypatch):
    from app.documents import MAX_UPLOAD_BYTES
    _storage(monkeypatch)
    pid, _, headers, _, _ = private_record
    body = b'%PDF-' + b'a' * MAX_UPLOAD_BYTES
    rejected = _upload(api, headers, pid, body)
    assert rejected.status_code == 413
    assert rejected.json()['detail'] == 'Document exceeds the size limit'
    assert body not in rejected.content
    assert _docs(pid) == []


def test_mismatched_document_content_is_not_stored(api, private_record, monkeypatch):
    _storage(monkeypatch)
    pid, _, headers, _, _ = private_record
    cases = [
        (_png(), 'application/pdf'),
        (_pdf(), 'image/png'),
        (_pdf(), 'image/jpeg'),
        (b'\x7fELF' + _pdf(), 'application/pdf'),
        (b'MZ' + _pdf(), 'application/pdf'),
        (b'<html>OYDP-SYNTHETIC-CLEAN</html>', 'application/pdf'),
        (_pdf(), 'application/pdf; charset=binary'),
        (b'', 'application/pdf'),
    ]
    for body, media in cases:
        rejected = _upload(api, headers, pid, body, media)
        assert rejected.status_code in (415, 422), rejected.text
        assert b'OYDP-SYNTHETIC' not in rejected.content
    assert _docs(pid) == []


def test_unauthorized_document_access_is_denied(api, private_record, monkeypatch):
    from uuid import uuid4
    from app.main import app
    from app.auth import require_mfa, verified_subject
    from fastapi import HTTPException
    _storage(monkeypatch)
    pid, peer, headers, data, as_subject = private_record
    uploaded = _upload(api, headers, pid, _pdf())
    assert uploaded.status_code == 201, uploaded.text
    assert uploaded.json()['scan_state'] == 'quarantined'
    assert 'ciphertext' not in uploaded.json()
    assert b'%PDF' not in uploaded.content
    document_id = uploaded.json()['id']
    content = f'/v1/properties/{pid}/documents/{document_id}/content'
    meta = f'/v1/properties/{pid}/documents/{document_id}'

    saved = dict(app.dependency_overrides)
    app.dependency_overrides.clear()
    assert api.get(content, headers=headers).status_code == 503
    app.dependency_overrides.update(saved)

    as_subject('nonmember-' + str(uuid4()))
    assert _upload(api, headers, pid, _pdf()).status_code == 403
    assert api.get(content, headers=headers).status_code == 403

    outsider = 'cross-' + str(uuid4())
    with psycopg.connect(DSN) as conn:
        conn.execute("INSERT INTO tenant_memberships VALUES (%s,%s,'owner')", (B, outsider))
    as_subject(outsider)
    assert _upload(api, {'X-Tenant-ID': str(B)}, pid, _pdf()).status_code == 404
    assert api.get(content, headers={'X-Tenant-ID': str(B)}).status_code == 404
    assert api.get(meta, headers={'X-Tenant-ID': str(B)}).status_code == 404

    as_subject(peer)
    assert _upload(api, headers, pid, _pdf()).status_code == 404
    assert api.get(content, headers=headers).status_code == 404
    as_subject('alice')
    assert api.put(f'/v1/properties/{pid}/access', headers=headers, json=data).status_code == 200
    as_subject(peer)
    assert api.get(meta, headers=headers).status_code == 200
    assert _upload(api, headers, pid, _pdf()).status_code == 404
    denied = api.get(content, headers=headers)
    assert denied.status_code == 403
    assert b'OYDP-SYNTHETIC-CLEAN' not in denied.content

    def no_mfa():
        raise HTTPException(403, 'MFA access token required')
    as_subject('alice')
    app.dependency_overrides[require_mfa] = no_mfa
    try:
        assert _upload(api, headers, pid, _pdf()).status_code == 403
        assert api.get(content, headers=headers).status_code == 403
    finally:
        app.dependency_overrides[require_mfa] = lambda: True
        app.dependency_overrides[verified_subject] = lambda: 'alice'
    assert _docs(pid) == [('quarantined',)]


def test_revoked_document_access_is_denied(api, private_record, monkeypatch):
    from datetime import datetime, timedelta, timezone
    _storage(monkeypatch)
    _use_scanner()
    pid, _, headers, _, as_subject = private_record
    editor = _editor('doc-editor-' + str(uuid4()))
    expiry = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    grant = {'recipient_subject': editor, 'expires_at': expiry}
    assert api.put(f'/v1/properties/{pid}/access', headers=headers, json=grant).json() == {'changed': True}
    assert api.put(f'/v1/properties/{pid}/writers', headers=headers, json=grant).json() == {'changed': True}
    as_subject(editor)
    uploaded = _upload(api, headers, pid, _pdf())
    assert uploaded.status_code == 201, uploaded.text
    document_id = uploaded.json()['id']
    content = f'/v1/properties/{pid}/documents/{document_id}/content'
    meta = f'/v1/properties/{pid}/documents/{document_id}'
    blocked = api.get(content, headers=headers)
    assert blocked.status_code == 403
    assert b'OYDP-SYNTHETIC-CLEAN' not in blocked.content
    scanned = api.post(f'/v1/properties/{pid}/documents/{document_id}/scan', headers=headers)
    assert scanned.status_code == 200, scanned.text
    assert scanned.json()['scan_state'] == 'pass'
    released = api.get(content, headers=headers)
    assert released.status_code == 200
    assert released.content == _pdf()
    assert released.headers['content-disposition'] == 'attachment; filename="document"'
    as_subject('alice')
    assert api.request('DELETE', f'/v1/properties/{pid}/writers', headers=headers, json={'recipient_subject': editor}).json() == {'changed': True}
    as_subject(editor)
    assert _upload(api, headers, pid, _pdf()).status_code == 404
    assert api.get(content, headers=headers).status_code == 200
    as_subject('alice')
    assert api.request('DELETE', f'/v1/properties/{pid}/access', headers=headers, json={'recipient_subject': editor}).json() == {'changed': True}
    as_subject(editor)
    revoked = api.get(content, headers=headers)
    assert revoked.status_code == 404
    assert api.get(meta, headers=headers).status_code == 404
    assert b'OYDP-SYNTHETIC-CLEAN' not in revoked.content
    assert _docs(pid) == [('pass',)]


def test_scanner_absence_and_failed_scan_deny_download(api, private_record, monkeypatch):
    from app.documents import get_document_scanner
    from app.main import app
    _storage(monkeypatch)
    pid, _, headers, _, _ = private_record
    clean = _upload(api, headers, pid, _pdf())
    assert clean.status_code == 201, clean.text
    document_id = clean.json()['id']
    content = f'/v1/properties/{pid}/documents/{document_id}/content'
    forced = api.post(f'/v1/properties/{pid}/documents/{document_id}/scan', headers=headers, json={'scan_state': 'pass'})
    assert forced.status_code == 503
    assert forced.json()['detail'] == 'Document scanner unavailable'
    assert 'exploded' not in forced.text
    still = api.get(content, headers=headers)
    assert still.status_code == 403
    assert b'%PDF' not in still.content
    with psycopg.connect(DSN) as conn:
        digest = bytes(conn.execute('SELECT sha256 FROM property_documents WHERE id=%s', (document_id,)).fetchone()[0])
    with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState), runtime(A) as conn:
        conn.execute('SELECT public.record_document_scan(%s,%s,%s,%s,%s)', (A, pid, document_id, 'pass', digest))
    with pytest.raises(psycopg.errors.InsufficientPrivilege), runtime(A) as conn:
        conn.execute('SELECT ciphertext,nonce FROM property_documents')
    with pytest.raises(psycopg.errors.InsufficientPrivilege), runtime(A) as conn:
        conn.execute("UPDATE property_documents SET scan_state='pass', scanned_at=clock_timestamp() WHERE id=%s", (document_id,))
    assert _docs(pid) == [('quarantined',)]

    rejected = _upload(api, headers, pid, _pdf(b'OYDP-SYNTHETIC-REJECT'))
    assert rejected.status_code == 201, rejected.text
    rejected_id = rejected.json()['id']
    app.dependency_overrides[get_document_scanner] = lambda: _GateScanner()
    decision = api.post(f'/v1/properties/{pid}/documents/{rejected_id}/scan', headers=headers)
    assert decision.status_code == 200, decision.text
    assert decision.json()['scan_state'] == 'fail'
    failed = api.get(f'/v1/properties/{pid}/documents/{rejected_id}/content', headers=headers)
    assert failed.status_code == 403
    assert b'OYDP-SYNTHETIC-REJECT' not in failed.content
    assert api.post(f'/v1/properties/{pid}/documents/{rejected_id}/scan', headers=headers).status_code == 409
    assert _docs(pid) == [('quarantined',), ('fail',)]


def test_unexpected_scanner_answer_does_not_release_bytes(api, private_record, monkeypatch):
    from app.documents import get_document_scanner
    from app.main import app
    _storage(monkeypatch)
    pid, _, headers, _, _ = private_record
    uploaded = _upload(api, headers, pid, _pdf())
    document_id = uploaded.json()['id']

    class _Odd:
        def scan(self, payload, media_type):
            return 'PASS'

    app.dependency_overrides[get_document_scanner] = lambda: _Odd()
    response = api.post(f'/v1/properties/{pid}/documents/{document_id}/scan', headers=headers)
    assert response.status_code == 503
    denied = api.get(f'/v1/properties/{pid}/documents/{document_id}/content', headers=headers)
    assert denied.status_code == 403
    assert denied.content != _pdf()
    assert _docs(pid) == [('quarantined',)]


def test_document_attribution_links_claim_source_and_identifier(api, private_record, monkeypatch):
    _storage(monkeypatch)
    pid, peer, headers, _, as_subject = private_record
    source = api.post('/v1/sources', headers=headers, json={
        'name': 'Survey sketch', 'origin': 'user_supplied', 'jurisdiction': 'Bengaluru Urban',
    })
    assert source.status_code == 201, source.text
    source_id = source.json()['id']
    claim = api.post(f'/v1/properties/{pid}/claims', headers=headers, json={
        'statement': 'Unverified boundary note', 'source_id': source_id,
    })
    assert claim.status_code == 201, claim.text
    claim_id = claim.json()['id']
    assert claim.json()['verification_status'] == 'unverified'
    identifier = api.post(
        f'/v1/properties/{pid}/identifiers',
        headers=headers,
        json={'scheme': 'survey', 'identifier_value': 'SY-ATTRIB-1'},
    )
    assert identifier.status_code == 200, identifier.text
    identifier_id = identifier.json()['id']
    assert identifier.json()['status'] == 'current'
    uploaded = _upload(api, headers, pid, _pdf())
    assert uploaded.status_code == 201, uploaded.text
    document_id = uploaded.json()['id']
    assert uploaded.json()['claim_id'] is None
    assert uploaded.json()['source_id'] is None
    assert uploaded.json()['identifier_id'] is None
    empty = api.put(
        f'/v1/properties/{pid}/documents/{document_id}/attribution',
        headers=headers,
        json={},
    )
    assert empty.status_code == 422 and empty.json()['detail'] == 'Invalid attribution'
    linked = api.put(
        f'/v1/properties/{pid}/documents/{document_id}/attribution',
        headers=headers,
        json={'claim_id': claim_id, 'source_id': source_id, 'identifier_id': identifier_id},
    )
    assert linked.status_code == 200, linked.text
    body = linked.json()
    assert body['claim_id'] == claim_id
    assert body['source_id'] == source_id
    assert body['identifier_id'] == identifier_id
    assert body['scan_state'] == 'quarantined'
    assert 'verification_status' not in body
    meta = api.get(f'/v1/properties/{pid}/documents/{document_id}', headers=headers).json()
    assert meta['claim_id'] == claim_id and meta['source_id'] == source_id
    assert meta['identifier_id'] == identifier_id
    assert api.post(
        f'/v1/properties/{pid}/consents', headers=headers, json={'purpose': 'passport_export'},
    ).status_code == 200
    packet = api.post(f'/v1/properties/{pid}/exports', headers=headers)
    assert packet.status_code == 200, packet.text
    exported = packet.json()
    assert exported['title_verified'] is False
    docs = exported['documents']
    assert len(docs) == 1
    assert docs[0]['claim_id'] == claim_id
    assert docs[0]['source_id'] == source_id
    assert docs[0]['identifier_id'] == identifier_id
    assert 'ciphertext' not in docs[0]
    foreign_claim = api.put(
        f'/v1/properties/{pid}/documents/{document_id}/attribution',
        headers=headers,
        json={'claim_id': str(uuid4())},
    )
    assert foreign_claim.status_code == 422 and foreign_claim.json()['detail'] == 'Invalid attribution'
    foreign_identifier = api.put(
        f'/v1/properties/{pid}/documents/{document_id}/attribution',
        headers=headers,
        json={'identifier_id': str(uuid4())},
    )
    assert foreign_identifier.status_code == 422 and foreign_identifier.json()['detail'] == 'Invalid attribution'
    superseded = api.post(
        f'/v1/properties/{pid}/identifiers',
        headers=headers,
        json={'scheme': 'survey', 'identifier_value': 'SY-ATTRIB-2', 'resolution': 'supersede'},
    )
    assert superseded.status_code == 200, superseded.text
    stale = api.put(
        f'/v1/properties/{pid}/documents/{document_id}/attribution',
        headers=headers,
        json={'identifier_id': identifier_id},
    )
    assert stale.status_code == 422 and stale.json()['detail'] == 'Invalid attribution'
    withdrawn = api.post(f'/v1/sources/{source_id}/withdrawal', headers=headers, json={'reason': 'Sketch replaced'})
    assert withdrawn.status_code == 200
    blocked = api.put(
        f'/v1/properties/{pid}/documents/{document_id}/attribution',
        headers=headers,
        json={'claim_id': claim_id, 'source_id': source_id},
    )
    assert blocked.status_code == 422 and blocked.json()['detail'] == 'Source is withdrawn'
    as_subject(peer)
    denied = api.put(
        f'/v1/properties/{pid}/documents/{document_id}/attribution',
        headers=headers,
        json={'claim_id': claim_id},
    )
    assert denied.status_code == 404
    as_subject('alice')
    with pytest.raises(psycopg.errors.InsufficientPrivilege), runtime(A, 'alice') as conn:
        conn.execute(
            "UPDATE property_documents SET claim_id=%s, source_id=%s, identifier_id=%s WHERE id=%s",
            (claim_id, source_id, identifier_id, document_id),
        )


def test_missing_storage_key_does_not_store_plaintext(api, private_record, monkeypatch):
    monkeypatch.delenv('DOCUMENT_STORAGE_KEY', raising=False)
    pid, _, headers, _, _ = private_record
    rejected = _upload(api, headers, pid, _pdf())
    assert rejected.status_code == 503
    assert b'OYDP-SYNTHETIC-CLEAN' not in rejected.content
    assert _docs(pid) == []


def _trusted_privileges():
    functions = (
        'public.record_property_created_audit(uuid,uuid)',
        'public.record_document_quarantined_audit(uuid,uuid,uuid)',
        'public.record_diligence_audit(uuid,uuid,text)',
        'public.record_property_identifier(uuid,uuid,text,text,text)',
        'public.register_evidence_source(uuid,text,text,text)',
        'public.withdraw_evidence_source(uuid,uuid,text)',
        'public.record_professional_review(uuid,uuid,text,text,uuid,uuid,uuid,uuid)',
        'public.record_property_claim(uuid,uuid,text,uuid)',
        'public.attribute_property_document(uuid,uuid,uuid,uuid,uuid,uuid)',
        'public.record_property_consent(uuid,uuid,text)',
        'public.revoke_property_consent(uuid,uuid,text)',
        'public.authorize_property_export(uuid,uuid)',
        'public.generate_property_dedup_candidates(uuid)',
        'public.record_property_dedup_review(uuid,uuid,text,text)',
        'public.request_property_correction(uuid,uuid,text,text,text)',
        'public.decide_property_correction(uuid,uuid,uuid,text,text)',
    )
    hidden = (
        'public.actor_can_edit_property(uuid,uuid)',
        'public.ledger_row_must_match_outbox()',
        'public.copy_property_audit()',
        'public.copy_tenant_audit()',
        'public.reject_ledger_rewrite()',
        'public.reject_property_dedup_rewrite()',
        'public.reject_property_dedup_review_rewrite()',
        'public.reject_property_dedup_candidate_unsafe_update()',
        'public.reject_property_correction_request_rewrite()',
        'public.reject_property_correction_request_unsafe_update()',
    )
    tables = (
        'property_identifiers', 'evidence_sources', 'professional_reviews',
        'property_consents', 'tenant_audit_events', 'audit_ledger',
        'property_audit_events', 'evidence_assertions',
        'property_dedup_candidates', 'property_dedup_reviews',
        'property_correction_requests',
    )
    with psycopg.connect(DSN) as conn:
        for name in functions:
            row = conn.execute("""SELECT prosecdef, proconfig,
              has_function_privilege('oydp_app', %s::regprocedure, 'EXECUTE'),
              NOT EXISTS(SELECT 1 FROM aclexplode(proacl) a WHERE a.grantee=0 AND a.privilege_type='EXECUTE')
              FROM pg_proc WHERE oid=%s::regprocedure""", (name, name)).fetchone()
            assert row == (True, ['search_path=pg_catalog, pg_temp'], True, True), name
        for name in hidden:
            assert conn.execute("SELECT has_function_privilege('oydp_app', %s::regprocedure, 'EXECUTE')", (name,)).fetchone()[0] is False
        for table in tables:
            assert conn.execute("SELECT has_table_privilege('oydp_app', %s, 'SELECT')", (table,)).fetchone()[0] is True
            for privilege in ('INSERT', 'UPDATE', 'DELETE', 'TRUNCATE'):
                assert conn.execute("SELECT has_table_privilege('oydp_app', %s, %s)", (table, privilege)).fetchone()[0] is False


def test_identifier_history_is_idempotent_and_runtime_cannot_write_it(api, private_record):
    pid, _, headers, _, _ = private_record
    _trusted_privileges()
    url = f'/v1/properties/{pid}/identifiers'
    first = api.post(url, headers=headers, json={'scheme': 'survey', 'identifier_value': 'SY-1'})
    assert first.status_code == 200, first.text
    assert first.json()['version'] == 1 and first.json()['status'] == 'current' and first.json()['changed'] is True
    same = api.post(url, headers=headers, json={'scheme': 'survey', 'identifier_value': 'SY-1', 'resolution': 'supersede'})
    assert same.status_code == 200, same.text
    assert same.json()['changed'] is False and same.json()['id'] == first.json()['id'] and same.json()['version'] == 1
    replaced = api.post(url, headers=headers, json={'scheme': 'survey', 'identifier_value': 'SY-2', 'resolution': 'supersede'})
    assert replaced.status_code == 200, replaced.text
    assert replaced.json()['status'] == 'current' and replaced.json()['version'] == 2 and replaced.json()['changed'] is True
    page = api.get(url, headers=headers).json()['items']
    current = [row for row in page if row['scheme'] == 'survey' and row['status'] == 'current']
    superseded = [row for row in page if row['scheme'] == 'survey' and row['status'] == 'superseded']
    assert len(current) == 1 and current[0]['identifier_value'] == 'SY-2'
    assert len(superseded) == 1 and superseded[0]['identifier_value'] == 'SY-1'
    missing = api.post(url, headers=headers, json={'scheme': 'survey', 'identifier_value': 'SY-3'})
    assert missing.status_code == 422 and missing.json()['detail'] == 'Identifier resolution required'
    assert 'SY-3' not in missing.text
    kept = [row for row in api.get(url, headers=headers).json()['items'] if row['status'] == 'current' and row['scheme'] == 'survey']
    assert len(kept) == 1 and kept[0]['identifier_value'] == 'SY-2'
    clash = api.post(url, headers=headers, json={'scheme': 'survey', 'identifier_value': 'SY-3', 'resolution': 'conflict'})
    assert clash.status_code == 200, clash.text
    assert clash.json()['status'] == 'conflict' and clash.json()['changed'] is True
    after = api.get(url, headers=headers).json()['items']
    current = [row for row in after if row['scheme'] == 'survey' and row['status'] == 'current']
    assert len(current) == 1 and current[0]['identifier_value'] == 'SY-2'
    assert api.get(f'/v1/properties/{uuid4()}/identifiers', headers=headers).status_code == 404
    with pytest.raises(psycopg.errors.InsufficientPrivilege), runtime(A) as conn:
        conn.execute("""INSERT INTO property_identifiers
          (tenant_id, property_id, scheme, identifier_value, version, status, recorded_by)
          VALUES (%s, %s, 'survey', 'FORGED', 9, 'current', 'alice')""", (A, pid))
    with pytest.raises(psycopg.errors.InsufficientPrivilege), runtime(A) as conn:
        conn.execute("UPDATE property_identifiers SET identifier_value='FORGED' WHERE property_id=%s", (pid,))


def test_identifier_cross_tenant_is_hidden_and_reader_cannot_write(api, private_record):
    pid, peer, headers, data, as_subject = private_record
    url = f'/v1/properties/{pid}/identifiers'
    assert api.post(url, headers=headers, json={'scheme': 'khata', 'identifier_value': 'KH-1'}).status_code == 200
    as_subject('bob')
    assert api.get(url, headers={'X-Tenant-ID': str(B)}).status_code == 404
    assert api.post(url, headers={'X-Tenant-ID': str(B)}, json={'scheme': 'khata', 'identifier_value': 'KH-9'}).status_code == 404
    as_subject(peer)
    assert api.get(url, headers=headers).status_code == 404
    as_subject('alice')
    assert api.put(f'/v1/properties/{pid}/access', headers=headers, json=data).status_code == 200
    as_subject(peer)
    listed = api.get(url, headers=headers)
    assert listed.status_code == 200, listed.text
    assert listed.json()['items'][0]['identifier_value'] == 'KH-1'
    denied = api.post(url, headers=headers, json={'scheme': 'khata', 'identifier_value': 'KH-2', 'resolution': 'supersede'})
    assert denied.status_code == 404
    assert 'KH-2' not in denied.text
    as_subject('alice')
    assert [row for row in api.get(url, headers=headers).json()['items'] if row['status'] == 'current'][0]['identifier_value'] == 'KH-1'


def test_writer_can_record_identifier_and_review_without_verifying_a_claim(api, private_record, monkeypatch):
    from datetime import datetime, timedelta, timezone
    _storage(monkeypatch)
    pid, _, headers, _, as_subject = private_record
    claim = api.post(f'/v1/properties/{pid}/claims', headers=headers, json={'statement': 'Unverified boundary claim'})
    assert claim.status_code == 201 and claim.json()['verification_status'] == 'unverified'
    editor = _editor('evidence-editor-' + str(uuid4()))
    expiry = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    assert api.put(f'/v1/properties/{pid}/writers', headers=headers, json={'recipient_subject': editor, 'expires_at': expiry}).json() == {'changed': True}
    as_subject(editor)
    recorded = api.post(f'/v1/properties/{pid}/identifiers', headers=headers, json={'scheme': 'municipal', 'identifier_value': 'MUN-1'})
    assert recorded.status_code == 200, recorded.text
    assert recorded.json()['recorded_by'] == editor and recorded.json()['status'] == 'current'
    identifier_id = recorded.json()['id']
    uploaded = _upload(api, headers, pid, _pdf())
    assert uploaded.status_code == 201, uploaded.text
    document_id = uploaded.json()['id']
    assert uploaded.json()['scan_state'] == 'quarantined'
    review = api.post(f'/v1/properties/{pid}/reviews', headers=headers, json={
        'disposition': 'recorded',
        'statement': 'Noted from the file, not a title finding',
        'claim_id': claim.json()['id'],
        'document_id': document_id,
        'identifier_id': identifier_id,
    })
    assert review.status_code == 201, review.text
    body = review.json()
    assert body['title_effect'] == 'none' and body['disposition'] == 'recorded'
    assert body['claim_id'] == claim.json()['id']
    assert body['document_id'] == document_id
    assert body['identifier_id'] == identifier_id
    assert body['source_id'] is None
    listed = api.get(f'/v1/properties/{pid}/reviews', headers=headers).json()['items']
    assert listed and listed[0]['document_id'] == document_id and listed[0]['identifier_id'] == identifier_id
    foreign_document = api.post(f'/v1/properties/{pid}/reviews', headers=headers, json={
        'disposition': 'recorded', 'statement': 'Unknown document citation', 'document_id': str(uuid4()),
    })
    assert foreign_document.status_code == 422 and foreign_document.json()['detail'] == 'Invalid attribution'
    foreign_identifier = api.post(f'/v1/properties/{pid}/reviews', headers=headers, json={
        'disposition': 'recorded', 'statement': 'Unknown identifier citation', 'identifier_id': str(uuid4()),
    })
    assert foreign_identifier.status_code == 422 and foreign_identifier.json()['detail'] == 'Invalid attribution'
    superseded = api.post(
        f'/v1/properties/{pid}/identifiers',
        headers=headers,
        json={'scheme': 'municipal', 'identifier_value': 'MUN-2', 'resolution': 'supersede'},
    )
    assert superseded.status_code == 200, superseded.text
    stale = api.post(f'/v1/properties/{pid}/reviews', headers=headers, json={
        'disposition': 'recorded', 'statement': 'Superseded identifier must fail', 'identifier_id': identifier_id,
    })
    assert stale.status_code == 422 and stale.json()['detail'] == 'Invalid attribution'
    claims = api.get(f'/v1/properties/{pid}/claims', headers=headers).json()['items']
    assert claims and all(item['verification_status'] == 'unverified' for item in claims)
    with psycopg.connect(DSN) as conn:
        assert conn.execute('SELECT DISTINCT verification_status FROM property_claims WHERE property_id=%s', (pid,)).fetchall() == [('unverified',)]
        row = conn.execute(
            'SELECT document_id::text, identifier_id::text FROM professional_reviews WHERE id=%s',
            (body['id'],),
        ).fetchone()
        assert row == (document_id, identifier_id)


@pytest.mark.parametrize('disposition', ['verified', 'title', 'official'])
def test_review_rejects_title_like_dispositions(api, private_record, disposition):
    pid, _, headers, _, _ = private_record
    response = api.post(f'/v1/properties/{pid}/reviews', headers=headers, json={'disposition': disposition, 'statement': 'Must not become title'})
    assert response.status_code == 422
    assert response.json()['detail'] == 'Invalid request'
    assert api.get(f'/v1/properties/{pid}/reviews', headers=headers).json()['items'] == []


def test_withdrawn_or_unknown_source_cannot_be_cited(api, private_record):
    pid, _, headers, _, _ = private_record
    forged = api.post('/v1/sources', headers=headers, json={
        'name': 'Field note', 'origin': 'user_supplied', 'jurisdiction': 'Bengaluru Urban', 'rights_status': 'owned',
    })
    assert forged.status_code == 422
    created = api.post('/v1/sources', headers=headers, json={
        'name': 'Field note', 'origin': 'user_supplied', 'jurisdiction': 'Bengaluru Urban',
    })
    assert created.status_code == 201, created.text
    assert created.json()['rights_status'] == 'unknown'
    source_id = created.json()['id']
    listed = api.get('/v1/sources', headers=headers).json()['items']
    assert listed[0]['id'] == source_id and listed[0]['rights_status'] == 'unknown'
    claim = api.post(f'/v1/properties/{pid}/claims', headers=headers, json={
        'statement': 'Unverified note linked to a live source', 'source_id': source_id,
    })
    assert claim.status_code == 201, claim.text
    assert claim.json()['verification_status'] == 'unverified'
    assert claim.json()['kind'] == 'user_claim'
    assert claim.json()['source_id'] == source_id
    cited = api.post(f'/v1/properties/{pid}/reviews', headers=headers, json={
        'disposition': 'abstained', 'statement': 'The note was read and no conclusion was reached',
        'source_id': source_id, 'claim_id': claim.json()['id'],
    })
    assert cited.status_code == 201, cited.text
    assert cited.json()['title_effect'] == 'none'
    assert cited.json()['source_id'] == source_id
    assert cited.json()['claim_id'] == claim.json()['id']
    assert claim.json()['verification_status'] == 'unverified'
    unknown_review_claim = api.post(f'/v1/properties/{pid}/reviews', headers=headers, json={
        'disposition': 'recorded', 'statement': 'Must reject a foreign claim citation', 'claim_id': str(uuid4()),
    })
    assert unknown_review_claim.status_code == 422 and unknown_review_claim.json()['detail'] == 'Invalid attribution'
    withdrawn = api.post(f'/v1/sources/{source_id}/withdrawal', headers=headers, json={'reason': 'The note was replaced'})
    assert withdrawn.status_code == 200 and withdrawn.json()['changed'] is True
    again = api.post(f'/v1/sources/{source_id}/withdrawal', headers=headers, json={'reason': 'The note was replaced'})
    assert again.json()['changed'] is False
    blocked_claim = api.post(f'/v1/properties/{pid}/claims', headers=headers, json={
        'statement': 'Must not cite a withdrawn source', 'source_id': source_id,
    })
    assert blocked_claim.status_code == 422 and blocked_claim.json()['detail'] == 'Source is withdrawn'
    blocked = api.post(f'/v1/properties/{pid}/reviews', headers=headers, json={
        'disposition': 'recorded', 'statement': 'This citation must fail', 'source_id': source_id,
    })
    assert blocked.status_code == 422 and blocked.json()['detail'] == 'Source is withdrawn'
    unknown = api.post(f'/v1/properties/{pid}/reviews', headers=headers, json={
        'disposition': 'recorded', 'statement': 'Missing source', 'source_id': str(uuid4()),
    })
    assert unknown.status_code == 422 and unknown.json()['detail'] == 'Source is withdrawn'
    unknown_claim = api.post(f'/v1/properties/{pid}/claims', headers=headers, json={
        'statement': 'Missing source claim', 'source_id': str(uuid4()),
    })
    assert unknown_claim.status_code == 422 and unknown_claim.json()['detail'] == 'Source is withdrawn'
    outsider = 'source-cross-' + str(uuid4())
    with pytest.raises(psycopg.Error), psycopg.connect(DSN) as conn:
        conn.execute("UPDATE evidence_sources SET rights_status='licensed' WHERE id=%s", (source_id,))
    with psycopg.connect(DSN) as conn:
        conn.execute("INSERT INTO tenant_memberships VALUES (%s, %s, 'owner')", (B, outsider))
    from app.main import app
    from app.auth import verified_subject
    app.dependency_overrides[verified_subject] = lambda: outsider
    hidden = api.post(f'/v1/sources/{source_id}/withdrawal', headers={'X-Tenant-ID': str(B)}, json={'reason': 'Cross tenant'})
    assert hidden.status_code == 404
    assert api.get('/v1/sources', headers={'X-Tenant-ID': str(B)}).json()['items'] == []
    foreign_claim = api.post(
        f'/v1/properties/{pid}/claims',
        headers={'X-Tenant-ID': str(B)},
        json={'statement': 'Cross-tenant claim citation', 'source_id': source_id},
    )
    assert foreign_claim.status_code == 404


def test_evidence_conflicts_and_export_sources_stay_unverified(api, private_record, monkeypatch):
    _storage(monkeypatch)
    pid, peer, headers, _, as_subject = private_record
    quiet = api.get(f'/v1/properties/{pid}/evidence-conflicts', headers=headers)
    assert quiet.status_code == 200, quiet.text
    quiet_body = quiet.json()
    assert quiet_body['title_verified'] is False
    assert quiet_body['unresolved'] is False
    assert quiet_body['open_unverified_claim_count'] == 0
    assert quiet_body['multiple_open_unverified_claims'] is False
    assert quiet_body['identifier_conflicts'] == []
    assert quiet_body['claims_citing_withdrawn_sources'] == []
    assert quiet_body['documents_citing_withdrawn_sources'] == []
    assert quiet_body['reviews_citing_withdrawn_sources'] == []
    assert quiet_body['dispositions'] == []
    source = api.post('/v1/sources', headers=headers, json={
        'name': 'Conflict note', 'origin': 'user_supplied', 'jurisdiction': 'Bengaluru Urban',
    })
    assert source.status_code == 201, source.text
    source_id = source.json()['id']
    first = api.post(f'/v1/properties/{pid}/claims', headers=headers, json={
        'statement': 'First unverified claim', 'source_id': source_id,
    })
    assert first.status_code == 201, first.text
    second = api.post(f'/v1/properties/{pid}/claims', headers=headers, json={
        'statement': 'Second unverified claim', 'source_id': source_id,
    })
    assert second.status_code == 201, second.text
    first_id, second_id = first.json()['id'], second.json()['id']
    conflicted = api.post(
        f'/v1/properties/{pid}/identifiers',
        headers=headers,
        json={'scheme': 'survey', 'identifier_value': 'CF-1'},
    )
    assert conflicted.status_code == 200, conflicted.text
    conflict_mark = api.post(
        f'/v1/properties/{pid}/identifiers',
        headers=headers,
        json={'scheme': 'survey', 'identifier_value': 'CF-2', 'resolution': 'conflict'},
    )
    assert conflict_mark.status_code == 200, conflict_mark.text
    assert conflict_mark.json()['status'] == 'conflict'
    withdrawn = api.post(f'/v1/sources/{source_id}/withdrawal', headers=headers, json={'reason': 'Replaced note'})
    assert withdrawn.status_code == 200
    signals = api.get(f'/v1/properties/{pid}/evidence-conflicts', headers=headers)
    assert signals.status_code == 200, signals.text
    body = signals.json()
    assert body['title_verified'] is False
    assert body['unresolved'] is True
    assert body['multiple_open_unverified_claims'] is True
    assert body['open_unverified_claim_count'] == 2
    assert set(body['open_unverified_claim_ids']) == {first_id, second_id}
    assert len(body['identifier_conflicts']) == 1
    assert body['identifier_conflicts'][0]['status'] == 'conflict'
    assert set(body['claims_citing_withdrawn_sources']) == {first_id, second_id}
    assert body['documents_citing_withdrawn_sources'] == []
    assert body['reviews_citing_withdrawn_sources'] == []
    assert body['dispositions'] == []
    assert 'First unverified claim' not in signals.text
    assert 'Second unverified claim' not in signals.text
    assert all('statement' not in row for row in body['identifier_conflicts'])
    assert api.post(f'/v1/properties/{pid}/consents', headers=headers, json={'purpose': 'passport_export'}).status_code == 200
    packet = api.post(f'/v1/properties/{pid}/exports', headers=headers)
    assert packet.status_code == 200, packet.text
    exported = packet.json()
    assert exported['title_verified'] is False
    assert 'sources' in exported
    assert len(exported['sources']) == 1
    assert exported['sources'][0]['id'] == source_id
    assert exported['sources'][0]['rights_status'] == 'unknown'
    assert exported['sources'][0]['withdrawn_at'] is not None
    as_subject(peer)
    denied = api.get(f'/v1/properties/{pid}/evidence-conflicts', headers=headers)
    assert denied.status_code == 404
    assert first_id not in denied.text
    as_subject('alice')
    from app.main import app
    from app.auth import verified_subject
    app.dependency_overrides.pop(verified_subject, None)
    unauth = api.get(f'/v1/properties/{pid}/evidence-conflicts', headers=headers)
    assert unauth.status_code in (401, 503)
    app.dependency_overrides[verified_subject] = lambda: 'alice'


def test_evidence_conflict_disposition_stays_non_title(api, private_record, monkeypatch):
    """Append-only noted/kept_unresolved marks; never verify claims or clear conflict status."""
    _storage(monkeypatch)
    pid, peer, headers, share, as_subject = private_record
    source = api.post('/v1/sources', headers=headers, json={
        'name': 'Disposition note', 'origin': 'user_supplied', 'jurisdiction': 'Bengaluru Urban',
    })
    assert source.status_code == 201, source.text
    source_id = source.json()['id']
    claim = api.post(f'/v1/properties/{pid}/claims', headers=headers, json={
        'statement': 'Unverified disposition claim', 'source_id': source_id,
    })
    assert claim.status_code == 201, claim.text
    claim_id = claim.json()['id']
    first_id = api.post(
        f'/v1/properties/{pid}/identifiers',
        headers=headers,
        json={'scheme': 'survey', 'identifier_value': 'DISP-1'},
    )
    assert first_id.status_code == 200, first_id.text
    conflict_mark = api.post(
        f'/v1/properties/{pid}/identifiers',
        headers=headers,
        json={'scheme': 'survey', 'identifier_value': 'DISP-2', 'resolution': 'conflict'},
    )
    assert conflict_mark.status_code == 200, conflict_mark.text
    conflict_id = conflict_mark.json()['id']
    assert conflict_mark.json()['status'] == 'conflict'
    withdrawn = api.post(f'/v1/sources/{source_id}/withdrawal', headers=headers, json={'reason': 'Retired note'})
    assert withdrawn.status_code == 200

    noted = api.post(
        f'/v1/properties/{pid}/evidence-conflict-dispositions',
        headers=headers,
        json={
            'signal_kind': 'identifier_conflict',
            'signal_id': conflict_id,
            'outcome': 'noted',
            'reason': 'Human noted the identifier conflict without clearing it',
        },
    )
    assert noted.status_code == 201, noted.text
    noted_body = noted.json()
    assert noted_body['title_effect'] == 'none'
    assert noted_body['verification_unchanged'] is True
    assert noted_body['outcome'] == 'noted'
    assert 'Not a title certificate' in noted_body['notice']

    kept = api.post(
        f'/v1/properties/{pid}/evidence-conflict-dispositions',
        headers=headers,
        json={
            'signal_kind': 'withdrawn_claim_citation',
            'signal_id': claim_id,
            'outcome': 'kept_unresolved',
            'reason': 'Keep the withdrawn-source citation unresolved',
        },
    )
    assert kept.status_code == 201, kept.text
    assert kept.json()['outcome'] == 'kept_unresolved'

    for outcome in ('verified', 'accepted', 'title', 'superseded', 'resolved'):
        rejected = api.post(
            f'/v1/properties/{pid}/evidence-conflict-dispositions',
            headers=headers,
            json={
                'signal_kind': 'identifier_conflict',
                'signal_id': conflict_id,
                'outcome': outcome,
                'reason': 'Title-like outcomes must be rejected',
            },
        )
        assert rejected.status_code == 422, rejected.text

    forged = api.post(
        f'/v1/properties/{pid}/evidence-conflict-dispositions',
        headers=headers,
        json={
            'signal_kind': 'identifier_conflict',
            'signal_id': str(uuid4()),
            'outcome': 'noted',
            'reason': 'Unknown signal must fail',
        },
    )
    assert forged.status_code == 422
    assert forged.json()['detail'] == 'Invalid conflict disposition'

    signals = api.get(f'/v1/properties/{pid}/evidence-conflicts', headers=headers)
    assert signals.status_code == 200, signals.text
    body = signals.json()
    assert body['title_verified'] is False
    assert body['unresolved'] is True
    assert len(body['dispositions']) >= 2
    assert {row['id'] for row in body['dispositions']} >= {noted_body['id'], kept.json()['id']}
    assert all(row['signal_id'] in {conflict_id, claim_id} for row in body['dispositions'])

    listed = api.get(f'/v1/properties/{pid}/evidence-conflict-dispositions', headers=headers)
    assert listed.status_code == 200, listed.text
    items = listed.json()['items']
    assert {item['id'] for item in items} >= {noted_body['id'], kept.json()['id']}
    assert all(item['title_effect'] == 'none' for item in items)
    assert all(item['verification_unchanged'] is True for item in items)

    claim_after = api.get(f'/v1/properties/{pid}/claims', headers=headers)
    assert claim_after.status_code == 200
    assert claim_after.json()['items'][0]['verification_status'] == 'unverified'
    identifiers = api.get(f'/v1/properties/{pid}/identifiers', headers=headers)
    assert identifiers.status_code == 200
    conflict_rows = [row for row in identifiers.json()['items'] if row['id'] == conflict_id]
    assert conflict_rows and conflict_rows[0]['status'] == 'conflict'

    assert api.put(f'/v1/properties/{pid}/access', headers=headers, json=share).status_code == 200
    as_subject(peer)
    viewer_list = api.get(f'/v1/properties/{pid}/evidence-conflict-dispositions', headers=headers)
    assert viewer_list.status_code == 200
    assert any(item['id'] == noted_body['id'] for item in viewer_list.json()['items'])
    viewer_write = api.post(
        f'/v1/properties/{pid}/evidence-conflict-dispositions',
        headers=headers,
        json={
            'signal_kind': 'identifier_conflict',
            'signal_id': conflict_id,
            'outcome': 'noted',
            'reason': 'Viewer must not dispose',
        },
    )
    assert viewer_write.status_code == 404

    as_subject('alice')
    from app.main import app
    from app.auth import require_mfa
    from fastapi import HTTPException

    def denied_mfa_dep():
        raise HTTPException(403, 'MFA required')

    app.dependency_overrides[require_mfa] = denied_mfa_dep
    try:
        denied_mfa = api.post(
            f'/v1/properties/{pid}/evidence-conflict-dispositions',
            headers=headers,
            json={
                'signal_kind': 'identifier_conflict',
                'signal_id': conflict_id,
                'outcome': 'noted',
                'reason': 'MFA denial path',
            },
        )
        assert denied_mfa.status_code == 403
    finally:
        app.dependency_overrides[require_mfa] = lambda: True


def test_property_dedup_candidates_stay_non_merge(api, private_record):
    """Same-tenant evidence similarity candidates; human review never merges or verifies."""
    pid, peer, headers, share, as_subject = private_record
    # Unique labels avoid combinatorial label matches from earlier private_record uses
    # exhausting the generate insert cap before this identifier pair is recorded.
    unique = str(uuid4())
    twin = api.post(
        '/v1/properties',
        headers=headers,
        json={'label': f'Dedup twin {unique}', 'jurisdiction': 'KA'},
    )
    assert twin.status_code == 201, twin.text
    pid_b = twin.json()['id']
    assert api.patch(
        f'/v1/properties/{pid}',
        headers=headers,
        json={'label': f'Dedup primary {unique}', 'jurisdiction': 'KA'},
    ).status_code == 200
    shared_value = f'DEDUP-{unique[:8]}'
    for property_id in (pid, pid_b):
        recorded = api.post(
            f'/v1/properties/{property_id}/identifiers',
            headers=headers,
            json={'scheme': 'survey', 'identifier_value': shared_value},
        )
        assert recorded.status_code == 200, recorded.text

    generated = api.post('/v1/dedup-candidates/generate', headers=headers)
    assert generated.status_code == 200, generated.text
    body = generated.json()
    assert body['created_count'] >= 1
    assert body['properties_merged'] is False
    assert body['title_effect'] == 'none'
    assert 'not title proof' in body['notice'].lower()

    items = []
    cursor = None
    for _ in range(20):
        listed = api.get(
            '/v1/dedup-candidates',
            headers=headers,
            params={'limit': 100, **({'cursor': cursor} if cursor else {})},
        )
        assert listed.status_code == 200, listed.text
        assert listed.json()['notice']
        items.extend(listed.json()['items'])
        cursor = listed.json()['next_cursor']
        if not cursor:
            break
    matches = [
        row for row in items
        if {row['property_a_id'], row['property_b_id']} == {pid, pid_b}
    ]
    assert matches, {
        'created': body,
        'pair': {pid, pid_b},
        'sample': items[:5],
        'count': len(items),
    }
    candidate = next(row for row in matches if row['match_basis'] == 'shared_identifier')
    assert candidate['properties_merged'] is False
    assert candidate['title_effect'] == 'none'
    assert candidate['match_value_normalized'] == shared_value.lower()
    cid = candidate['id']

    compared = api.get(f'/v1/dedup-candidates/{cid}', headers=headers)
    assert compared.status_code == 200, compared.text
    comparison = compared.json()
    assert comparison['title_verified'] is False
    assert comparison['properties_merged'] is False
    assert comparison['property_a']['property_id'] in {pid, pid_b}
    assert comparison['property_b']['property_id'] in {pid, pid_b}
    assert comparison['property_a']['property_id'] != comparison['property_b']['property_id']

    for outcome in ('merge', 'merged', 'verified', 'title', 'same_title', 'accepted'):
        rejected = api.post(
            f'/v1/dedup-candidates/{cid}/reviews',
            headers=headers,
            json={'outcome': outcome, 'reason': 'Merge-like outcomes must be rejected'},
        )
        assert rejected.status_code == 422, rejected.text

    reviewed = api.post(
        f'/v1/dedup-candidates/{cid}/reviews',
        headers=headers,
        json={
            'outcome': 'keep_separate',
            'reason': 'Human keep-separate review; do not merge these properties',
        },
    )
    assert reviewed.status_code == 201, reviewed.text
    review_body = reviewed.json()
    assert review_body['properties_merged'] is False
    assert review_body['title_effect'] == 'none'
    assert review_body['verification_unchanged'] is True
    assert review_body['candidate_status'] == 'reviewed_keep_separate'
    assert 'does not merge properties' in review_body['notice'].lower()

    flagged = api.post(
        f'/v1/dedup-candidates/{cid}/reviews',
        headers=headers,
        json={
            'outcome': 'flag_possible_duplicate',
            'reason': 'Possible duplicate flagged without merging records',
        },
    )
    assert flagged.status_code == 201, flagged.text
    assert flagged.json()['candidate_status'] == 'reviewed_possible_duplicate'

    after = api.get(f'/v1/dedup-candidates/{cid}', headers=headers)
    assert after.status_code == 200
    assert after.json()['candidate']['status'] == 'reviewed_possible_duplicate'
    assert after.json()['properties_merged'] is False

    assert api.get(f'/v1/properties/{pid}', headers=headers).status_code == 200
    assert api.get(f'/v1/properties/{pid_b}', headers=headers).status_code == 200
    claims_a = api.get(f'/v1/properties/{pid}/claims', headers=headers)
    assert claims_a.status_code == 200

    reviews = api.get(f'/v1/dedup-candidates/{cid}/reviews', headers=headers)
    assert reviews.status_code == 200
    assert len(reviews.json()['items']) >= 2
    assert all(item['properties_merged'] is False for item in reviews.json()['items'])

    assert api.put(f'/v1/properties/{pid}/access', headers=headers, json=share).status_code == 200
    as_subject(peer)
    viewer_list = api.get('/v1/dedup-candidates', headers=headers)
    assert viewer_list.status_code == 200
    # Viewer cannot read property_b, so the pair stays hidden under candidate RLS.
    assert all(item['id'] != cid for item in viewer_list.json()['items'])
    viewer_generate = api.post('/v1/dedup-candidates/generate', headers=headers)
    assert viewer_generate.status_code == 403
    viewer_review = api.post(
        f'/v1/dedup-candidates/{cid}/reviews',
        headers=headers,
        json={'outcome': 'needs_more_evidence', 'reason': 'Viewer must not review'},
    )
    assert viewer_review.status_code in (403, 404)

    as_subject('alice')
    from app.main import app
    from app.auth import require_mfa
    from fastapi import HTTPException

    def denied_mfa_dep():
        raise HTTPException(403, 'MFA required')

    app.dependency_overrides[require_mfa] = denied_mfa_dep
    try:
        denied_mfa = api.post(
            f'/v1/dedup-candidates/{cid}/reviews',
            headers=headers,
            json={'outcome': 'needs_more_evidence', 'reason': 'MFA denial path'},
        )
        assert denied_mfa.status_code == 403
    finally:
        app.dependency_overrides[require_mfa] = lambda: True

    with psycopg.connect(DSN) as owner:
        assert owner.execute(
            "SELECT to_regprocedure('public.merge_properties(uuid,uuid,uuid)')"
        ).fetchone()[0] is None
    with pytest.raises(psycopg.errors.InsufficientPrivilege), runtime(A) as conn:
        conn.execute(
            "INSERT INTO property_dedup_candidates "
            "(tenant_id, property_a_id, property_b_id, match_basis, match_scheme, "
            "match_value_normalized, generated_by) VALUES (%s,%s,%s,'normalized_label','','x','alice')",
            (A, pid, pid_b),
        )


def test_evidence_graph_projects_attribution_edges_without_title(api, private_record, monkeypatch):
    _storage(monkeypatch)
    pid, peer, headers, _, as_subject = private_record
    empty = api.get(f'/v1/properties/{pid}/evidence-graph', headers=headers)
    assert empty.status_code == 200, empty.text
    assert empty.json() == {
        'property_id': pid,
        'title_verified': False,
        'notice': (
            'Evidence graph projection only. Not a title certificate; claims remain unverified; '
            'reviews are not title; document citations do not change scan state.'
        ),
        'edges': [],
    }
    source = api.post('/v1/sources', headers=headers, json={
        'name': 'Graph note', 'origin': 'user_supplied', 'jurisdiction': 'Bengaluru Urban',
    })
    assert source.status_code == 201, source.text
    source_id = source.json()['id']
    claim = api.post(f'/v1/properties/{pid}/claims', headers=headers, json={
        'statement': 'Unverified graph claim', 'source_id': source_id,
    })
    assert claim.status_code == 201, claim.text
    claim_id = claim.json()['id']
    identifier = api.post(
        f'/v1/properties/{pid}/identifiers',
        headers=headers,
        json={'scheme': 'survey', 'identifier_value': 'GRAPH-1'},
    )
    assert identifier.status_code == 200, identifier.text
    identifier_id = identifier.json()['id']
    uploaded = _upload(api, headers, pid, _pdf())
    assert uploaded.status_code == 201, uploaded.text
    document_id = uploaded.json()['id']
    linked = api.put(
        f'/v1/properties/{pid}/documents/{document_id}/attribution',
        headers=headers,
        json={'claim_id': claim_id, 'source_id': source_id, 'identifier_id': identifier_id},
    )
    assert linked.status_code == 200, linked.text
    review = api.post(f'/v1/properties/{pid}/reviews', headers=headers, json={
        'disposition': 'recorded',
        'statement': 'Graph review citation, not title',
        'claim_id': claim_id,
        'document_id': document_id,
        'identifier_id': identifier_id,
        'source_id': source_id,
    })
    assert review.status_code == 201, review.text
    review_id = review.json()['id']
    versions = {}
    for resolution in ('conflict', 'supersede'):
        recorded = api.post(f'/v1/properties/{pid}/identifiers', headers=headers, json={
            'scheme': 'survey', 'identifier_value': f'GRAPH-{resolution}', 'resolution': resolution,
        })
        assert recorded.status_code == 200, recorded.text
        versions[resolution] = recorded.json()['id']
    correction = api.patch(f'/v1/properties/{pid}', headers=headers, json={
        'label': 'Corrected graph property', 'jurisdiction': 'Bengaluru Urban',
    })
    assert correction.status_code == 200 and correction.json()['changed'], correction.text
    corrections = api.get(f'/v1/properties/{pid}/corrections', headers=headers)
    assert corrections.status_code == 200, corrections.text
    correction_id = corrections.json()['items'][0]['id']
    graph = api.get(f'/v1/properties/{pid}/evidence-graph', headers=headers)
    assert graph.status_code == 200, graph.text
    body = graph.json()
    assert body['title_verified'] is False
    assert 'Evidence graph projection only' in body['notice']
    assert 'ciphertext' not in graph.text and 'SELECT' not in graph.text
    edge_set = {
        (e['from_kind'], e['from_id'], e['to_kind'], e['to_id'], e['relation'])
        for e in body['edges']
    }
    assert ('claim', claim_id, 'source', source_id, 'cites_source') in edge_set
    assert ('document', document_id, 'claim', claim_id, 'attributed_to_claim') in edge_set
    assert ('document', document_id, 'source', source_id, 'attributed_to_source') in edge_set
    assert ('document', document_id, 'identifier', identifier_id, 'attributed_to_identifier') in edge_set
    assert ('review', review_id, 'claim', claim_id, 'cites_claim') in edge_set
    assert ('review', review_id, 'document', document_id, 'cites_document') in edge_set
    assert ('review', review_id, 'identifier', identifier_id, 'cites_identifier') in edge_set
    assert ('review', review_id, 'source', source_id, 'cites_source') in edge_set
    assert ('identifier', versions['conflict'], 'identifier', identifier_id, 'conflicts_with_identifier') in edge_set
    assert ('identifier', versions['supersede'], 'identifier', identifier_id, 'supersedes_identifier') in edge_set
    assert ('correction', correction_id, 'property', pid, 'corrects_property') in edge_set
    as_subject(peer)
    denied = api.get(f'/v1/properties/{pid}/evidence-graph', headers=headers)
    assert denied.status_code == 404
    assert 'Unverified graph claim' not in denied.text
    as_subject('alice')
    from app.main import app
    from app.auth import verified_subject
    app.dependency_overrides.pop(verified_subject, None)
    unauth = api.get(f'/v1/properties/{pid}/evidence-graph', headers=headers)
    assert unauth.status_code in (401, 503)
    assert 'Unverified graph claim' not in unauth.text
    app.dependency_overrides[verified_subject] = lambda: 'alice'


def test_export_requires_live_creator_consent_and_stays_unverified(api, private_record, monkeypatch):
    _storage(monkeypatch)
    pid, _, headers, _, _ = private_record
    secret = 'Claim text that must stay out of a refused export'
    assert api.post(f'/v1/properties/{pid}/claims', headers=headers, json={'statement': secret}).status_code == 201
    assert api.post(f'/v1/properties/{pid}/identifiers', headers=headers, json={'scheme': 'internal', 'identifier_value': 'INT-1'}).status_code == 200
    refused = api.post(f'/v1/properties/{pid}/exports', headers=headers)
    assert refused.status_code == 403 and refused.json()['detail'] == 'Export consent required'
    assert secret not in refused.text and 'ciphertext' not in refused.text and 'SELECT' not in refused.text
    with psycopg.connect(DSN) as conn:
        assert conn.execute("SELECT 1 FROM property_audit_events WHERE property_id=%s AND event_type='packet.exported'", (pid,)).fetchall() == []
    consent = api.post(f'/v1/properties/{pid}/consents', headers=headers, json={'purpose': 'passport_export'})
    assert consent.status_code == 200, consent.text
    assert consent.json()['changed'] is True and consent.json()['purpose'] == 'passport_export'
    assert api.post(f'/v1/properties/{pid}/consents', headers=headers, json={'purpose': 'passport_export'}).json()['changed'] is False
    uploaded = _upload(api, headers, pid, _pdf())
    assert uploaded.status_code == 201, uploaded.text
    packet = api.post(f'/v1/properties/{pid}/exports', headers=headers)
    assert packet.status_code == 200, packet.text
    body = packet.json()
    assert body['title_verified'] is False
    assert 'not a title certificate' in body['notice']
    assert body['claims'][0]['statement'] == secret and body['claims'][0]['verification_status'] == 'unverified'
    assert body['identifiers'][0]['identifier_value'] == 'INT-1'
    assert body['documents'][0]['scan_state'] == 'quarantined'
    assert 'ciphertext' not in packet.text and 'nonce' not in packet.text and b'%PDF' not in packet.content
    listed = api.get(f'/v1/properties/{pid}/documents', headers=headers)
    assert listed.status_code == 200, listed.text
    assert listed.json()['items'][0]['scan_state'] == 'quarantined'
    assert 'ciphertext' not in listed.text and 'nonce' not in listed.text and b'%PDF' not in listed.content
    audit = api.get(f'/v1/properties/{pid}/audit', headers=headers)
    assert audit.status_code == 200, audit.text
    exported = [row for row in audit.json()['items'] if row['event_type'] == 'packet.exported']
    assert exported and set(exported[0]) == {'event_type', 'actor_subject', 'recorded_at', 'delivered_at'}
    assert api.request('DELETE', f'/v1/properties/{pid}/consents', headers=headers, json={'purpose': 'passport_export'}).json() == {'changed': True}
    blocked = api.post(f'/v1/properties/{pid}/exports', headers=headers)
    assert blocked.status_code == 403 and blocked.json()['detail'] == 'Export consent required'
    assert secret not in blocked.text
    with psycopg.connect(DSN) as conn:
        assert len(conn.execute("SELECT 1 FROM property_audit_events WHERE property_id=%s AND event_type='packet.exported'", (pid,)).fetchall()) == 1


def test_delegated_writer_cannot_consent_or_export(api, private_record):
    from datetime import datetime, timedelta, timezone
    pid, peer, headers, data, as_subject = private_record
    secret = 'Delegated writer must not receive this claim'
    assert api.post(f'/v1/properties/{pid}/claims', headers=headers, json={'statement': secret}).status_code == 201
    editor = _editor('consent-editor-' + str(uuid4()))
    expiry = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    grant = {'recipient_subject': editor, 'expires_at': expiry}
    assert api.put(f'/v1/properties/{pid}/writers', headers=headers, json=grant).json() == {'changed': True}
    as_subject(editor)
    consent = api.post(f'/v1/properties/{pid}/consents', headers=headers, json={'purpose': 'passport_export'})
    export = api.post(f'/v1/properties/{pid}/exports', headers=headers)
    assert consent.status_code == 404 and export.status_code == 404
    assert secret not in consent.text and secret not in export.text
    as_subject('alice')
    assert api.put(f'/v1/properties/{pid}/access', headers=headers, json=data).status_code == 200
    as_subject(peer)
    assert api.post(f'/v1/properties/{pid}/consents', headers=headers, json={'purpose': 'passport_export'}).status_code == 404
    assert api.post(f'/v1/properties/{pid}/exports', headers=headers).status_code == 404
    as_subject('alice')
    with psycopg.connect(DSN) as conn:
        assert conn.execute("SELECT 1 FROM property_consents WHERE property_id=%s", (pid,)).fetchall() == []


def test_ledger_row_follows_property_create_and_rejects_rewrite(api, private_record):
    pid, _, headers, _, _ = private_record
    with psycopg.connect(DSN) as conn:
        delivered = conn.execute("""SELECT event_type, actor_subject FROM audit_ledger
          WHERE property_id=%s AND event_type='property.created'""", (pid,)).fetchall()
        before = conn.execute('SELECT count(*) FROM audit_ledger').fetchone()[0]
    assert delivered == [('property.created', 'alice')]
    audit = api.get(f'/v1/properties/{pid}/audit', headers=headers)
    assert audit.status_code == 200, audit.text
    created = [row for row in audit.json()['items'] if row['event_type'] == 'property.created']
    assert created and set(created[0]) == {'event_type', 'actor_subject', 'recorded_at', 'delivered_at'}
    assert created[0]['actor_subject'] == 'alice'
    with pytest.raises(psycopg.errors.InsufficientPrivilege), runtime(A) as conn:
        conn.execute("UPDATE audit_ledger SET event_type='forged' WHERE property_id=%s", (pid,))
    with pytest.raises(psycopg.errors.InsufficientPrivilege), runtime(A) as conn:
        conn.execute('DELETE FROM audit_ledger WHERE property_id=%s', (pid,))
    with pytest.raises(psycopg.Error), runtime(A) as conn:
        conn.execute('TRUNCATE audit_ledger')
    for statement in (
        "UPDATE audit_ledger SET event_type='forged'",
        'DELETE FROM audit_ledger',
        'TRUNCATE audit_ledger',
    ):
        with pytest.raises(psycopg.errors.InsufficientPrivilege, match='append-only'), psycopg.connect(DSN) as conn:
            conn.execute(statement)
    with pytest.raises(psycopg.errors.InsufficientPrivilege, match='append-only'), psycopg.connect(DSN) as conn:
        conn.execute("""INSERT INTO audit_ledger
          (source_event_id, source_table, tenant_id, property_id, actor_subject, event_type, recorded_at)
          VALUES (%s, 'property_audit_events', %s, %s, 'alice', 'property.created', clock_timestamp())""",
                     (uuid4(), A, pid))
    with psycopg.connect(DSN) as conn:
        assert conn.execute('SELECT count(*) FROM audit_ledger').fetchone()[0] == before
    as_other = 'audit-cross-' + str(uuid4())
    with psycopg.connect(DSN) as conn:
        conn.execute("INSERT INTO tenant_memberships VALUES (%s, %s, 'owner')", (B, as_other))
    from app.main import app
    from app.auth import verified_subject
    app.dependency_overrides[verified_subject] = lambda: as_other
    assert api.get(f'/v1/properties/{pid}/audit', headers={'X-Tenant-ID': str(B)}).status_code == 404
    assert api.get(f'/v1/properties/{pid}/documents', headers={'X-Tenant-ID': str(B)}).status_code == 404


def test_property_lifecycle_passport_and_ownership_actions(api, private_record):
    """Coherent vertical slice: evidence â†’ review â†’ diligence â†’ passport â†’ task â†’ audit."""
    pid, peer, headers, _share_data, _as_subject = private_record
    claim = api.post(
        f'/v1/properties/{pid}/claims',
        headers=headers,
        json={'statement': 'Lifecycle claim remains unverified'},
    )
    assert claim.status_code == 201, claim.text
    review = api.post(
        f'/v1/properties/{pid}/reviews',
        headers=headers,
        json={'disposition': 'recorded', 'statement': 'Qualified opinion only; not title'},
    )
    assert review.status_code == 201, review.text
    assert review.json()['title_effect'] == 'none'
    diligence = api.post(
        f'/v1/properties/{pid}/requests',
        headers=headers,
        json={'title': 'Lifecycle diligence', 'body': 'Collect evidence pack for review'},
    )
    assert diligence.status_code == 201, diligence.text
    consent = api.post(f'/v1/properties/{pid}/consents', headers=headers, json={'purpose': 'passport_export'})
    assert consent.status_code == 200, consent.text
    passport = api.post(f'/v1/properties/{pid}/passport-versions', headers=headers)
    assert passport.status_code == 201, passport.text
    assert passport.json()['legal_ownership_asserted'] is False
    assert passport.json()['title_verified'] is False
    task = api.post(
        f'/v1/properties/{pid}/ownership-actions',
        headers=headers,
        json={
            'title': 'Follow up mutation filing',
            'body': 'User-defined ownership follow-up',
            'assignee_subject': peer,
        },
    )
    assert task.status_code == 201, task.text
    assert task.json()['ownership_changed'] is False
    done = api.post(
        f'/v1/properties/{pid}/ownership-actions/{task.json()["id"]}/complete',
        headers=headers,
        json={'completion_note': 'Filed paperwork copy retained in workspace'},
    )
    assert done.status_code == 200, done.text
    packet = api.post(f'/v1/properties/{pid}/exports', headers=headers)
    assert packet.status_code == 200, packet.text
    assert packet.json()['title_verified'] is False
    audit = api.get(f'/v1/properties/{pid}/audit', headers=headers)
    assert audit.status_code == 200, audit.text
    event_types = {row['event_type'] for row in audit.json()['items']}
    assert 'passport.version_recorded' in event_types
    assert 'ownership_action.opened' in event_types
    assert 'ownership_action.completed' in event_types
    assert 'packet.exported' in event_types
    assert 'diligence.opened' in event_types


def test_passport_versions_require_consent_and_never_assert_ownership(api, private_record):
    """E04 passport versions are consented evidence snapshots only."""
    pid, _peer, headers, _share, _as_subject = private_record
    denied = api.post(f'/v1/properties/{pid}/passport-versions', headers=headers)
    assert denied.status_code == 403, denied.text
    assert denied.json()['detail'] == 'Export consent required'

    consent = api.post(f'/v1/properties/{pid}/consents', headers=headers, json={'purpose': 'passport_export'})
    assert consent.status_code == 200, consent.text
    claim = api.post(
        f'/v1/properties/{pid}/claims',
        headers=headers,
        json={'statement': 'Passport claim remains unverified'},
    )
    assert claim.status_code == 201, claim.text
    claim_id = claim.json()['id']

    created = api.post(f'/v1/properties/{pid}/passport-versions', headers=headers)
    assert created.status_code == 201, created.text
    body = created.json()
    assert body['version_number'] == 1
    assert body['title_verified'] is False
    assert body['legal_ownership_asserted'] is False
    assert 'not a title certificate' in body['notice'].lower()
    assert 'not independent legal ownership' in body['notice'].lower()
    assert claim_id in body['claim_ids']
    assert body['property_label']
    assert body['property_jurisdiction']

    listed = api.get(f'/v1/properties/{pid}/passport-versions', headers=headers)
    assert listed.status_code == 200, listed.text
    assert listed.json()['notice']
    assert listed.json()['items'][0]['id'] == body['id']
    fetched = api.get(f'/v1/properties/{pid}/passport-versions/{body["id"]}', headers=headers)
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()['title_verified'] is False
    assert fetched.json()['legal_ownership_asserted'] is False

    second = api.post(f'/v1/properties/{pid}/passport-versions', headers=headers)
    assert second.status_code == 201, second.text
    assert second.json()['version_number'] == 2

    revoke = api.request(
        'DELETE', f'/v1/properties/{pid}/consents', headers=headers, json={'purpose': 'passport_export'},
    )
    assert revoke.status_code == 200, revoke.text
    blocked = api.post(f'/v1/properties/{pid}/passport-versions', headers=headers)
    assert blocked.status_code == 403, blocked.text


def _passport_signing(monkeypatch):
    import base64
    monkeypatch.setenv('OYDP_PASSPORT_SIGNING_KEY_ID', 'e04-ci-key')
    monkeypatch.setenv(
        'OYDP_PASSPORT_SIGNING_SEED',
        base64.urlsafe_b64encode(b'E' * 32).decode().rstrip('='),
    )


def test_e04_passport_timeline_share_manifest_lifecycle_proof(api, private_record, monkeypatch):
    """Proof: upload → timeline → selective share → verify → revoke blocks → erasure."""
    from datetime import datetime, timedelta, timezone
    from app.main import app
    from app.auth import verified_subject
    from app.documents import get_document_scanner

    _passport_signing(monkeypatch)
    _storage(monkeypatch)
    app.dependency_overrides[get_document_scanner] = lambda: _GateScanner()

    pid, peer, headers, _share, as_subject = private_record
    as_subject('alice')

    uploaded = _upload(api, headers, pid, _pdf(b'OYDP-SYNTHETIC-REJECT'))
    assert uploaded.status_code == 201, uploaded.text
    document_id = uploaded.json()['id']
    assert uploaded.json()['scan_state'] == 'quarantined'
    assert 'ciphertext' not in uploaded.json()

    consent = api.post(f'/v1/properties/{pid}/consents', headers=headers, json={'purpose': 'passport_export'})
    assert consent.status_code == 200, consent.text
    claim = api.post(
        f'/v1/properties/{pid}/claims',
        headers=headers,
        json={'statement': 'E04 selective share claim remains unverified'},
    )
    assert claim.status_code == 201, claim.text
    claim_id = claim.json()['id']

    version = api.post(f'/v1/properties/{pid}/passport-versions', headers=headers)
    assert version.status_code == 201, version.text
    version_id = version.json()['id']
    assert document_id in version.json()['document_ids']
    assert claim_id in version.json()['claim_ids']

    timeline = api.get(f'/v1/properties/{pid}/passport-timeline', headers=headers)
    assert timeline.status_code == 200, timeline.text
    event_types = [item['event_type'] for item in timeline.json()['items']]
    assert 'document.quarantined' in event_types
    assert 'passport.version_recorded' in event_types
    doc_events = [item for item in timeline.json()['items'] if item['document_id'] == document_id]
    assert doc_events
    assert doc_events[0]['document_scan_state'] == 'quarantined'
    assert doc_events[0]['document_sha256']
    version_events = [item for item in timeline.json()['items'] if item['passport_version_id'] == version_id]
    assert version_events
    assert version_events[0]['passport_version_number'] == 1
    assert 'not a title certificate' in timeline.json()['notice'].lower()

    valid_until = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()
    shared = api.post(
        f'/v1/properties/{pid}/passport-shares',
        headers=headers,
        json={
            'passport_version_id': version_id,
            'recipient_subject': peer,
            'purpose': 'diligence_review',
            'selected_fields': ['claims', 'documents', 'scan_state', 'property_label'],
            'selected_claim_ids': [claim_id],
            'selected_document_ids': [document_id],
            'valid_until': valid_until,
        },
    )
    assert shared.status_code == 201, shared.text
    share_body = shared.json()
    assert share_body['status'] == 'active'
    assert share_body['legal_ownership_asserted'] is False
    assert share_body['title_verified'] is False
    token = share_body['retrieval_token']
    assert token and len(token) >= 16
    manifest = share_body['manifest']
    assert manifest['evidence_scope'] == 'oydp_held_evidence'
    assert manifest['manifest_schema'] == 'oydp.passport.manifest.v1'
    assert 'OYDP-held evidence' in manifest['verification_instructions']
    assert manifest['key_id'] == 'e04-ci-key'

    key = api.get(f"/v1/passport-signing-keys/{manifest['key_id']}")
    assert key.status_code == 200, key.text
    assert key.json()['algorithm'] == 'Ed25519'

    verified = api.post(
        '/v1/passport-manifests/verify',
        json={
            'key_id': manifest['key_id'],
            'canonical_json': manifest['canonical_json'],
            'digest': manifest['digest'],
            'signature': manifest['signature'],
        },
    )
    assert verified.status_code == 200, verified.text
    assert verified.json() == {
        'valid': True,
        'digest_matches': True,
        'signature_valid': True,
        'known_key': True,
        'evidence_scope': 'oydp_held_evidence',
        'notice': verified.json()['notice'],
    }

    tampered = api.post(
        '/v1/passport-manifests/verify',
        json={
            'key_id': manifest['key_id'],
            'canonical_json': manifest['canonical_json'][:-1] + (
                'X' if manifest['canonical_json'][-1] != 'X' else 'Y'
            ),
            'digest': manifest['digest'],
            'signature': manifest['signature'],
        },
    )
    assert tampered.status_code == 200, tampered.text
    assert tampered.json()['valid'] is False
    assert tampered.json()['digest_matches'] is False

    unknown_key = api.post(
        '/v1/passport-manifests/verify',
        json={
            'key_id': 'unknown-signing-key',
            'canonical_json': manifest['canonical_json'],
            'digest': manifest['digest'],
            'signature': manifest['signature'],
        },
    )
    assert unknown_key.status_code == 200, unknown_key.text
    assert unknown_key.json()['known_key'] is False
    assert unknown_key.json()['valid'] is False
    assert api.get('/v1/passport-signing-keys/unknown-signing-key').status_code == 404

    as_subject(peer)
    package = api.post(
        f"/v1/passport-shares/{share_body['id']}/retrieve",
        headers=headers,
        json={'retrieval_token': token},
    )
    assert package.status_code == 200, package.text
    assert package.json()['claims'][0]['id'] == claim_id
    assert package.json()['documents'][0]['id'] == document_id
    assert package.json()['documents'][0]['scan_state'] == 'quarantined'
    assert 'ciphertext' not in package.json()['documents'][0]
    assert package.json()['title_verified'] is False

    as_subject('alice')
    revoked = api.post(
        f"/v1/properties/{pid}/passport-shares/{share_body['id']}/revoke",
        headers=headers,
    )
    assert revoked.status_code == 200, revoked.text
    assert revoked.json()['status'] == 'revoked'

    as_subject(peer)
    blocked = api.post(
        f"/v1/passport-shares/{share_body['id']}/retrieve",
        headers=headers,
        json={'retrieval_token': token},
    )
    assert blocked.status_code == 404, blocked.text

    # Expired grant also blocks fresh retrieval.
    as_subject('alice')
    consent2 = api.post(f'/v1/properties/{pid}/consents', headers=headers, json={'purpose': 'passport_export'})
    assert consent2.status_code == 200, consent2.text
    version2 = api.post(f'/v1/properties/{pid}/passport-versions', headers=headers)
    assert version2.status_code == 201, version2.text
    expired_until = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    expired_share = api.post(
        f'/v1/properties/{pid}/passport-shares',
        headers=headers,
        json={
            'passport_version_id': version2.json()['id'],
            'recipient_subject': peer,
            'purpose': 'owner_archive',
            'selected_fields': ['claims'],
            'selected_claim_ids': [claim_id],
            'valid_until': expired_until,
        },
    )
    assert expired_share.status_code == 201, expired_share.text
    with psycopg.connect(DSN) as conn:
        conn.execute("SET LOCAL session_replication_role = replica")
        conn.execute(
            """UPDATE property_passport_shares
               SET valid_from=clock_timestamp()-interval '2 hours',
                   valid_until=clock_timestamp()-interval '1 second'
               WHERE id=%s""",
            (expired_share.json()['id'],),
        )
    as_subject(peer)
    expired_blocked = api.post(
        f"/v1/passport-shares/{expired_share.json()['id']}/retrieve",
        headers=headers,
        json={'retrieval_token': expired_share.json()['retrieval_token']},
    )
    assert expired_blocked.status_code == 404, expired_blocked.text

    as_subject('alice')
    hold = api.post(
        f'/v1/properties/{pid}/passport-lifecycle-requests',
        headers=headers,
        json={
            'request_kind': 'hold',
            'reason': 'Legal hold during diligence dispute',
            'hold_until': (datetime.now(timezone.utc) + timedelta(days=30)).isoformat(),
        },
    )
    assert hold.status_code == 201, hold.text
    assert hold.json()['status'] == 'held'
    assert hold.json()['backup_policy'] == 'no_eligible_erasure_under_hold'

    deletion_while_held = api.post(
        f'/v1/properties/{pid}/passport-lifecycle-requests',
        headers=headers,
        json={'request_kind': 'deletion', 'reason': 'Owner requests erasure of quarantined bytes'},
    )
    assert deletion_while_held.status_code == 201, deletion_while_held.text
    blocked_erasure = api.post(
        f"/v1/properties/{pid}/passport-lifecycle-requests/{deletion_while_held.json()['id']}/decide",
        headers=headers,
        json={'decision': 'complete', 'decision_note': 'Attempt erasure under hold'},
    )
    assert blocked_erasure.status_code == 409, blocked_erasure.text

    clear_hold = api.post(
        f"/v1/properties/{pid}/passport-lifecycle-requests/{hold.json()['id']}/decide",
        headers=headers,
        json={'decision': 'complete', 'decision_note': 'Hold released after review'},
    )
    assert clear_hold.status_code == 200, clear_hold.text

    erasure = api.post(
        f"/v1/properties/{pid}/passport-lifecycle-requests/{deletion_while_held.json()['id']}/decide",
        headers=headers,
        json={'decision': 'complete', 'decision_note': 'Eligible primary-store erasure after hold lift'},
    )
    assert erasure.status_code == 200, erasure.text
    assert erasure.json()['status'] == 'completed'
    assert erasure.json()['ciphertext_cleared'] >= 1
    assert erasure.json()['indices_retained'] is True
    assert erasure.json()['backup_policy'] == 'erasure_applied_primary_store'

    docs = api.get(f'/v1/properties/{pid}/documents', headers=headers)
    assert docs.status_code == 200, docs.text
    erased = next(item for item in docs.json()['items'] if item['id'] == document_id)
    assert erased['bytes_erased_at'] is not None
    assert erased['scan_state'] == 'quarantined'
    assert 'ciphertext' not in erased

    notes = api.get('/v1/passport-notifications', headers=headers)
    assert notes.status_code == 200, notes.text
    assert notes.json()['items']
    kinds = {item['event_kind'] for item in notes.json()['items']}
    assert 'share_created' in kinds or 'lifecycle_completed' in kinds or 'erasure_applied' in kinds



def test_ownership_action_tasks_never_change_ownership(api, private_record):
    """E05 ownership actions are workspace tasks with explicit non-ownership invariants."""
    from datetime import datetime, timedelta, timezone

    pid, peer, headers, share_data, as_subject = private_record
    due = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()
    opened = api.post(
        f'/v1/properties/{pid}/ownership-actions',
        headers=headers,
        json={
            'title': 'Gather mutation papers',
            'body': 'User-defined follow-up; not a title change',
            'assignee_subject': peer,
            'due_at': due,
            'due_timezone': 'Asia/Kolkata',
        },
    )
    assert opened.status_code == 201, opened.text
    task = opened.json()
    assert task['status'] == 'open'
    assert task['visible_status'] == 'open'
    assert task['ownership_changed'] is False
    assert task['legal_effect'] == 'none'
    assert task['source_kind'] == 'user_defined'
    assert task['assignee_subject'] == peer
    assert task['rule_version_id'] is None
    assert task['due_timezone'] == 'Asia/Kolkata'
    assert 'does not change legal ownership' in task['notice'].lower()
    action_id = task['id']

    listed = api.get(f'/v1/properties/{pid}/ownership-actions', headers=headers)
    assert listed.status_code == 200, listed.text
    assert listed.json()['items'][0]['id'] == action_id
    assert listed.json()['items'][0]['visible_status'] == 'open'

    completed = api.post(
        f'/v1/properties/{pid}/ownership-actions/{action_id}/complete',
        headers=headers,
        json={'completion_note': 'Documents gathered; ownership unchanged'},
    )
    assert completed.status_code == 200, completed.text
    assert completed.json()['status'] == 'completed'
    assert completed.json()['visible_status'] == 'completed'
    assert completed.json()['ownership_changed'] is False
    assert completed.json()['legal_effect'] == 'none'
    assert completed.json()['completion_note'] == 'Documents gathered; ownership unchanged'

    again = api.post(
        f'/v1/properties/{pid}/ownership-actions/{action_id}/complete',
        headers=headers,
        json={'completion_note': 'Must not re-complete'},
    )
    assert again.status_code == 404, again.text

    cancelable = api.post(
        f'/v1/properties/{pid}/ownership-actions',
        headers=headers,
        json={'title': 'Cancelable task', 'body': 'Will be cancelled without ownership effect'},
    )
    assert cancelable.status_code == 201, cancelable.text
    cancelled = api.post(
        f'/v1/properties/{pid}/ownership-actions/{cancelable.json()["id"]}/cancel',
        headers=headers,
    )
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()['status'] == 'cancelled'
    assert cancelled.json()['visible_status'] == 'cancelled'
    assert cancelled.json()['ownership_changed'] is False

    outsider = 'action-outsider-' + str(uuid4())
    invalid_assignee = api.post(
        f'/v1/properties/{pid}/ownership-actions',
        headers=headers,
        json={'title': 'Bad assignee', 'body': 'Assignee must be a tenant member', 'assignee_subject': outsider},
    )
    assert invalid_assignee.status_code == 422, invalid_assignee.text

    missing_tz = api.post(
        f'/v1/properties/{pid}/ownership-actions',
        headers=headers,
        json={
            'title': 'Timezone without due date',
            'body': 'A timezone requires a due date',
            'due_timezone': 'Asia/Kolkata',
        },
    )
    assert missing_tz.status_code == 422, missing_tz.text

    # Shared reader without write grant cannot open tasks.
    assert api.put(f'/v1/properties/{pid}/access', headers=headers, json=share_data).status_code == 200
    as_subject(peer)
    denied_reader = api.post(
        f'/v1/properties/{pid}/ownership-actions',
        headers=headers,
        json={'title': 'Reader task', 'body': 'Readers must not open ownership actions'},
    )
    assert denied_reader.status_code == 404, denied_reader.text
    as_subject('alice')


def test_ownership_action_rule_suggestions_require_ack_and_source_context(api, private_record):
    """E05.2: published versioned rules suggest tasks only after acknowledgment of source context."""
    from datetime import datetime, timedelta, timezone

    pid, peer, headers, share_data, as_subject = private_record
    now = datetime.now(timezone.utc)
    ack = 'I acknowledge this suggestion is advisory and not a legal filing requirement'
    draft = api.post(
        '/v1/ownership-action-rules',
        headers=headers,
        json={
            'rule_key': 'ka-mutation-followup',
            'applicability_jurisdiction': 'KA',
            'effective_from': (now - timedelta(days=1)).isoformat(),
            'effective_to': (now + timedelta(days=30)).isoformat(),
            'suggested_title': 'Confirm mutation paperwork readiness',
            'suggested_body': 'Review whether mutation papers are complete for this workspace property.',
            'source_label': 'Synthetic KA procedural note',
            'source_url': 'https://example.invalid/ka-mutation-note',
            'source_context': (
                'Synthetic source context for KA workspace follow-up. '
                'Not a determination that mutation filing is legally required.'
            ),
            'acknowledgment_text': ack,
        },
    )
    assert draft.status_code == 201, draft.text
    version = draft.json()
    assert version['status'] == 'draft'
    assert version['mandatory_claim'] is False
    assert version['legal_effect'] == 'none'
    assert version['version_number'] == 1
    version_id = version['id']

    before_publish = api.get(f'/v1/properties/{pid}/ownership-action-suggestions', headers=headers)
    assert before_publish.status_code == 200, before_publish.text
    assert before_publish.json()['items'] == []

    published = api.post(f'/v1/ownership-action-rules/versions/{version_id}/publish', headers=headers)
    assert published.status_code == 200, published.text
    assert published.json()['status'] == 'published'
    assert published.json()['published_by'] == 'alice'

    suggestions = api.get(f'/v1/properties/{pid}/ownership-action-suggestions', headers=headers)
    assert suggestions.status_code == 200, suggestions.text
    body = suggestions.json()
    assert body['notice']
    assert len(body['items']) == 1
    suggestion = body['items'][0]
    assert suggestion['id'] == version_id
    assert suggestion['source_context']
    assert suggestion['acknowledgment_text'] == ack
    assert suggestion['already_open'] is False
    assert suggestion['mandatory_claim'] is False

    missing_ack = api.post(
        f'/v1/properties/{pid}/ownership-actions/from-suggestion',
        headers=headers,
        json={'rule_version_id': version_id, 'acknowledgment_text': 'Wrong acknowledgment'},
    )
    assert missing_ack.status_code == 422, missing_ack.text
    assert missing_ack.json()['detail'] == 'Acknowledgment required'

    as_subject(peer)
    opted_in = api.put(
        '/v1/notification-preferences', headers=headers, json={'channel': 'in_app', 'opted_in': True},
    )
    assert opted_in.status_code == 200, opted_in.text
    as_subject('alice')

    accepted = api.post(
        f'/v1/properties/{pid}/ownership-actions/from-suggestion',
        headers=headers,
        json={
            'rule_version_id': version_id,
            'acknowledgment_text': ack,
            'assignee_subject': peer,
            'due_at': (now + timedelta(days=2)).isoformat(),
        },
    )
    assert accepted.status_code == 201, accepted.text
    task = accepted.json()
    assert task['source_kind'] == 'rule_suggested'
    assert task['rule_version_id'] == version_id
    assert task['acknowledgment_text'] == ack
    assert task['acknowledged_at'] is not None
    assert task['source_context_snapshot'] == suggestion['source_context']
    assert task['source_label_snapshot'] == 'Synthetic KA procedural note'
    assert task['source_url_snapshot'] == 'https://example.invalid/ka-mutation-note'
    assert task['ownership_changed'] is False
    assert task['legal_effect'] == 'none'
    assert task['assignee_subject'] == peer

    as_subject(peer)
    inbox = api.get('/v1/notifications', headers=headers)
    assert inbox.status_code == 200, inbox.text
    assert {
        row['event_kind'] for row in inbox.json()['items'] if row['task_id'] == task['id']
    } == {'assignment', 'due_reminder'}
    as_subject('alice')

    duplicate = api.post(
        f'/v1/properties/{pid}/ownership-actions/from-suggestion',
        headers=headers,
        json={'rule_version_id': version_id, 'acknowledgment_text': ack},
    )
    assert duplicate.status_code == 409, duplicate.text

    other_jurisdiction = api.post(
        '/v1/properties',
        headers=headers,
        json={'label': 'Hyderabad property', 'jurisdiction': 'Hyderabad'},
    )
    assert other_jurisdiction.status_code == 201, other_jurisdiction.text
    other_pid = other_jurisdiction.json()['id']
    mismatched = api.get(f'/v1/properties/{other_pid}/ownership-action-suggestions', headers=headers)
    assert mismatched.status_code == 200, mismatched.text
    assert mismatched.json()['items'] == []
    denied_jurisdiction = api.post(
        f'/v1/properties/{other_pid}/ownership-actions/from-suggestion',
        headers=headers,
        json={'rule_version_id': version_id, 'acknowledgment_text': ack},
    )
    assert denied_jurisdiction.status_code == 422, denied_jurisdiction.text
    assert denied_jurisdiction.json()['detail'] == 'Ownership action rule not applicable'

    withdrawn = api.post(
        f'/v1/ownership-action-rules/versions/{version_id}/withdraw',
        headers=headers,
        json={'reason': 'Superseded synthetic note'},
    )
    assert withdrawn.status_code == 200, withdrawn.text
    assert withdrawn.json()['status'] == 'withdrawn'
    after_withdraw = api.get(f'/v1/properties/{pid}/ownership-action-suggestions', headers=headers)
    assert after_withdraw.status_code == 200, after_withdraw.text
    assert after_withdraw.json()['items'] == []

    stale = api.post(
        '/v1/ownership-action-rules',
        headers=headers,
        json={
            'rule_key': 'ka-expired',
            'applicability_jurisdiction': 'KA',
            'effective_from': (now - timedelta(days=10)).isoformat(),
            'effective_to': (now - timedelta(days=1)).isoformat(),
            'suggested_title': 'Expired suggestion',
            'suggested_body': 'Must not appear after effective_to',
            'source_label': 'Expired note',
            'source_context': 'Expired synthetic context',
            'acknowledgment_text': ack,
        },
    )
    assert stale.status_code == 201, stale.text
    stale_id = stale.json()['id']
    assert api.post(f'/v1/ownership-action-rules/versions/{stale_id}/publish', headers=headers).status_code == 200
    stale_list = api.get(f'/v1/properties/{pid}/ownership-action-suggestions', headers=headers)
    assert stale_list.status_code == 200, stale_list.text
    assert stale_list.json()['items'] == []
    stale_accept = api.post(
        f'/v1/properties/{pid}/ownership-actions/from-suggestion',
        headers=headers,
        json={'rule_version_id': stale_id, 'acknowledgment_text': ack},
    )
    assert stale_accept.status_code == 422, stale_accept.text

    assert api.put(f'/v1/properties/{pid}/access', headers=headers, json=share_data).status_code == 200
    as_subject(peer)
    reader_list = api.get(f'/v1/properties/{pid}/ownership-action-suggestions', headers=headers)
    assert reader_list.status_code == 200, reader_list.text
    reader_accept = api.post(
        f'/v1/properties/{pid}/ownership-actions/from-suggestion',
        headers=headers,
        json={'rule_version_id': version_id, 'acknowledgment_text': ack},
    )
    assert reader_accept.status_code == 404, reader_accept.text
def test_ownership_action_assignee_completion_inbox_and_audit(api, private_record):
    """E05.1: assignee may complete with evidence; inbox is actor-scoped; audit records transitions."""
    from datetime import datetime, timedelta, timezone

    pid, peer, headers, share_data, as_subject = private_record
    overdue = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    opened = api.post(
        f'/v1/properties/{pid}/ownership-actions',
        headers=headers,
        json={
            'title': 'Assignee evidence follow-up',
            'body': 'Assignee completes with note; not a title change',
            'assignee_subject': peer,
            'due_at': overdue,
            'due_timezone': 'UTC',
        },
    )
    assert opened.status_code == 201, opened.text
    task = opened.json()
    assert task['visible_status'] == 'overdue'
    action_id = task['id']

    # Without property read, assignee cannot see or complete the task.
    as_subject(peer)
    hidden_inbox = api.get('/v1/ownership-actions/inbox', headers=headers, params={'scope': 'assigned'})
    assert hidden_inbox.status_code == 200, hidden_inbox.text
    assert all(item['id'] != action_id for item in hidden_inbox.json()['items'])
    denied = api.post(
        f'/v1/properties/{pid}/ownership-actions/{action_id}/complete',
        headers=headers,
        json={'completion_note': 'No property access yet'},
    )
    assert denied.status_code == 404, denied.text

    as_subject('alice')
    assert api.put(f'/v1/properties/{pid}/access', headers=headers, json=share_data).status_code == 200

    as_subject(peer)
    inbox = api.get('/v1/ownership-actions/inbox', headers=headers, params={'scope': 'assigned', 'status': 'open'})
    assert inbox.status_code == 200, inbox.text
    assert inbox.json()['scope'] == 'assigned'
    assert any(item['id'] == action_id for item in inbox.json()['items'])
    assert next(item for item in inbox.json()['items'] if item['id'] == action_id)['visible_status'] == 'overdue'

    # Non-assignee reader cannot complete.
    stranger = 'stranger-' + str(uuid4())
    with psycopg.connect(DSN) as conn:
        conn.execute("INSERT INTO tenant_memberships VALUES (%s,%s,'viewer')", (A, stranger))
    as_subject('alice')
    assert api.put(
        f'/v1/properties/{pid}/access',
        headers=headers,
        json={**share_data, 'recipient_subject': stranger},
    ).status_code == 200
    as_subject(stranger)
    stranger_denied = api.post(
        f'/v1/properties/{pid}/ownership-actions/{action_id}/complete',
        headers=headers,
        json={'completion_note': 'Stranger must not complete'},
    )
    assert stranger_denied.status_code == 404, stranger_denied.text

    as_subject(peer)
    done = api.post(
        f'/v1/properties/{pid}/ownership-actions/{action_id}/complete',
        headers=headers,
        json={'completion_note': 'Assignee filed completion evidence'},
    )
    assert done.status_code == 200, done.text
    assert done.json()['status'] == 'completed'
    assert done.json()['completion_note'] == 'Assignee filed completion evidence'
    assert done.json()['ownership_changed'] is False

    # Assignees cannot cancel.
    as_subject('alice')
    cancelable = api.post(
        f'/v1/properties/{pid}/ownership-actions',
        headers=headers,
        json={'title': 'Cancel policy task', 'body': 'Only writers cancel', 'assignee_subject': peer},
    )
    assert cancelable.status_code == 201, cancelable.text
    as_subject(peer)
    cancel_denied = api.post(
        f'/v1/properties/{pid}/ownership-actions/{cancelable.json()["id"]}/cancel',
        headers=headers,
    )
    assert cancel_denied.status_code == 404, cancel_denied.text

    as_subject('alice')
    cancelled = api.post(
        f'/v1/properties/{pid}/ownership-actions/{cancelable.json()["id"]}/cancel',
        headers=headers,
    )
    assert cancelled.status_code == 200, cancelled.text

    created_inbox = api.get('/v1/ownership-actions/inbox', headers=headers, params={'scope': 'created'})
    assert created_inbox.status_code == 200, created_inbox.text
    assert any(item['id'] == action_id for item in created_inbox.json()['items'])

    audit = api.get(f'/v1/properties/{pid}/audit', headers=headers)
    assert audit.status_code == 200, audit.text
    event_types = {row['event_type'] for row in audit.json()['items']}
    assert 'ownership_action.opened' in event_types
    assert 'ownership_action.completed' in event_types
    assert 'ownership_action.cancelled' in event_types
    as_subject('alice')


def test_collaboration_invitation_evidence_request_lifecycle(api, private_record):
    """E03 collaboration: invite â†’ accept â†’ evidence request â†’ submit â†’ review â†’ passport â†’ task â†’ audit."""
    from datetime import datetime, timedelta, timezone

    pid, peer, headers, _share_data, as_subject = private_record
    expiry = (datetime.now(timezone.utc) + timedelta(days=3)).isoformat()

    claim = api.post(
        f'/v1/properties/{pid}/claims',
        headers=headers,
        json={'statement': 'Collaboration claim remains unverified'},
    )
    assert claim.status_code == 201, claim.text
    claim_id = claim.json()['id']

    diligence = api.post(
        f'/v1/properties/{pid}/requests',
        headers=headers,
        json={'title': 'Collaboration diligence', 'body': 'Invite peer and request evidence'},
    )
    assert diligence.status_code == 201, diligence.text
    diligence_id = diligence.json()['id']

    invited = api.post(
        f'/v1/properties/{pid}/invitations',
        headers=headers,
        json={
            'invitee_subject': peer,
            'expires_at': expiry,
            'permission_scope': 'write',
            'participant_role': 'diligence_collaborator',
        },
    )
    assert invited.status_code == 201, invited.text
    invitation = invited.json()
    token = invitation['invitation_token']
    invitation_id = invitation['id']
    assert token and invitation['status'] == 'pending'
    assert 'token_hash' not in invitation

    listed = api.get(f'/v1/properties/{pid}/invitations', headers=headers)
    assert listed.status_code == 200, listed.text
    assert listed.json()['items'][0]['invitation_token'] is None

    as_subject(peer)
    mine = api.get('/v1/participant-invitations', headers=headers)
    assert mine.status_code == 200, mine.text
    assert any(item['id'] == invitation_id for item in mine.json()['items'])
    # Scoped access denied before acceptance.
    assert api.get(f'/v1/properties/{pid}', headers=headers).status_code == 404
    accepted = api.post(
        f'/v1/participant-invitations/{invitation_id}/accept',
        headers=headers,
        json={'invitation_token': token},
    )
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()['status'] == 'accepted'
    assert api.get(f'/v1/properties/{pid}', headers=headers).status_code == 200

    as_subject('alice')
    evidence_req = api.post(
        f'/v1/properties/{pid}/evidence-requests',
        headers=headers,
        json={
            'diligence_request_id': diligence_id,
            'category': 'other',
            'description': 'Please attach supporting claim evidence',
            'responsible_subject': peer,
        },
    )
    assert evidence_req.status_code == 201, evidence_req.text
    assert evidence_req.json()['legal_verification_claimed'] is False
    request_id = evidence_req.json()['id']

    as_subject(peer)
    submitted = api.post(
        f'/v1/properties/{pid}/evidence-requests/{request_id}/submit',
        headers=headers,
        json={'claim_id': claim_id, 'note': 'Linked existing claim'},
    )
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()['legal_verification_claimed'] is False
    assert submitted.json()['request_status'] == 'submitted'

    as_subject('alice')
    reviewed = api.post(
        f'/v1/properties/{pid}/evidence-requests/{request_id}/reviews',
        headers=headers,
        json={'findings': 'Workspace review noted; not legal certification', 'review_status': 'noted'},
    )
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()['legal_conclusion'] is False
    history = api.get(f'/v1/properties/{pid}/evidence-requests/{request_id}', headers=headers)
    assert history.status_code == 200, history.text
    assert history.json()['request']['status'] == 'reviewed'
    assert len(history.json()['submissions']) == 1
    assert len(history.json()['reviews']) == 1
    closed = api.post(f'/v1/properties/{pid}/evidence-requests/{request_id}/close', headers=headers)
    assert closed.status_code == 200, closed.text
    assert closed.json()['status'] == 'closed'

    consent = api.post(f'/v1/properties/{pid}/consents', headers=headers, json={'purpose': 'passport_export'})
    assert consent.status_code == 200, consent.text
    passport = api.post(f'/v1/properties/{pid}/passport-versions', headers=headers)
    assert passport.status_code == 201, passport.text
    assert passport.json()['title_verified'] is False
    task = api.post(
        f'/v1/properties/{pid}/ownership-actions',
        headers=headers,
        json={'title': 'Post-collaboration follow-up', 'body': 'Ownership unchanged workspace task'},
    )
    assert task.status_code == 201, task.text
    assert task.json()['ownership_changed'] is False

    audit = api.get(f'/v1/properties/{pid}/audit', headers=headers)
    assert audit.status_code == 200, audit.text
    event_types = {row['event_type'] for row in audit.json()['items']}
    assert 'invitation.created' in event_types
    assert 'invitation.accepted' in event_types
    assert 'evidence_request.opened' in event_types
    assert 'evidence_request.submitted' in event_types
    assert 'evidence_request.reviewed' in event_types
    assert 'evidence_request.closed' in event_types
    assert 'passport.version_recorded' in event_types
    assert 'ownership_action.opened' in event_types


def test_invitation_expired_revoked_and_wrong_token_are_unusable(api, private_record):
    from datetime import datetime, timedelta, timezone

    pid, peer, headers, _share, as_subject = private_record
    expiry = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    created = api.post(
        f'/v1/properties/{pid}/invitations',
        headers=headers,
        json={'invitee_subject': peer, 'expires_at': expiry, 'permission_scope': 'read'},
    )
    assert created.status_code == 201, created.text
    invitation_id = created.json()['id']
    token = created.json()['invitation_token']

    revoked = api.post(f'/v1/properties/{pid}/invitations/{invitation_id}/revoke', headers=headers)
    assert revoked.status_code == 200, revoked.text
    assert revoked.json()['status'] == 'revoked'
    as_subject(peer)
    assert api.post(
        f'/v1/participant-invitations/{invitation_id}/accept',
        headers=headers,
        json={'invitation_token': token},
    ).status_code == 404

    as_subject('alice')
    second = api.post(
        f'/v1/properties/{pid}/invitations',
        headers=headers,
        json={'invitee_subject': peer, 'expires_at': expiry, 'permission_scope': 'read'},
    )
    assert second.status_code == 201, second.text
    as_subject(peer)
    assert api.post(
        f'/v1/participant-invitations/{second.json()["id"]}/accept',
        headers=headers,
        json={'invitation_token': 'definitely-wrong-token-value'},
    ).status_code == 404
    rejected = api.post(
        f'/v1/participant-invitations/{second.json()["id"]}/reject',
        headers=headers,
        json={'invitation_token': second.json()['invitation_token']},
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()['status'] == 'rejected'
    assert api.post(
        f'/v1/participant-invitations/{second.json()["id"]}/accept',
        headers=headers,
        json={'invitation_token': second.json()['invitation_token']},
    ).status_code == 404
    as_subject('alice')


def test_property_candidate_search_correction_requests_and_graph(api, private_record):
    pid, peer, headers, share, as_subject = private_record
    id_url = f'/v1/properties/{pid}/identifiers'
    match_value = 'shared-survey-' + str(uuid4())[:8]
    recorded = api.post(
        id_url,
        headers=headers,
        json={'scheme': 'survey', 'identifier_value': match_value},
    )
    assert recorded.status_code == 200, recorded.text
    assert recorded.json()['jurisdiction_tag'] == 'KA'
    identifier_id = recorded.json()['id']

    other = api.post(
        '/v1/properties',
        headers=headers,
        json={'label': 'Peer candidate', 'jurisdiction': 'KA'},
    )
    assert other.status_code == 201, other.text
    peer_id = other.json()['id']
    assert api.post(
        f'/v1/properties/{peer_id}/identifiers',
        headers=headers,
        json={'scheme': 'survey', 'identifier_value': match_value},
    ).status_code == 200

    generated = api.post('/v1/dedup-candidates/generate', headers=headers)
    assert generated.status_code == 200, generated.text

    search = api.get(
        '/v1/property-candidates',
        headers=headers,
        params={'scheme': 'survey', 'value': match_value, 'jurisdiction': 'KA'},
    )
    assert search.status_code == 200, search.text
    body = search.json()
    assert body['automatic_geo_scope'] == 'blocked_pending_bb06'
    assert body['geographic_scope'] == 'caller_supplied'
    hits = [item for item in body['items'] if item['property_id'] in {pid, peer_id}]
    assert len(hits) >= 2
    assert all(item['title_verified'] is False for item in hits)
    assert all(item['jurisdiction_tag'] == 'KA' for item in hits)
    assert hits[0]['open_dedup_candidate_id']
    assert hits[1]['open_dedup_candidate_id'] == hits[0]['open_dedup_candidate_id']

    first_page = api.get(
        '/v1/property-candidates',
        headers=headers,
        params={'scheme': 'survey', 'value': match_value, 'jurisdiction': 'KA', 'limit': 1},
    )
    assert first_page.status_code == 200, first_page.text
    cursor = first_page.json()['next_cursor']
    assert cursor
    second_page = api.get(
        '/v1/property-candidates',
        headers=headers,
        params={
            'scheme': 'survey', 'value': match_value, 'jurisdiction': 'KA',
            'limit': 1, 'cursor': cursor,
        },
    )
    assert second_page.status_code == 200, second_page.text
    assert second_page.json()['items'][0]['property_id'] != first_page.json()['items'][0]['property_id']

    assert api.get(
        '/v1/property-candidates',
        headers={'X-Tenant-ID': str(B)},
        params={'scheme': 'survey', 'value': match_value, 'jurisdiction': 'KA'},
    ).status_code == 403
    as_subject('bob')
    hidden = api.get(
        '/v1/property-candidates',
        headers={'X-Tenant-ID': str(B)},
        params={'scheme': 'survey', 'value': match_value, 'jurisdiction': 'KA'},
    )
    assert hidden.status_code == 200
    assert hidden.json()['items'] == []
    as_subject('alice')

    writer = 'writer-' + str(uuid4())[:8]
    with psycopg.connect(DSN) as conn:
        conn.execute("INSERT INTO tenant_memberships VALUES (%s,%s,'editor')", (A, writer))
    write_expiry = share['expires_at']
    assert api.put(
        f'/v1/properties/{pid}/writers',
        headers=headers,
        json={'recipient_subject': writer, 'expires_at': write_expiry},
    ).status_code == 200

    req_url = f'/v1/properties/{pid}/correction-requests'
    as_subject(writer)
    requested = api.post(
        req_url,
        headers=headers,
        json={
            'label': 'Renamed by delegate',
            'jurisdiction': 'KA-URB',
            'reason': 'Delegate requested label alignment',
        },
    )
    assert requested.status_code == 201, requested.text
    request_id = requested.json()['id']
    assert requested.json()['status'] == 'requested'

    duplicate = api.post(
        req_url,
        headers=headers,
        json={
            'label': 'Another name',
            'jurisdiction': 'KA',
            'reason': 'Must not open a second request',
        },
    )
    assert duplicate.status_code == 409
    assert duplicate.json()['detail'] == 'Open correction request exists'

    conflicts = api.get(f'/v1/properties/{pid}/evidence-conflicts', headers=headers)
    assert conflicts.status_code == 200
    state_codes = {item['code'] for item in conflicts.json()['evidence_states']}
    assert 'open_correction_request' in state_codes

    graph_before = api.get(f'/v1/properties/{pid}/evidence-graph', headers=headers)
    assert graph_before.status_code == 200
    edges_before = graph_before.json()['edges']
    assert any(
        edge['from_kind'] == 'correction_request'
        and edge['relation'] == 'requests_correction'
        and edge['from_id'] == request_id
        for edge in edges_before
    )

    as_subject('alice')
    assert api.put(f'/v1/properties/{pid}/access', headers=headers, json=share).status_code == 200
    as_subject(peer)
    assert api.post(
        f'/v1/properties/{pid}/correction-requests/{request_id}/decision',
        headers=headers,
        json={'outcome': 'approve', 'reason': 'Viewer must not decide'},
    ).status_code == 404
    assert api.post(
        req_url,
        headers=headers,
        json={'label': 'Blocked', 'jurisdiction': 'KA', 'reason': 'Viewer must not request'},
    ).status_code == 404
    viewer_generate = api.post('/v1/dedup-candidates/generate', headers=headers)
    assert viewer_generate.status_code in (403, 404)

    as_subject('alice')
    approved = api.post(
        f'/v1/properties/{pid}/correction-requests/{request_id}/decision',
        headers=headers,
        json={'outcome': 'approve', 'reason': 'Creator approved delegate request'},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()['status'] == 'approved'
    assert approved.json()['applied_correction_id'] is not None

    property_after = api.get(f'/v1/properties/{pid}', headers=headers)
    assert property_after.json()['label'] == 'Renamed by delegate'
    assert property_after.json()['jurisdiction'] == 'KA-URB'

    retagged = api.post(
        id_url,
        headers=headers,
        json={'scheme': 'survey', 'identifier_value': match_value, 'resolution': 'supersede'},
    )
    assert retagged.status_code == 200, retagged.text
    assert retagged.json()['jurisdiction_tag'] == 'KA-URB'
    assert retagged.json()['id'] != identifier_id
    updated_search = api.get(
        '/v1/property-candidates',
        headers=headers,
        params={'scheme': 'survey', 'value': match_value, 'jurisdiction': 'KA-URB'},
    )
    assert updated_search.status_code == 200, updated_search.text
    [updated_hit] = updated_search.json()['items']
    assert updated_hit['property_id'] == pid
    assert updated_hit['open_dedup_candidate_id'] is None

    graph_after = api.get(f'/v1/properties/{pid}/evidence-graph', headers=headers)
    assert any(
        edge['from_kind'] == 'correction_request'
        and edge['relation'] == 'applies_correction'
        and edge['from_id'] == request_id
        for edge in graph_after.json()['edges']
    )

    reject_pid = api.post(
        '/v1/properties',
        headers=headers,
        json={'label': 'Reject path', 'jurisdiction': 'KA'},
    ).json()['id']
    opened = api.post(
        f'/v1/properties/{reject_pid}/correction-requests',
        headers=headers,
        json={'label': 'Should not land', 'jurisdiction': 'KA', 'reason': 'Creator will reject'},
    )
    assert opened.status_code == 201
    rejected = api.post(
        f'/v1/properties/{reject_pid}/correction-requests/{opened.json()["id"]}/decision',
        headers=headers,
        json={'outcome': 'reject', 'reason': 'Keep current label for now'},
    )
    assert rejected.status_code == 200
    assert rejected.json()['status'] == 'rejected'
    assert rejected.json()['applied_correction_id'] is None
    assert api.get(f'/v1/properties/{reject_pid}', headers=headers).json()['label'] == 'Reject path'

    listed = api.get(req_url, headers=headers)
    assert listed.status_code == 200
    assert any(item['id'] == request_id and item['status'] == 'approved' for item in listed.json()['items'])

    with psycopg.connect(DSN) as conn:
        conn.execute(
            'DELETE FROM tenant_memberships WHERE tenant_id=%s AND subject_id=%s',
            (A, writer),
        )


def test_transaction_case_workspace_lifecycle(api, private_record):
    """E03: case â†’ invite â†’ evidence â†’ comment/review â†’ versioned offer â†’ export."""
    from datetime import datetime, timedelta, timezone

    pid, peer, headers, _share, as_subject = private_record
    expiry = (datetime.now(timezone.utc) + timedelta(days=5)).isoformat()
    offer_valid = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()

    diligence = api.post(
        f'/v1/properties/{pid}/requests',
        headers=headers,
        json={'title': 'Transaction diligence', 'body': 'Case-linked diligence only'},
    )
    assert diligence.status_code == 201, diligence.text
    diligence_id = diligence.json()['id']

    opened = api.post(
        f'/v1/properties/{pid}/transaction-cases',
        headers=headers,
        json={
            'title': 'Resale workspace case',
            'summary': 'Workspace container only; not a binding contract.',
            'diligence_request_id': diligence_id,
        },
    )
    assert opened.status_code == 201, opened.text
    case = opened.json()
    case_id = case['id']
    assert case['legal_binding'] is False
    assert case['title_verified'] is False
    assert case['actor_visibility'] == 'full'

    claim = api.post(
        f'/v1/properties/{pid}/claims',
        headers=headers,
        json={'statement': 'Unverified claim for case evidence'},
    )
    assert claim.status_code == 201, claim.text
    claim_id = claim.json()['id']

    invited = api.post(
        f'/v1/properties/{pid}/transaction-cases/{case_id}/participants',
        headers=headers,
        json={
            'invitee_subject': peer,
            'expires_at': expiry,
            'permission_scope': 'write',
            'participant_role': 'diligence_collaborator',
        },
    )
    assert invited.status_code == 201, invited.text
    invitation_id = invited.json()['invitation_id']
    token = invited.json()['invitation_token']

    as_subject(peer)
    accepted = api.post(
        f'/v1/participant-invitations/{invitation_id}/accept',
        headers=headers,
        json={'invitation_token': token},
    )
    assert accepted.status_code == 200, accepted.text

    as_subject('alice')
    evidence_req = api.post(
        f'/v1/properties/{pid}/evidence-requests',
        headers=headers,
        json={
            'diligence_request_id': diligence_id,
            'category': 'other',
            'description': 'Case-linked evidence item',
            'responsible_subject': peer,
        },
    )
    assert evidence_req.status_code == 201, evidence_req.text
    request_id = evidence_req.json()['id']

    as_subject(peer)
    submitted = api.post(
        f'/v1/properties/{pid}/evidence-requests/{request_id}/submit',
        headers=headers,
        json={'claim_id': claim_id, 'note': 'Case evidence link'},
    )
    assert submitted.status_code == 200, submitted.text

    comment = api.post(
        f'/v1/properties/{pid}/transaction-cases/{case_id}/comments',
        headers=headers,
        json={'body': 'Collaborator thread note; not legal advice.'},
    )
    assert comment.status_code == 201, comment.text

    as_subject('alice')
    reviewed = api.post(
        f'/v1/properties/{pid}/evidence-requests/{request_id}/reviews',
        headers=headers,
        json={'findings': 'Workspace review only', 'review_status': 'noted'},
    )
    assert reviewed.status_code == 200, reviewed.text

    reviewer_invite = api.post(
        f'/v1/properties/{pid}/transaction-cases/{case_id}/participants',
        headers=headers,
        json={
            'invitee_subject': peer,
            'expires_at': expiry,
            'permission_scope': 'read',
            'participant_role': 'professional_reviewer',
        },
    )
    assert reviewer_invite.status_code == 201, reviewer_invite.text
    as_subject(peer)
    reviewer_accepted = api.post(
        f'/v1/participant-invitations/{reviewer_invite.json()["invitation_id"]}/accept',
        headers=headers,
        json={'invitation_token': reviewer_invite.json()['invitation_token']},
    )
    assert reviewer_accepted.status_code == 200, reviewer_accepted.text

    as_subject('alice')
    review_open = api.post(
        f'/v1/properties/{pid}/transaction-cases/{case_id}/reviews',
        headers=headers,
        json={
            'requested_of_subject': peer,
            'review_scope': 'evidence',
            'instructions': 'Professional workspace review; not legal certification.',
        },
    )
    assert review_open.status_code == 201, review_open.text
    review_id = review_open.json()['id']

    as_subject(peer)
    review_done = api.post(
        f'/v1/properties/{pid}/transaction-cases/{case_id}/reviews/{review_id}/complete',
        headers=headers,
        json={'outcome_findings': 'Workspace outcome noted', 'outcome_status': 'noted'},
    )
    assert review_done.status_code == 200, review_done.text
    assert review_done.json()['legal_conclusion'] is False

    as_subject('alice')
    offer_party = api.post(
        f'/v1/properties/{pid}/transaction-cases/{case_id}/participants',
        headers=headers,
        json={
            'invitee_subject': peer,
            'expires_at': expiry,
            'permission_scope': 'read',
            'participant_role': 'offer_party',
        },
    )
    assert offer_party.status_code == 201, offer_party.text
    as_subject(peer)
    api.post(
        f'/v1/participant-invitations/{offer_party.json()["invitation_id"]}/accept',
        headers=headers,
        json={'invitation_token': offer_party.json()['invitation_token']},
    )
    offer = api.post(
        f'/v1/properties/{pid}/transaction-cases/{case_id}/offers',
        headers=headers,
        json={
            'amount_minor': 50_000_000,
            'currency_code': 'INR',
            'valid_until': offer_valid,
            'terms_summary': 'Workspace intent only; counsel-bounded.',
            'expected_version': 0,
        },
    )
    assert offer.status_code == 201, offer.text
    assert offer.json()['offer_effect'] == 'workspace_intent_only'
    assert offer.json()['legal_binding'] is False
    offer_id = offer.json()['id']
    version = offer.json()['version_number']

    as_subject('alice')
    accepted_offer = api.post(
        f'/v1/properties/{pid}/transaction-cases/{case_id}/offers/{offer_id}/accept',
        headers=headers,
        json={'expected_version': version},
    )
    assert accepted_offer.status_code == 200, accepted_offer.text

    consent = api.post(
        f'/v1/properties/{pid}/consents',
        headers=headers,
        json={'purpose': 'case_history_export'},
    )
    assert consent.status_code == 200, consent.text
    exported = api.post(
        f'/v1/properties/{pid}/transaction-cases/{case_id}/case-history-export',
        headers=headers,
    )
    assert exported.status_code == 200, exported.text
    assert exported.json()['legal_binding'] is False
    assert exported.json()['title_verified'] is False
    event_types = {row['event_type'] for row in exported.json()['events']}
    assert 'case.opened' in event_types
    assert 'case_offer.accepted' in event_types
    assert 'case_history.exported' in event_types


def test_transaction_case_offer_conflict_and_participant_removal(api, private_record):
    from datetime import datetime, timedelta, timezone

    pid, peer, headers, _share, as_subject = private_record
    expiry = (datetime.now(timezone.utc) + timedelta(days=4)).isoformat()
    offer_valid = (datetime.now(timezone.utc) + timedelta(days=20)).isoformat()

    case = api.post(
        f'/v1/properties/{pid}/transaction-cases',
        headers=headers,
        json={'title': 'Offer guard case', 'summary': 'Concurrency and revocation checks'},
    )
    assert case.status_code == 201, case.text
    case_id = case.json()['id']

    invite = api.post(
        f'/v1/properties/{pid}/transaction-cases/{case_id}/participants',
        headers=headers,
        json={
            'invitee_subject': peer,
            'expires_at': expiry,
            'permission_scope': 'read',
            'participant_role': 'offer_party',
        },
    )
    assert invite.status_code == 201, invite.text
    part_id = invite.json()['id']
    as_subject(peer)
    api.post(
        f'/v1/participant-invitations/{invite.json()["invitation_id"]}/accept',
        headers=headers,
        json={'invitation_token': invite.json()['invitation_token']},
    )
    first = api.post(
        f'/v1/properties/{pid}/transaction-cases/{case_id}/offers',
        headers=headers,
        json={
            'amount_minor': 1,
            'valid_until': offer_valid,
            'terms_summary': 'v1 intent only',
            'expected_version': 0,
        },
    )
    assert first.status_code == 201, first.text
    stale = api.post(
        f'/v1/properties/{pid}/transaction-cases/{case_id}/offers',
        headers=headers,
        json={
            'amount_minor': 2,
            'valid_until': offer_valid,
            'terms_summary': 'stale version',
            'expected_version': 0,
        },
    )
    assert stale.status_code == 409, stale.text

    as_subject('alice')
    revoked = api.post(
        f'/v1/properties/{pid}/transaction-cases/{case_id}/participants/{part_id}/revoke',
        headers=headers,
    )
    assert revoked.status_code == 200, revoked.text
    assert revoked.json()['status'] == 'revoked'


def test_e05_opted_in_notifications_enqueue_dedupe_cancel_and_privacy(api, private_record, monkeypatch):
    """E05.3 proof: region task -> assign/due -> opted-in reminder -> evidence complete; negatives covered."""
    from datetime import datetime, timedelta, timezone

    _storage(monkeypatch)
    _use_scanner()
    pid, peer, headers, _share, as_subject = private_record
    due_past = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
    due_future = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    due = due_past

    # Peer must explicitly opt in before reminders enqueue.
    as_subject(peer)
    opted = api.put(
        '/v1/notification-preferences',
        headers=headers,
        json={
            'channel': 'in_app',
            'opted_in': True,
            'quiet_start_minute': None,
            'quiet_end_minute': None,
            'timezone': 'Asia/Kolkata',
        },
    )
    assert opted.status_code == 200, opted.text
    assert opted.json()['opted_in'] is True
    assert opted.json()['channel'] == 'in_app'

    as_subject('alice')
    # Unsupported region creates the task but does not enqueue notifications.
    unsupported = api.post(
        '/v1/properties',
        headers=headers,
        json={'label': 'Outside coverage', 'jurisdiction': 'Somewhere Else'},
    )
    assert unsupported.status_code == 201, unsupported.text
    unsupported_task = api.post(
        f'/v1/properties/{unsupported.json()["id"]}/ownership-actions',
        headers=headers,
        json={
            'title': 'Secret mutation papers for ' + peer,
            'body': 'Confidential folio 998877 containing owner phone 9999999999',
            'assignee_subject': peer,
            'due_at': due,
        },
    )
    assert unsupported_task.status_code == 201, unsupported_task.text
    as_subject(peer)
    empty = api.get('/v1/notifications', headers=headers)
    assert empty.status_code == 200, empty.text
    assert empty.json()['items'] == []

    as_subject('alice')
    # Region-supported property (KA) with assignee + due date enqueues assignment + due reminder.
    task = api.post(
        f'/v1/properties/{pid}/ownership-actions',
        headers=headers,
        json={
            'title': 'Secret mutation papers for ' + peer,
            'body': 'Confidential folio 998877 containing owner phone 9999999999',
            'assignee_subject': peer,
            'due_at': due_future,
        },
    )
    assert task.status_code == 201, task.text
    task_id = task.json()['id']
    assert task.json()['ownership_changed'] is False
    assert task.json()['legal_effect'] == 'none'

    # Duplicate enqueue is a no-op (dedupe).
    again = api.post(
        f'/v1/properties/{pid}/ownership-actions',
        headers=headers,
        json={
            'title': 'Other task',
            'body': 'Should not collide with prior dedupe keys',
            'assignee_subject': peer,
            'due_at': due_future,
        },
    )
    assert again.status_code == 201, again.text

    as_subject(peer)
    listed = api.get('/v1/notifications', headers=headers)
    assert listed.status_code == 200, listed.text
    items = listed.json()['items']
    assert len(items) >= 2
    previews = {row['preview_text'] for row in items}
    assert previews <= {
        'OYDP workspace task assignment reminder',
        'OYDP workspace task due reminder',
    }
    blob = listed.text.lower()
    assert 'secret mutation' not in blob
    assert '998877' not in blob
    assert '9999999999' not in blob
    assert 'confidential folio' not in blob
    assert 'private record' not in blob

    target_notes = [row for row in items if row['task_id'] == task_id]
    assert len(target_notes) == 2
    assignment = next(row for row in target_notes if row['event_kind'] == 'assignment')
    due_note = next(row for row in target_notes if row['event_kind'] == 'due_reminder')
    assert assignment['status'] == 'pending'
    assert due_note['status'] == 'pending'

    # Deliver only the assignment reminder (due reminder stays future-scheduled).
    as_subject('alice')
    delivered = api.post(f'/v1/notifications/{assignment["id"]}/process', headers=headers)
    assert delivered.status_code == 200, delivered.text
    assert delivered.json()['status'] == 'delivered'
    # Duplicate processing of a delivered row is a no-op.
    replay = api.post(f'/v1/notifications/{assignment["id"]}/process', headers=headers)
    assert replay.status_code == 200, replay.text
    assert replay.json()['status'] == 'delivered'
    assert replay.json()['attempt_count'] == delivered.json()['attempt_count']

    # Stale/withdrawn rule cancels undelivered due reminder.
    withdrawn = api.post(
        f'/v1/properties/{pid}/ownership-actions/{task_id}/reminder-rules/{due_note["rule_id"]}/withdraw',
        headers=headers,
    )
    assert withdrawn.status_code == 200, withdrawn.text
    assert withdrawn.json()['status'] == 'withdrawn'
    as_subject(peer)
    due_after = api.get('/v1/notifications', headers=headers)
    due_state = next(row for row in due_after.json()['items'] if row['id'] == due_note['id'])
    assert due_state['status'] == 'cancelled'
    assert due_state['cancel_reason'] == 'withdrawn_rule'

    # Attach evidence and complete � workspace records task state only.
    as_subject('alice')
    uploaded = _upload(api, headers, pid, _pdf())
    assert uploaded.status_code == 201, uploaded.text
    document_id = uploaded.json()['id']
    scanned = api.post(f'/v1/properties/{pid}/documents/{document_id}/scan', headers=headers)
    assert scanned.status_code == 200, scanned.text
    completed = api.post(
        f'/v1/properties/{pid}/ownership-actions/{task_id}/complete',
        headers=headers,
        json={
            'completion_note': 'Workspace follow-up done; ownership unchanged',
            'completion_document_id': document_id,
        },
    )
    assert completed.status_code == 200, completed.text
    assert completed.json()['status'] == 'completed'
    assert completed.json()['ownership_changed'] is False
    assert completed.json()['legal_effect'] == 'none'
    assert completed.json()['completion_document_id'] == document_id

    # Cancelled task cancels undelivered notifications.
    cancelable = api.post(
        f'/v1/properties/{pid}/ownership-actions',
        headers=headers,
        json={
            'title': 'Cancelable notified task',
            'body': 'Will cancel before delivery',
            'assignee_subject': peer,
            'due_at': due,
        },
    )
    assert cancelable.status_code == 201, cancelable.text
    cancel_id = cancelable.json()['id']
    as_subject(peer)
    pending_before = [
        row for row in api.get('/v1/notifications', headers=headers).json()['items']
        if row['task_id'] == cancel_id and row['status'] in ('pending', 'deferred')
    ]
    assert pending_before
    as_subject('alice')
    cancelled = api.post(f'/v1/properties/{pid}/ownership-actions/{cancel_id}/cancel', headers=headers)
    assert cancelled.status_code == 200, cancelled.text
    as_subject(peer)
    pending_after = [
        row for row in api.get('/v1/notifications', headers=headers).json()['items']
        if row['task_id'] == cancel_id
    ]
    assert pending_after
    assert all(row['status'] == 'cancelled' and row['cancel_reason'] == 'task_cancelled' for row in pending_after)

    # Opt-out cancels remaining undelivered notifications for that channel.
    as_subject('alice')
    opt_task = api.post(
        f'/v1/properties/{pid}/ownership-actions',
        headers=headers,
        json={
            'title': 'Opt-out task',
            'body': 'Peer will opt out',
            'assignee_subject': peer,
            'due_at': due,
        },
    )
    assert opt_task.status_code == 201, opt_task.text
    as_subject(peer)
    opted_out = api.put(
        '/v1/notification-preferences',
        headers=headers,
        json={'channel': 'in_app', 'opted_in': False, 'timezone': 'Asia/Kolkata'},
    )
    assert opted_out.status_code == 200, opted_out.text
    assert opted_out.json()['opted_in'] is False
    opt_notes = [
        row for row in api.get('/v1/notifications', headers=headers).json()['items']
        if row['task_id'] == opt_task.json()['id']
    ]
    assert opt_notes
    assert all(row['status'] == 'cancelled' and row['cancel_reason'] == 'opt_out' for row in opt_notes)

    # Re-opt-in, enqueue, then revoke assignee membership ? membership_revoked cancellation.
    as_subject(peer)
    assert api.put(
        '/v1/notification-preferences',
        headers=headers,
        json={'channel': 'in_app', 'opted_in': True, 'timezone': 'Asia/Kolkata'},
    ).status_code == 200
    as_subject('alice')
    revoke_task = api.post(
        f'/v1/properties/{pid}/ownership-actions',
        headers=headers,
        json={
            'title': 'Revocation task',
            'body': 'Assignee membership will be revoked',
            'assignee_subject': peer,
            'due_at': due,
        },
    )
    assert revoke_task.status_code == 201, revoke_task.text
    revoked = api.post(
        '/v1/tenant/membership-revocations',
        headers=headers,
        json={'subject_id': peer},
    )
    assert revoked.status_code == 200, revoked.text
    with psycopg.connect(DSN) as conn:
        rows = conn.execute(
            """SELECT status, cancel_reason FROM ownership_action_notifications
               WHERE task_id = %s::uuid ORDER BY event_kind""",
            (revoke_task.json()['id'],),
        ).fetchall()
    assert rows
    assert all(row[0] == 'cancelled' and row[1] == 'membership_revoked' for row in rows)

    # Quiet period defers delivery instead of sending during the quiet window.
    quiet_peer = 'quiet-' + str(uuid4())
    with psycopg.connect(DSN) as conn:
        conn.execute("INSERT INTO tenant_memberships VALUES (%s,%s,'viewer')", (A, quiet_peer))
    as_subject(quiet_peer)
    # 0..1439 always covers "now" when start=0 end=1439? start != end required.
    # Use a full-day quiet window via overnight wrap: start=local_minute, end=local_minute (invalid).
    # Instead set start=0, end=1439 which covers almost the whole day.
    assert api.put(
        '/v1/notification-preferences',
        headers=headers,
        json={
            'channel': 'in_app',
            'opted_in': True,
            'quiet_start_minute': 0,
            'quiet_end_minute': 1439,
            'timezone': 'UTC',
        },
    ).status_code == 200
    as_subject('alice')
    quiet_task = api.post(
        f'/v1/properties/{pid}/ownership-actions',
        headers=headers,
        json={
            'title': 'Quiet period task',
            'body': 'Should defer under quiet hours',
            'assignee_subject': quiet_peer,
            'due_at': due,
        },
    )
    assert quiet_task.status_code == 201, quiet_task.text
    processed_quiet = api.post('/v1/notifications/process', headers=headers, params={'limit': 50})
    assert processed_quiet.status_code == 200, processed_quiet.text
    as_subject(quiet_peer)
    quiet_notes = [
        row for row in api.get('/v1/notifications', headers=headers).json()['items']
        if row['task_id'] == quiet_task.json()['id']
    ]
    assert quiet_notes
    assert any(row['status'] == 'deferred' for row in quiet_notes)
    assert all(row['status'] != 'delivered' for row in quiet_notes)

    # A deferral is not a transport attempt or a retryable failure.
    as_subject('alice')
    deferred = next(row for row in quiet_notes if row['status'] == 'deferred')
    assert deferred['attempt_count'] == 0
    assert deferred['last_attempt_at'] is None
    retried = api.post(f'/v1/notifications/{deferred["id"]}/retry', headers=headers)
    assert retried.status_code == 404, retried.text


def test_email_worker_acknowledges_sink_and_preserves_due_time(api, private_record, tmp_path):
    import json
    from datetime import datetime, timedelta, timezone

    from scripts.deliver_notifications import deliver

    _, _, headers, _, as_subject = private_record
    recipient = 'recipient-' + 'r' * 245
    creator = 'worker-test-creator-' + str(uuid4())
    with psycopg.connect(DSN) as conn:
        conn.execute(
            "INSERT INTO tenant_memberships VALUES (%s,%s,'editor'),(%s,%s,'viewer')",
            (A, creator, A, recipient),
        )
    as_subject(recipient)
    for channel in ('in_app', 'email'):
        response = api.put('/v1/notification-preferences', headers=headers, json={'channel': channel, 'opted_in': True})
        assert response.status_code == 200, response.text

    as_subject(creator)
    prop = api.post('/v1/properties', headers=headers, json={'label': 'Worker private property', 'jurisdiction': 'Hassan'})
    assert prop.status_code == 201, prop.text
    due_at = datetime.now(timezone.utc) + timedelta(days=4)
    task = api.post(f"/v1/properties/{prop.json()['id']}/ownership-actions", headers=headers, json={
        'title': 'Private worker task title',
        'body': 'Private worker task body',
        'assignee_subject': recipient,
        'due_at': due_at.isoformat(),
    })
    assert task.status_code == 201, task.text

    as_subject(recipient)
    inbox = api.get('/v1/notifications', headers=headers).json()['items']
    assignment = next(row for row in inbox if row['channel'] == 'email' and row['event_kind'] == 'assignment')
    due_note = next(row for row in inbox if row['channel'] == 'email' and row['event_kind'] == 'due_reminder')
    assignment_path = f"/v1/notifications/{assignment['id']}"
    batch = api.post('/v1/notifications/process', headers=headers)
    assert batch.status_code == 200, batch.text
    before = api.post(assignment_path + '/process', headers=headers)
    assert before.status_code == 200, before.text
    assert before.json()['status'] == 'pending'
    assert before.json()['attempt_count'] == 0
    assert api.post(f"/v1/notifications/{due_note['id']}/retry", headers=headers).status_code == 404

    with pytest.raises(OSError):
        deliver(DSN, tmp_path / 'missing' / 'sink.jsonl', tenant_id=A)
    retried = api.post(assignment_path + '/retry', headers=headers)
    assert retried.status_code == 200, retried.text
    assert retried.json()['attempt_count'] == 1
    with psycopg.connect(DSN) as conn:
        assert conn.execute(
            'SELECT scheduled_for FROM ownership_action_notifications WHERE id = %s', (due_note['id'],),
        ).fetchone()[0] == due_at
        conn.execute(
            'UPDATE ownership_action_notifications SET scheduled_for = clock_timestamp() WHERE id = %s',
            (assignment['id'],),
        )

    sink = tmp_path / 'sink.jsonl'
    assert deliver(DSN, sink, tenant_id=A) == 1
    assert deliver(DSN, sink, tenant_id=A) == 0
    delivered = json.loads(sink.read_text(encoding='utf-8'))
    assert delivered['notification_id'] == assignment['id']
    assert delivered['preview_text'] == 'OYDP workspace task assignment reminder'
    assert 'Private worker task' not in sink.read_text(encoding='utf-8')
    status = api.post(assignment_path + '/process', headers=headers).json()
    assert status['status'] == 'delivered'
    assert status['attempt_count'] == 2


def test_academy_five_introductory_tracks_seed_release_withdraw_and_tenant_isolation(api, private_record):
    """E06.1: five starter tracks, source lessons, synthetic exercises, withdraw workflow."""
    _pid, peer, headers, _share, as_subject = private_record
    empty = api.get('/v1/academy/editorial/tracks', headers=headers)
    assert empty.status_code == 200, empty.text
    assert empty.json()['items'] == []
    assert empty.json()['accreditation_claimed'] is False

    seeded = api.post('/v1/academy/editorial/seed', headers=headers)
    assert seeded.status_code == 200, seeded.text
    body = seeded.json()
    assert body['seeded'] is True
    assert body['track_count'] == 5
    assert body['lesson_count'] == 6
    assert body['exercise_count'] == 5
    assert body['accreditation_claimed'] is False
    assert body['professional_license_implied'] is False
    assert 'not accredited' in body['notice'].lower()

    again = api.post('/v1/academy/editorial/seed', headers=headers)
    assert again.status_code == 200, again.text
    assert again.json()['seeded'] is False

    listed = api.get('/v1/academy/editorial/tracks', headers=headers)
    assert listed.status_code == 200, listed.text
    tracks = listed.json()['items']
    assert {t['slug'] for t in tracks} == {'buyer', 'seller', 'owner', 'developer', 'investor'}
    assert all(t['status'] == 'released' for t in tracks)
    assert all(t['locale'] == 'en-IN' for t in tracks)
    assert all(t['reviewer_subject'] == 'oydp-curriculum-reviewer-v1' for t in tracks)
    assert all(t['accreditation_claimed'] is False for t in tracks)
    assert all(len(t['learning_outcomes']) >= 1 for t in tracks)

    buyer = next(t for t in tracks if t['slug'] == 'buyer')
    detail = api.get(f'/v1/academy/editorial/tracks/{buyer["id"]}', headers=headers)
    assert detail.status_code == 200, detail.text
    payload = detail.json()
    assert payload['accreditation_claimed'] is False
    assert len(payload['lessons']) >= 2
    assert all(lesson['source_refs'] for lesson in payload['lessons'])
    assert all(lesson['status'] == 'released' for lesson in payload['lessons'])
    assert len(payload['exercises']) >= 1
    exercise = payload['exercises'][0]
    assert exercise['is_synthetic'] is True
    assert exercise['real_property_id'] is None
    assert exercise['synthetic_property_label'].startswith('[SYNTHETIC]')

    draft = api.post(
        '/v1/academy/editorial/lessons',
        headers=headers,
        json={
            'track_id': buyer['id'],
            'lesson_slug': 'evidence-vs-title',
            'title': 'Evidence is not title (revision)',
            'body': 'Revised lesson still cites statute and land-record descriptions without claiming title.',
            'source_refs': ['S10', 'S03'],
            'source_notes': 'S10 RERA Act 2016; S03 Bhoomi description only.',
            'locale': 'en-IN',
            'sort_order': 1,
            'accessibility_summary': 'Revised buyer lesson with source references',
        },
    )
    assert draft.status_code == 201, draft.text
    assert draft.json()['status'] == 'draft'
    assert draft.json()['version_number'] == 2
    lesson_id = draft.json()['id']
    submitted = api.post(f'/v1/academy/editorial/lessons/{lesson_id}/submit', headers=headers)
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()['status'] == 'in_review'
    reviewed = api.post(
        f'/v1/academy/editorial/lessons/{lesson_id}/review',
        headers=headers,
        json={'decision': 'approved'},
    )
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()['reviewer_subject'] == 'alice'
    released = api.post(f'/v1/academy/editorial/lessons/{lesson_id}/release', headers=headers)
    assert released.status_code == 200, released.text
    assert released.json()['status'] == 'released'

    withdrawn = api.post(
        f'/v1/academy/editorial/tracks/{buyer["id"]}/withdraw',
        headers=headers,
        json={'reason': 'Curriculum correction for synthetic buyer track'},
    )
    assert withdrawn.status_code == 200, withdrawn.text
    assert withdrawn.json()['status'] == 'withdrawn'
    assert withdrawn.json()['withdrawal_reason'] == 'Curriculum correction for synthetic buyer track'

    as_subject(peer)
    viewer_list = api.get('/v1/academy/editorial/tracks', headers=headers)
    assert viewer_list.status_code == 200, viewer_list.text
    viewer_slugs = {track['slug'] for track in viewer_list.json()['items']}
    assert 'buyer' not in viewer_slugs
    assert {'seller', 'owner', 'developer', 'investor'} <= viewer_slugs
    assert api.get(f'/v1/academy/editorial/tracks/{buyer["id"]}', headers=headers).status_code == 404
    assert api.post('/v1/academy/editorial/seed', headers=headers).status_code == 404

    as_subject('bob')
    cross = api.get(f'/v1/academy/editorial/tracks/{buyer["id"]}', headers={'X-Tenant-ID': str(B)})
    assert cross.status_code == 404
    assert api.post('/v1/academy/editorial/seed', headers={'X-Tenant-ID': str(B)}).status_code == 404
    as_subject('alice')
