"""HTTP routes for E06 Academy progress, assessment, and course-completion certificates."""
from __future__ import annotations

import os
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from psycopg.rows import dict_row
from pydantic import BaseModel, ConfigDict, Field

from app.academy import (
    ACADEMY_NOTICE,
    CERTIFICATE_NOTICE,
    COMPLETION_NOTICE,
    CURRICULUM_VERSION,
    DEFAULT_LOCALE,
    MAX_QUIZ_ATTEMPTS,
    PASS_MARK,
    TRACK_ID,
    WITHDRAWN_CURRICULUM_VERSION,
    build_resume,
    certificate_integrity_mac,
    certificate_integrity_valid,
    get_lesson,
    lesson_ids,
    list_tracks,
    new_certificate_code,
    public_lessons,
    public_quiz,
    require_active_curriculum,
    require_published_track,
    require_supported_locale,
    score_exercise_response,
    score_quiz,
    synthetic_exercise,
)
from app.rate_limit import enforce_rate_limit


class QuizAnswer(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    question_id: str = Field(min_length=1, max_length=64)
    choice_id: str = Field(min_length=1, max_length=16)


class QuizSubmit(BaseModel):
    model_config = ConfigDict(extra='forbid')
    answers: list[QuizAnswer] = Field(min_length=1, max_length=50)
    # Reject client-supplied pass claims; scoring is server-side only.
    passed: bool | None = None


class ExerciseSubmit(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    response_text: str = Field(min_length=1, max_length=4000)
    passed: bool | None = None


class CertificateReissueRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    reason: str = Field(min_length=1, max_length=500)


class ProgressAgainstVersion(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    curriculum_version: str | None = Field(default=None, min_length=1, max_length=64)


def _tenant_id(conn) -> UUID:
    return UUID(conn.execute("SELECT current_setting('app.tenant_id') AS tenant").fetchone()['tenant'])


def _subject(conn) -> str:
    return conn.execute("SELECT current_setting('app.subject_id') AS subject").fetchone()['subject']


def _reject_client_pass_flag(passed: bool | None) -> None:
    if passed is not None:
        raise HTTPException(422, 'Client pass flags are not accepted')


def _locale_or_422(locale: str | None) -> str:
    try:
        return require_supported_locale(locale)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


def _curriculum_or_422(version: str | None) -> str:
    chosen = version or CURRICULUM_VERSION
    try:
        return require_active_curriculum(chosen)
    except KeyError:
        raise HTTPException(404, 'Not found') from None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


@contextmanager
def _runtime_db():
    dsn = os.environ.get('DATABASE_URL')
    if not dsn:
        raise HTTPException(503, 'Database not configured')
    try:
        with psycopg.connect(dsn, row_factory=dict_row, connect_timeout=5) as conn:
            with conn.transaction():
                role = conn.execute(
                    "SELECT current_user AS name, rolsuper, rolbypassrls FROM pg_roles WHERE rolname=current_user"
                ).fetchone()
                if role['name'] != 'oydp_app' or role['rolsuper'] or role['rolbypassrls']:
                    raise HTTPException(503, 'Unsafe database runtime role')
                conn.execute("SELECT set_config('statement_timeout', '5000', true)")
                yield conn
    except psycopg.Error:
        raise HTTPException(503, 'Database operation unavailable') from None


def register_academy_routes(
    app: FastAPI,
    *,
    authorized_db,
    require_mfa,
    call_trusted,
    tenant_placeholder: str,
):
    _TENANT = tenant_placeholder

    def present_lesson_progress(row) -> dict[str, Any]:
        return {
            'id': row['id'],
            'tenant_id': row['tenant_id'],
            'subject_id': row['subject_id'],
            'track_id': row['track_id'],
            'lesson_id': row['lesson_id'],
            'curriculum_version': row['curriculum_version'],
            'completed_at': row['completed_at'],
            'notice': ACADEMY_NOTICE,
        }

    def present_quiz_attempt(row, feedback=None) -> dict[str, Any]:
        payload = {
            'id': row['id'],
            'tenant_id': row['tenant_id'],
            'subject_id': row['subject_id'],
            'track_id': row['track_id'],
            'curriculum_version': row['curriculum_version'],
            'submitted_at': row['submitted_at'],
            'score': row['score'],
            'pass_mark': row['pass_mark'],
            'passed': row['passed'],
            'choice_ids': list(row['choice_ids'] or []),
            'max_attempts': MAX_QUIZ_ATTEMPTS,
            'notice': ACADEMY_NOTICE,
        }
        if feedback is not None:
            payload['feedback'] = feedback
        return payload

    def present_exercise_attempt(row, feedback: str) -> dict[str, Any]:
        return {
            'id': row['id'],
            'tenant_id': row['tenant_id'],
            'subject_id': row['subject_id'],
            'track_id': row['track_id'],
            'curriculum_version': row['curriculum_version'],
            'fixture_id': row['fixture_id'],
            'submitted_at': row['submitted_at'],
            'passed': row['passed'],
            'matched_phrase_count': row['matched_phrase_count'],
            'required_phrase_count': row['required_phrase_count'],
            'feedback': feedback,
            'touches_properties_table': False,
            'notice': ACADEMY_NOTICE,
        }

    def present_completion(row) -> dict[str, Any]:
        return {
            'id': row['id'],
            'tenant_id': row['tenant_id'],
            'subject_id': row['subject_id'],
            'track_id': row['track_id'],
            'curriculum_version': row['curriculum_version'],
            'quiz_attempt_id': row['quiz_attempt_id'],
            'completed_at': row['completed_at'],
            'accredited': False,
            'notice': row['notice'] or COMPLETION_NOTICE,
        }

    def load_resume(conn) -> dict[str, Any]:
        subject = _subject(conn)
        lessons = conn.execute(
            """SELECT lesson_id FROM academy_lesson_progress
               WHERE track_id=%s AND curriculum_version=%s AND subject_id=%s
               ORDER BY completed_at ASC, id ASC""",
            (TRACK_ID, CURRICULUM_VERSION, subject),
        ).fetchall()
        attempt_count = conn.execute(
            """SELECT count(*)::integer AS n FROM academy_quiz_attempts
               WHERE track_id=%s AND curriculum_version=%s AND subject_id=%s""",
            (TRACK_ID, CURRICULUM_VERSION, subject),
        ).fetchone()['n']
        quiz_passed = bool(conn.execute(
            """SELECT 1 FROM academy_quiz_attempts
               WHERE track_id=%s AND curriculum_version=%s AND subject_id=%s AND passed IS TRUE
               LIMIT 1""",
            (TRACK_ID, CURRICULUM_VERSION, subject),
        ).fetchone())
        exercise_passed = bool(conn.execute(
            """SELECT 1 FROM academy_exercise_attempts
               WHERE track_id=%s AND curriculum_version=%s AND subject_id=%s AND passed IS TRUE
               LIMIT 1""",
            (TRACK_ID, CURRICULUM_VERSION, subject),
        ).fetchone())
        completion_issued = bool(conn.execute(
            """SELECT 1 FROM academy_completions
               WHERE track_id=%s AND curriculum_version=%s AND subject_id=%s
               LIMIT 1""",
            (TRACK_ID, CURRICULUM_VERSION, subject),
        ).fetchone())
        certificate_issued = bool(conn.execute(
            """SELECT 1 FROM academy_certificates
               WHERE track_id=%s AND curriculum_version=%s AND subject_id=%s
                 AND status='active'
               LIMIT 1""",
            (TRACK_ID, CURRICULUM_VERSION, subject),
        ).fetchone())
        return build_resume(
            completed_lesson_ids=[row['lesson_id'] for row in lessons],
            attempt_count=attempt_count,
            quiz_passed=quiz_passed,
            exercise_passed=exercise_passed,
            completion_issued=completion_issued,
            certificate_issued=certificate_issued,
        )

    def present_certificate(row) -> dict[str, Any]:
        return {
            'id': row['id'],
            'tenant_id': row['tenant_id'],
            'subject_id': row['subject_id'],
            'track_id': row['track_id'],
            'curriculum_version': row['curriculum_version'],
            'locale': row['locale'],
            'completion_id': row['completion_id'],
            'certificate_code': row['certificate_code'],
            'status': row['status'],
            'issued_at': row['issued_at'],
            'accreditation_claimed': False,
            'professional_license_implied': False,
            'notice': CERTIFICATE_NOTICE,
        }

    @app.get('/v1/academy/tracks')
    def academy_tracks(
        access=Depends(authorized_db, scope='function'),
        locale: str | None = Query(default=None, min_length=5, max_length=5),
    ):
        _ = access
        _locale_or_422(locale)
        return {'items': list_tracks(), 'locale': DEFAULT_LOCALE, 'notice': ACADEMY_NOTICE}

    @app.get('/v1/academy/tracks/{track_id}')
    def academy_track(track_id: str, access=Depends(authorized_db, scope='function')):
        _ = access
        try:
            return require_published_track(track_id)
        except KeyError:
            raise HTTPException(404, 'Not found') from None

    @app.get('/v1/academy/tracks/{track_id}/lessons')
    def academy_lessons(track_id: str, access=Depends(authorized_db, scope='function')):
        _ = access
        try:
            require_published_track(track_id)
        except KeyError:
            raise HTTPException(404, 'Not found') from None
        return {
            'track_id': TRACK_ID,
            'curriculum_version': CURRICULUM_VERSION,
            'items': public_lessons(),
            'notice': ACADEMY_NOTICE,
        }

    @app.get('/v1/academy/tracks/{track_id}/lessons/{lesson_id}')
    def academy_lesson(track_id: str, lesson_id: str, access=Depends(authorized_db, scope='function')):
        _ = access
        try:
            require_published_track(track_id)
            return get_lesson(lesson_id)
        except KeyError:
            raise HTTPException(404, 'Not found') from None

    @app.post('/v1/academy/tracks/{track_id}/lessons/{lesson_id}/complete')
    def complete_lesson(
        track_id: str,
        lesson_id: str,
        payload: ProgressAgainstVersion | None = None,
        access=Depends(authorized_db, scope='function'),
        mfa=Depends(require_mfa),
        _rate=Depends(enforce_rate_limit),
        locale: str | None = Query(default=None, min_length=5, max_length=5),
    ):
        conn, _role = access
        _locale_or_422(locale)
        version = _curriculum_or_422(None if payload is None else payload.curriculum_version)
        try:
            require_published_track(track_id)
            get_lesson(lesson_id)
        except KeyError:
            raise HTTPException(404, 'Not found') from None
        row = call_trusted(
            conn,
            f"""SELECT * FROM public.complete_academy_lesson({_TENANT}, %s, %s, %s)""",
            (TRACK_ID, lesson_id, version),
        )
        return present_lesson_progress(row)

    @app.get('/v1/academy/tracks/{track_id}/progress')
    def academy_progress(track_id: str, access=Depends(authorized_db, scope='function')):
        conn, _role = access
        try:
            require_published_track(track_id)
        except KeyError:
            raise HTTPException(404, 'Not found') from None
        # Self-only: RLS + subject filter. No admin override in this slice.
        return load_resume(conn)

    @app.get('/v1/academy/tracks/{track_id}/quiz')
    def academy_quiz(track_id: str, access=Depends(authorized_db, scope='function')):
        _ = access
        try:
            require_published_track(track_id)
        except KeyError:
            raise HTTPException(404, 'Not found') from None
        return public_quiz()

    @app.post('/v1/academy/tracks/{track_id}/quiz/attempts')
    def submit_quiz(
        track_id: str,
        payload: QuizSubmit,
        access=Depends(authorized_db, scope='function'),
        mfa=Depends(require_mfa),
        _rate=Depends(enforce_rate_limit),
    ):
        conn, _role = access
        try:
            require_published_track(track_id)
        except KeyError:
            raise HTTPException(404, 'Not found') from None
        _reject_client_pass_flag(payload.passed)
        try:
            scored = score_quiz([item.model_dump() for item in payload.answers])
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        row = call_trusted(
            conn,
            f"""SELECT * FROM public.record_academy_quiz_attempt(
                  {_TENANT}, %s, %s, %s, %s, %s, %s)""",
            (
                TRACK_ID,
                CURRICULUM_VERSION,
                scored['score'],
                scored['pass_mark'],
                scored['choice_ids'],
                MAX_QUIZ_ATTEMPTS,
            ),
        )
        result = present_quiz_attempt(row, feedback=scored['feedback'])
        result['quiz_attempts_remaining'] = max(
            0,
            MAX_QUIZ_ATTEMPTS
            - conn.execute(
                """SELECT count(*)::integer AS n FROM academy_quiz_attempts
                   WHERE track_id=%s AND curriculum_version=%s AND subject_id=%s""",
                (TRACK_ID, CURRICULUM_VERSION, _subject(conn)),
            ).fetchone()['n'],
        )
        return result

    @app.get('/v1/academy/tracks/{track_id}/exercise')
    def academy_exercise(track_id: str, access=Depends(authorized_db, scope='function')):
        _ = access
        try:
            require_published_track(track_id)
        except KeyError:
            raise HTTPException(404, 'Not found') from None
        return synthetic_exercise()

    @app.post('/v1/academy/tracks/{track_id}/exercise/attempts')
    def submit_exercise(
        track_id: str,
        payload: ExerciseSubmit,
        access=Depends(authorized_db, scope='function'),
        mfa=Depends(require_mfa),
        _rate=Depends(enforce_rate_limit),
    ):
        conn, _role = access
        try:
            require_published_track(track_id)
        except KeyError:
            raise HTTPException(404, 'Not found') from None
        _reject_client_pass_flag(payload.passed)
        try:
            scored = score_exercise_response(payload.response_text)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        fixture = synthetic_exercise()
        row = call_trusted(
            conn,
            f"""SELECT * FROM public.record_academy_exercise_attempt(
                  {_TENANT}, %s, %s, %s, %s, %s, %s)""",
            (
                TRACK_ID,
                CURRICULUM_VERSION,
                fixture['fixture_id'],
                scored['passed'],
                scored['matched_phrase_count'],
                scored['required_phrase_count'],
            ),
        )
        return present_exercise_attempt(row, scored['feedback'])

    @app.post('/v1/academy/tracks/{track_id}/completion')
    def issue_completion(
        track_id: str,
        access=Depends(authorized_db, scope='function'),
        mfa=Depends(require_mfa),
        _rate=Depends(enforce_rate_limit),
    ):
        conn, _role = access
        try:
            require_published_track(track_id)
        except KeyError:
            raise HTTPException(404, 'Not found') from None
        row = call_trusted(
            conn,
            f"""SELECT * FROM public.issue_academy_completion(
                  {_TENANT}, %s, %s, %s, %s)""",
            (TRACK_ID, CURRICULUM_VERSION, lesson_ids(), PASS_MARK),
        )
        return present_completion(row)

    @app.get('/v1/academy/tracks/{track_id}/completion')
    def get_completion(track_id: str, access=Depends(authorized_db, scope='function')):
        conn, _role = access
        try:
            require_published_track(track_id)
        except KeyError:
            raise HTTPException(404, 'Not found') from None
        row = conn.execute(
            """SELECT * FROM academy_completions
               WHERE track_id=%s AND curriculum_version=%s AND subject_id=%s""",
            (TRACK_ID, CURRICULUM_VERSION, _subject(conn)),
        ).fetchone()
        if not row:
            raise HTTPException(404, 'Not found')
        return present_completion(row)

    @app.post('/v1/academy/tracks/{track_id}/certificates', status_code=201)
    def issue_certificate(
        track_id: str,
        access=Depends(authorized_db, scope='function'),
        mfa=Depends(require_mfa),
        _rate=Depends(enforce_rate_limit),
        locale: str | None = Query(default=None, min_length=5, max_length=5),
    ):
        conn, _role = access
        chosen_locale = _locale_or_422(locale)
        try:
            require_published_track(track_id)
            require_active_curriculum(CURRICULUM_VERSION)
        except KeyError:
            raise HTTPException(404, 'Not found') from None
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        issued_at = datetime.now(timezone.utc)
        code = new_certificate_code()
        try:
            mac = certificate_integrity_mac(
                subject_id=_subject(conn),
                track_id=TRACK_ID,
                curriculum_version=CURRICULUM_VERSION,
                locale=chosen_locale,
                certificate_code=code,
                issued_at=issued_at,
            )
        except RuntimeError:
            raise HTTPException(503, 'Academy certificate signing is not configured') from None
        row = call_trusted(
            conn,
            f"""SELECT * FROM public.issue_academy_certificate(
                  {_TENANT}, %s, %s, %s, %s, %s, %s)""",
            (TRACK_ID, CURRICULUM_VERSION, chosen_locale, code, mac, issued_at),
        )
        return present_certificate(row)

    @app.get('/v1/academy/tracks/{track_id}/certificates')
    def list_certificates(track_id: str, access=Depends(authorized_db, scope='function')):
        conn, _role = access
        try:
            require_published_track(track_id)
        except KeyError:
            raise HTTPException(404, 'Not found') from None
        rows = conn.execute(
            """SELECT * FROM academy_certificates
               WHERE track_id=%s AND curriculum_version=%s AND subject_id=%s
               ORDER BY issued_at DESC, id DESC""",
            (TRACK_ID, CURRICULUM_VERSION, _subject(conn)),
        ).fetchall()
        return {'items': [present_certificate(row) for row in rows], 'notice': CERTIFICATE_NOTICE}

    @app.get('/v1/academy/certificates/{certificate_id}')
    def get_certificate(certificate_id: UUID, access=Depends(authorized_db, scope='function')):
        conn, _role = access
        row = conn.execute(
            """SELECT * FROM academy_certificates WHERE id=%s AND subject_id=%s""",
            (certificate_id, _subject(conn)),
        ).fetchone()
        if not row:
            raise HTTPException(404, 'Not found')
        return present_certificate(row)

    @app.post('/v1/academy/certificates/{certificate_id}/reissue', status_code=201)
    def reissue_certificate(
        certificate_id: UUID,
        payload: CertificateReissueRequest,
        access=Depends(authorized_db, scope='function'),
        mfa=Depends(require_mfa),
        _rate=Depends(enforce_rate_limit),
    ):
        conn, _role = access
        issued_at = datetime.now(timezone.utc)
        code = new_certificate_code()
        current = conn.execute(
            """SELECT * FROM academy_certificates
               WHERE id=%s AND subject_id=%s AND status='active'""",
            (certificate_id, _subject(conn)),
        ).fetchone()
        if not current:
            raise HTTPException(404, 'Not found')
        try:
            require_active_curriculum(current['curriculum_version'])
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        try:
            mac = certificate_integrity_mac(
                subject_id=current['subject_id'],
                track_id=current['track_id'],
                curriculum_version=current['curriculum_version'],
                locale=current['locale'],
                certificate_code=code,
                issued_at=issued_at,
            )
        except RuntimeError:
            raise HTTPException(503, 'Academy certificate signing is not configured') from None
        row = call_trusted(
            conn,
            f"""SELECT * FROM public.reissue_academy_certificate(
                  {_TENANT}, %s, %s, %s, %s, %s)""",
            (certificate_id, code, mac, payload.reason, issued_at),
        )
        return present_certificate(row)

    @app.get('/v1/academy/certificates/verify/{certificate_code}')
    def verify_certificate(certificate_code: str, request: Request):
        """Narrow public verification: track/version/locale/status/integrity only."""
        enforce_rate_limit(request, None)
        if len(certificate_code) < 32 or len(certificate_code) > 64:
            raise HTTPException(404, 'Not found')
        with _runtime_db() as conn:
            try:
                row = conn.execute(
                    "SELECT * FROM public.verify_academy_certificate(%s)",
                    (certificate_code,),
                ).fetchone()
            except psycopg.Error as exc:
                if getattr(exc, 'sqlstate', None) == 'P0002':
                    raise HTTPException(404, 'Not found') from None
                raise HTTPException(503, 'Database operation unavailable') from None
        if not row:
            raise HTTPException(404, 'Not found')
        return {
            'certificate_code': row['certificate_code'],
            'track_id': row['track_id'],
            'curriculum_version': row['curriculum_version'],
            'locale': row['locale'],
            'status': row['status'],
            'issued_at': row['issued_at'],
            'integrity_valid': certificate_integrity_valid(row),
            'accreditation_claimed': False,
            'professional_license_implied': False,
            'notice': CERTIFICATE_NOTICE,
        }

    @app.get('/v1/academy/curriculum/{curriculum_version}')
    def curriculum_status(
        curriculum_version: str,
        access=Depends(authorized_db, scope='function'),
        locale: str | None = Query(default=None, min_length=5, max_length=5),
    ):
        _ = access
        _locale_or_422(locale)
        # Expose withdrawn status for clients without allowing progress against it.
        if curriculum_version == WITHDRAWN_CURRICULUM_VERSION:
            return {
                'curriculum_version': curriculum_version,
                'status': 'withdrawn',
                'locale': DEFAULT_LOCALE,
                'notice': ACADEMY_NOTICE,
            }
        try:
            require_active_curriculum(curriculum_version)
        except KeyError:
            raise HTTPException(404, 'Not found') from None
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        return {
            'curriculum_version': curriculum_version,
            'status': 'published',
            'locale': DEFAULT_LOCALE,
            'notice': ACADEMY_NOTICE,
        }
