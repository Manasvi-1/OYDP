"""E06.3 academy progress and course-completion certificates against disposable PostgreSQL."""
import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import psycopg
import pytest
from fastapi import HTTPException
from psycopg.conninfo import make_conninfo

from scripts.migrate import migrate, provision_runtime

DSN = os.getenv('TEST_DATABASE_URL')
pytestmark = pytest.mark.skipif(not DSN, reason='TEST_DATABASE_URL is required for real PostgreSQL tests')
PASSWORD = 'synthetic-test-only-password-32-chars'


@pytest.fixture(scope='module', autouse=True)
def database():
    migrate(DSN)
    provision_runtime(DSN, PASSWORD)


@pytest.fixture
def api(monkeypatch):
    from fastapi.testclient import TestClient
    from app.auth import require_mfa, verified_subject
    from app.main import app, access_token_iat

    monkeypatch.setenv('DATABASE_URL', make_conninfo(DSN, user='oydp_app', password=PASSWORD))
    monkeypatch.setenv('OYDP_OIDC_DEV_HTTP', '1')
    monkeypatch.setenv('OYDP_ACADEMY_CERT_MAC_KEY', 'synthetic-academy-cert-mac-key')
    app.dependency_overrides[verified_subject] = lambda: 'academy-alice'
    app.dependency_overrides[access_token_iat] = lambda: 2**31 - 1
    app.dependency_overrides[require_mfa] = lambda: True
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def _finish_track(api, headers):
    from app.academy import TRACK_ID, lesson_ids

    for lesson_id in lesson_ids():
        assert api.post(
            f'/v1/academy/tracks/{TRACK_ID}/lessons/{lesson_id}/complete',
            headers=headers,
        ).status_code == 200
    assert api.post(
        f'/v1/academy/tracks/{TRACK_ID}/exercise/attempts',
        headers=headers,
        json={
            'response_text': (
                'A passport is a consented evidence snapshot and is not a title certificate.'
            )
        },
    ).status_code == 200
    assert api.post(
        f'/v1/academy/tracks/{TRACK_ID}/quiz/attempts',
        headers=headers,
        json={'answers': _correct_answers()},
    ).status_code == 200
    completion = api.post(f'/v1/academy/tracks/{TRACK_ID}/completion', headers=headers)
    assert completion.status_code == 200, completion.text
    return completion.json()


def _correct_answers():
    from app.academy import QUIZ

    return [{'question_id': q['id'], 'choice_id': q['correct_choice_id']} for q in QUIZ]


def _wrong_answers():
    from app.academy import QUIZ

    answers = []
    for question in QUIZ:
        wrong = next(c['id'] for c in question['choices'] if c['id'] != question['correct_choice_id'])
        answers.append({'question_id': question['id'], 'choice_id': wrong})
    return answers


def test_lesson_progress_quiz_feedback_resume_and_exercise(api):
    from app.academy import CURRICULUM_VERSION, MAX_QUIZ_ATTEMPTS, TRACK_ID, lesson_ids
    from app.auth import verified_subject
    from app.main import app

    tenant = uuid4()
    with psycopg.connect(DSN) as conn:
        conn.execute(
            "INSERT INTO tenant_memberships VALUES (%s,'academy-alice','owner'),(%s,'academy-bob','viewer')",
            (tenant, tenant),
        )
    headers = {'X-Tenant-ID': str(tenant)}

    tracks = api.get('/v1/academy/tracks', headers=headers)
    assert tracks.status_code == 200, tracks.text
    published = [item for item in tracks.json()['items'] if item['id'] == TRACK_ID]
    assert len(published) == 1
    assert published[0]['curriculum_version'] == CURRICULUM_VERSION

    progress = api.get(f'/v1/academy/tracks/{TRACK_ID}/progress', headers=headers)
    assert progress.status_code == 200
    assert progress.json()['next_step'] == 'resume_lesson'
    assert progress.json()['next_lesson_id'] == lesson_ids()[0]

    for lesson_id in lesson_ids():
        done = api.post(
            f'/v1/academy/tracks/{TRACK_ID}/lessons/{lesson_id}/complete',
            headers=headers,
        )
        assert done.status_code == 200, done.text
        assert done.json()['lesson_id'] == lesson_id
        assert done.json()['curriculum_version'] == CURRICULUM_VERSION

    progress = api.get(f'/v1/academy/tracks/{TRACK_ID}/progress', headers=headers)
    assert progress.json()['lessons_complete'] is True
    assert progress.json()['next_step'] == 'complete_exercise'

    exercise = api.get(f'/v1/academy/tracks/{TRACK_ID}/exercise', headers=headers)
    assert exercise.status_code == 200
    assert exercise.json()['touches_properties_table'] is False
    assert 'required_phrases' not in exercise.json()

    failed_exercise = api.post(
        f'/v1/academy/tracks/{TRACK_ID}/exercise/attempts',
        headers=headers,
        json={'response_text': 'The buyer now owns this apartment forever.'},
    )
    assert failed_exercise.status_code == 200
    assert failed_exercise.json()['passed'] is False

    passed_exercise = api.post(
        f'/v1/academy/tracks/{TRACK_ID}/exercise/attempts',
        headers=headers,
        json={
            'response_text': (
                'A passport is a consented evidence snapshot and is not a title certificate.'
            )
        },
    )
    assert passed_exercise.status_code == 200, passed_exercise.text
    assert passed_exercise.json()['passed'] is True

    rejected_pass_flag = api.post(
        f'/v1/academy/tracks/{TRACK_ID}/quiz/attempts',
        headers=headers,
        json={'answers': _correct_answers(), 'passed': True},
    )
    assert rejected_pass_flag.status_code == 422

    failed_quiz = api.post(
        f'/v1/academy/tracks/{TRACK_ID}/quiz/attempts',
        headers=headers,
        json={'answers': _wrong_answers()},
    )
    assert failed_quiz.status_code == 200, failed_quiz.text
    body = failed_quiz.json()
    assert body['passed'] is False
    assert body['score'] == 0
    assert len(body['feedback']) == 5
    assert all(item['correct'] is False for item in body['feedback'])
    assert body['quiz_attempts_remaining'] == MAX_QUIZ_ATTEMPTS - 1

    progress = api.get(f'/v1/academy/tracks/{TRACK_ID}/progress', headers=headers)
    assert progress.json()['next_step'] == 'take_quiz'
    assert progress.json()['can_retry_quiz'] is True

    passed_quiz = api.post(
        f'/v1/academy/tracks/{TRACK_ID}/quiz/attempts',
        headers=headers,
        json={'answers': _correct_answers()},
    )
    assert passed_quiz.status_code == 200, passed_quiz.text
    assert passed_quiz.json()['passed'] is True

    completion = api.post(f'/v1/academy/tracks/{TRACK_ID}/completion', headers=headers)
    assert completion.status_code == 200, completion.text
    assert completion.json()['accredited'] is False
    assert 'Not a government' in completion.json()['notice']

    certificate = api.post(f'/v1/academy/tracks/{TRACK_ID}/certificates', headers=headers)
    assert certificate.status_code == 201, certificate.text
    body = certificate.json()
    assert body['accreditation_claimed'] is False
    assert body['professional_license_implied'] is False
    assert 'course-completion certificate only' in body['notice']
    assert body['curriculum_version']
    code = body['certificate_code']

    verified = api.get(f'/v1/academy/certificates/verify/{code}')
    assert verified.status_code == 200, verified.text
    assert verified.json()['integrity_valid'] is True
    assert verified.json()['track_id'] == TRACK_ID
    assert 'subject_id' not in verified.json()

    # IDOR: peer cannot read alice progress/certificates — progress is self-scoped.
    app.dependency_overrides[verified_subject] = lambda: 'academy-bob'
    peer_progress = api.get(f'/v1/academy/tracks/{TRACK_ID}/progress', headers=headers)
    assert peer_progress.status_code == 200
    assert peer_progress.json()['completed_lesson_ids'] == []
    assert peer_progress.json()['completion_issued'] is False
    assert peer_progress.json()['certificate_issued'] is False
    peer_completion = api.get(f'/v1/academy/tracks/{TRACK_ID}/completion', headers=headers)
    assert peer_completion.status_code == 404
    peer_certs = api.get(f'/v1/academy/tracks/{TRACK_ID}/certificates', headers=headers)
    assert peer_certs.status_code == 200
    assert peer_certs.json()['items'] == []
    assert api.get(f'/v1/academy/certificates/{body["id"]}', headers=headers).status_code == 404


def test_quiz_attempt_cap_and_mfa_gate(api):
    from app.academy import MAX_QUIZ_ATTEMPTS, TRACK_ID, lesson_ids
    from app.auth import require_mfa
    from app.main import app

    tenant = uuid4()
    with psycopg.connect(DSN) as conn:
        conn.execute("INSERT INTO tenant_memberships VALUES (%s,'academy-alice','owner')", (tenant,))
    headers = {'X-Tenant-ID': str(tenant)}
    for lesson_id in lesson_ids():
        assert api.post(
            f'/v1/academy/tracks/{TRACK_ID}/lessons/{lesson_id}/complete',
            headers=headers,
        ).status_code == 200
    assert api.post(
        f'/v1/academy/tracks/{TRACK_ID}/exercise/attempts',
        headers=headers,
        json={
            'response_text': (
                'A passport is a consented evidence snapshot and is not a title certificate.'
            )
        },
    ).status_code == 200

    for _ in range(MAX_QUIZ_ATTEMPTS - 1):
        attempt = api.post(
            f'/v1/academy/tracks/{TRACK_ID}/quiz/attempts',
            headers=headers,
            json={'answers': _wrong_answers()},
        )
        assert attempt.status_code == 200, attempt.text

    def submit_final_attempt():
        return api.post(
            f'/v1/academy/tracks/{TRACK_ID}/quiz/attempts',
            headers=headers,
            json={'answers': _correct_answers()},
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        attempts = list(pool.map(lambda _: submit_final_attempt(), range(2)))
    assert sorted(attempt.status_code for attempt in attempts) == [200, 429]

    app.dependency_overrides[require_mfa] = lambda: (_ for _ in ()).throw(
        HTTPException(403, 'MFA access token required')
    )
    assert api.post(
        f'/v1/academy/tracks/{TRACK_ID}/lessons/{lesson_ids()[0]}/complete',
        headers=headers,
    ).status_code == 403


def test_academy_helpers_do_not_query_properties(api):
    from app.academy import TRACK_ID

    tenant = uuid4()
    with psycopg.connect(DSN) as conn:
        conn.execute("INSERT INTO tenant_memberships VALUES (%s,'academy-alice','owner')", (tenant,))
        before = conn.execute('SELECT count(*) FROM properties').fetchone()[0]
    headers = {'X-Tenant-ID': str(tenant)}
    assert api.get(f'/v1/academy/tracks/{TRACK_ID}/exercise', headers=headers).status_code == 200
    assert api.post(
        f'/v1/academy/tracks/{TRACK_ID}/exercise/attempts',
        headers=headers,
        json={
            'response_text': (
                'A passport is a consented evidence snapshot and is not a title certificate.'
            )
        },
    ).status_code == 200
    with psycopg.connect(DSN) as conn:
        after = conn.execute('SELECT count(*) FROM properties').fetchone()[0]
    assert after == before


def test_unsupported_locale_withdrawn_version_prereq_and_tamper(api):
    from app.academy import TRACK_ID, WITHDRAWN_CURRICULUM_VERSION, lesson_ids
    from app.main import app
    from app.auth import verified_subject

    tenant = uuid4()
    outsider = uuid4()
    with psycopg.connect(DSN) as conn:
        conn.execute("INSERT INTO tenant_memberships VALUES (%s,'academy-alice','owner')", (tenant,))
        conn.execute("INSERT INTO tenant_memberships VALUES (%s,'academy-outsider','owner')", (outsider,))
    headers = {'X-Tenant-ID': str(tenant)}

    unsupported = api.get('/v1/academy/tracks', headers=headers, params={'locale': 'fr-FR'})
    assert unsupported.status_code == 422
    assert unsupported.json()['detail'] == 'Unsupported academy locale'

    withdrawn = api.get(f'/v1/academy/curriculum/{WITHDRAWN_CURRICULUM_VERSION}', headers=headers)
    assert withdrawn.status_code == 200
    assert withdrawn.json()['status'] == 'withdrawn'
    blocked = api.post(
        f'/v1/academy/tracks/{TRACK_ID}/lessons/{lesson_ids()[0]}/complete',
        headers=headers,
        json={'curriculum_version': WITHDRAWN_CURRICULUM_VERSION},
    )
    assert blocked.status_code == 422
    assert blocked.json()['detail'] == 'Curriculum version withdrawn'

    early_cert = api.post(f'/v1/academy/tracks/{TRACK_ID}/certificates', headers=headers)
    assert early_cert.status_code == 409
    assert early_cert.json()['detail'] == 'Academy prerequisites incomplete'

    _finish_track(api, headers)
    issued = api.post(f'/v1/academy/tracks/{TRACK_ID}/certificates', headers=headers)
    assert issued.status_code == 201, issued.text
    cert = issued.json()

    reissued = api.post(
        f'/v1/academy/certificates/{cert["id"]}/reissue',
        headers=headers,
        json={'reason': 'Correct display spelling on the certificate'},
    )
    assert reissued.status_code == 201, reissued.text
    assert reissued.json()['certificate_code'] != cert['certificate_code']
    old_verify = api.get(f'/v1/academy/certificates/verify/{cert["certificate_code"]}')
    assert old_verify.status_code == 200
    assert old_verify.json()['status'] == 'superseded'
    new_verify = api.get(f'/v1/academy/certificates/verify/{reissued.json()["certificate_code"]}')
    assert new_verify.status_code == 200
    assert new_verify.json()['status'] == 'active'
    assert new_verify.json()['integrity_valid'] is True

    # Trigger refuses integrity_mac rewrites; privileged disable is only for the tamper proof.
    with psycopg.connect(DSN) as conn:
        with pytest.raises(psycopg.Error, match='transition-only'):
            conn.execute(
                "UPDATE academy_certificates SET integrity_mac = decode(repeat('ab', 32), 'hex') WHERE id=%s",
                (reissued.json()['id'],),
            )
    with psycopg.connect(DSN) as conn:
        conn.execute('ALTER TABLE academy_certificates DISABLE TRIGGER academy_certificates_safe_update')
        conn.execute(
            "UPDATE academy_certificates SET integrity_mac = decode(repeat('cd', 32), 'hex') WHERE id=%s",
            (reissued.json()['id'],),
        )
        conn.execute('ALTER TABLE academy_certificates ENABLE TRIGGER academy_certificates_safe_update')
    tampered = api.get(f'/v1/academy/certificates/verify/{reissued.json()["certificate_code"]}')
    assert tampered.status_code == 200
    assert tampered.json()['integrity_valid'] is False

    # Cross-tenant certificate read denied.
    app.dependency_overrides[verified_subject] = lambda: 'academy-outsider'
    cross = api.get(
        f'/v1/academy/certificates/{reissued.json()["id"]}',
        headers={'X-Tenant-ID': str(outsider)},
    )
    assert cross.status_code == 404
    # Runtime role cannot rewrite certificate rows directly.
    from psycopg.conninfo import make_conninfo as _make

    with psycopg.connect(_make(DSN, user='oydp_app', password=PASSWORD)) as runtime:
        runtime.execute("SELECT set_config('app.tenant_id', %s, true)", (str(tenant),))
        runtime.execute("SELECT set_config('app.subject_id', 'academy-alice', true)")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            runtime.execute(
                "UPDATE academy_certificates SET status='revoked' WHERE id=%s",
                (reissued.json()['id'],),
            )


def test_issuance_reissue_and_membership_revocation(api):
    from app.academy import TRACK_ID
    from app.auth import verified_subject
    from app.main import app

    tenant = uuid4()
    with psycopg.connect(DSN) as conn:
        conn.execute(
            "INSERT INTO tenant_memberships VALUES (%s,'academy-alice','viewer'),(%s,'academy-owner','owner')",
            (tenant, tenant),
        )
    headers = {'X-Tenant-ID': str(tenant)}
    _finish_track(api, headers)

    issue_path = f'/v1/academy/tracks/{TRACK_ID}/certificates'
    with ThreadPoolExecutor(max_workers=2) as pool:
        issued = list(pool.map(lambda _: api.post(issue_path, headers=headers), range(2)))
    assert sorted(result.status_code for result in issued) == [201, 409]
    certificate = next(result.json() for result in issued if result.status_code == 201)

    reissue_path = f"/v1/academy/certificates/{certificate['id']}/reissue"
    with ThreadPoolExecutor(max_workers=2) as pool:
        replacements = list(pool.map(
            lambda _: api.post(reissue_path, headers=headers, json={'reason': 'Replace learner copy'}),
            range(2),
        ))
    assert sorted(result.status_code for result in replacements) == [201, 404]
    with psycopg.connect(DSN) as conn:
        assert conn.execute(
            "SELECT count(*) FROM academy_certificates WHERE tenant_id = %s AND status = 'active'",
            (tenant,),
        ).fetchone()[0] == 1

    app.dependency_overrides[verified_subject] = lambda: 'academy-owner'
    revoked = api.post('/v1/tenant/membership-revocations', headers=headers, json={'subject_id': 'academy-alice'})
    assert revoked.status_code == 200, revoked.text
    app.dependency_overrides[verified_subject] = lambda: 'academy-alice'
    assert api.get(f'/v1/academy/tracks/{TRACK_ID}/progress', headers=headers).status_code == 403
    with psycopg.connect(DSN) as conn:
        assert conn.execute(
            'SELECT count(*) FROM academy_completions WHERE tenant_id = %s',
            (tenant,),
        ).fetchone()[0] == 1
