"""E06.1 Real Estate Academy route handlers and response models."""
from uuid import UUID
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

ACADEMY_NOTICE = (
    'OYDP academy content only. Not accredited education, not a professional license, '
    'and not a government course.'
)


class AcademySeedResult(BaseModel):
    seeded: bool
    track_count: int
    lesson_count: int
    exercise_count: int
    notice: str
    accreditation_claimed: Literal[False] = False
    professional_license_implied: Literal[False] = False


class AcademyWithdrawal(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    reason: str = Field(min_length=1, max_length=500)


class AcademyReviewDecision(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    decision: Literal['approved', 'rejected']


class AcademyLessonCreate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    track_id: UUID
    lesson_slug: str = Field(min_length=1, max_length=80)
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=20000)
    source_refs: list[str] = Field(min_length=1, max_length=20)
    source_notes: str = Field(min_length=1, max_length=2000)
    locale: str = Field(default='en-IN', min_length=5, max_length=5, pattern=r'^[a-z]{2}-[A-Z]{2}$')
    sort_order: int = Field(default=1, ge=1, le=100)
    accessibility_summary: str = Field(min_length=1, max_length=500)


class AcademyTrackRecord(BaseModel):
    id: UUID
    tenant_id: UUID
    slug: str
    audience: str
    title: str
    summary: str
    learning_outcomes: list[str]
    locale: str
    version_number: int
    status: str
    reviewer_subject: str | None
    reviewed_at: Any
    released_at: Any
    withdrawn_at: Any
    withdrawal_reason: str | None
    created_by: str
    created_at: Any
    accessibility_label: str
    accreditation_claimed: Literal[False] = False
    professional_license_implied: Literal[False] = False
    governmental_affiliation_claimed: Literal[False] = False
    notice: str


class AcademyLessonRecord(BaseModel):
    id: UUID
    tenant_id: UUID
    track_id: UUID
    lesson_slug: str
    title: str
    body: str
    source_refs: list[str]
    source_notes: str
    locale: str
    version_number: int
    sort_order: int
    status: str
    reviewer_subject: str | None
    reviewed_at: Any
    released_at: Any
    withdrawn_at: Any
    withdrawal_reason: str | None
    created_by: str
    created_at: Any
    accessibility_summary: str


class AcademyExerciseRecord(BaseModel):
    id: UUID
    tenant_id: UUID
    track_id: UUID
    lesson_id: UUID | None
    title: str
    scenario_summary: str
    deal_facts: dict[str, Any]
    prompts: list[str]
    learning_check: str
    locale: str
    version_number: int
    status: str
    reviewer_subject: str | None
    reviewed_at: Any
    withdrawn_at: Any
    withdrawal_reason: str | None
    created_by: str
    created_at: Any
    accessibility_label: str
    synthetic_property_label: str
    synthetic_jurisdiction: str
    is_synthetic: Literal[True] = True
    real_property_id: None = None
    released_at: Any


class AcademyTrackPage(BaseModel):
    items: list[AcademyTrackRecord]
    next_cursor: str | None
    notice: str
    accreditation_claimed: Literal[False] = False


class AcademyTrackDetail(BaseModel):
    track: AcademyTrackRecord
    lessons: list[AcademyLessonRecord]
    exercises: list[AcademyExerciseRecord]
    notice: str
    accreditation_claimed: Literal[False] = False


def present_track(row) -> dict:
    data = dict(row)
    data['accreditation_claimed'] = False
    data['professional_license_implied'] = False
    data['governmental_affiliation_claimed'] = False
    data['notice'] = data.get('notice') or ACADEMY_NOTICE
    return data


def present_lesson(row) -> dict:
    return dict(row)


def present_exercise(row) -> dict:
    data = dict(row)
    data['is_synthetic'] = True
    data['real_property_id'] = None
    if data.get('deal_facts') is None:
        data['deal_facts'] = {}
    return data


def mount_academy_routes(*, authorized_db, require_mfa, call_trusted, cursor_context, page_result, tenant_sql):
    """Attach academy routes to the shared FastAPI dependency graph."""
    router = APIRouter(prefix='/v1/academy/editorial', tags=['academy'])

    @router.post('/seed', status_code=200, response_model=AcademySeedResult)
    def seed_tracks(access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
        conn, role = access
        if role != 'owner':
            raise HTTPException(404, 'Not found')
        row = call_trusted(
            conn,
            f"""SELECT * FROM public.seed_academy_introductory_tracks({tenant_sql})""",
            (),
        )
        return {
            'seeded': row['seeded'],
            'track_count': row['track_count'],
            'lesson_count': row['lesson_count'],
            'exercise_count': row['exercise_count'],
            'notice': row['notice'],
            'accreditation_claimed': False,
            'professional_license_implied': False,
        }

    @router.get('/tracks', response_model=AcademyTrackPage)
    def list_tracks(
        access=Depends(authorized_db, scope='function'),
        limit: int = Query(25, ge=1, le=100),
        cursor: str | None = Query(None, max_length=512),
    ):
        conn, _role = access
        scope, at, record_id = cursor_context(conn, 'academy_tracks', cursor)
        rows = conn.execute(
            f"""SELECT * FROM academy_tracks
              WHERE tenant_id={tenant_sql}
                AND (%s::timestamptz IS NULL OR (created_at, id)<(%s::timestamptz, %s::uuid))
              ORDER BY created_at DESC, id DESC LIMIT %s""",
            (at, at, record_id, limit + 1),
        ).fetchall()
        page = page_result(rows, limit, scope, 'created_at')
        page['items'] = [present_track(row) for row in page['items']]
        page['notice'] = ACADEMY_NOTICE
        page['accreditation_claimed'] = False
        return page

    @router.get('/tracks/{track_id}', response_model=AcademyTrackDetail)
    def get_track(track_id: UUID, access=Depends(authorized_db, scope='function')):
        conn, _role = access
        track = conn.execute(
            f"""SELECT * FROM academy_tracks WHERE id=%s AND tenant_id={tenant_sql}""",
            (track_id,),
        ).fetchone()
        if track is None:
            raise HTTPException(404, 'Not found')
        lessons = conn.execute(
            f"""SELECT * FROM academy_lesson_versions
              WHERE track_id=%s AND tenant_id={tenant_sql}
              ORDER BY sort_order ASC, version_number DESC, id DESC LIMIT 100""",
            (track_id,),
        ).fetchall()
        exercises = conn.execute(
            f"""SELECT * FROM academy_synthetic_exercises
              WHERE track_id=%s AND tenant_id={tenant_sql}
              ORDER BY version_number DESC, id DESC LIMIT 100""",
            (track_id,),
        ).fetchall()
        return {
            'track': present_track(track),
            'lessons': [present_lesson(row) for row in lessons],
            'exercises': [present_exercise(row) for row in exercises],
            'notice': ACADEMY_NOTICE,
            'accreditation_claimed': False,
        }

    @router.post('/tracks/{track_id}/submit', response_model=AcademyTrackRecord)
    def submit_track(track_id: UUID, access=Depends(authorized_db, scope='function'),
                     mfa=Depends(require_mfa)):
        conn, role = access
        if role not in ('owner', 'editor'):
            raise HTTPException(404, 'Not found')
        row = call_trusted(
            conn,
            f"""SELECT * FROM public.submit_academy_track({tenant_sql}, %s)""",
            (track_id,),
        )
        return present_track(row)

    @router.post('/tracks/{track_id}/review', response_model=AcademyTrackRecord)
    def review_track(track_id: UUID, payload: AcademyReviewDecision,
                     access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
        conn, role = access
        if role != 'owner':
            raise HTTPException(404, 'Not found')
        row = call_trusted(
            conn,
            f"""SELECT * FROM public.review_academy_track({tenant_sql}, %s, %s)""",
            (track_id, payload.decision),
        )
        return present_track(row)

    @router.post('/tracks/{track_id}/release', response_model=AcademyTrackRecord)
    def release_track(track_id: UUID, access=Depends(authorized_db, scope='function'),
                      mfa=Depends(require_mfa)):
        conn, role = access
        if role != 'owner':
            raise HTTPException(404, 'Not found')
        row = call_trusted(
            conn,
            f"""SELECT * FROM public.release_academy_track({tenant_sql}, %s)""",
            (track_id,),
        )
        return present_track(row)

    @router.post('/tracks/{track_id}/withdraw', response_model=AcademyTrackRecord)
    def withdraw_track(track_id: UUID, payload: AcademyWithdrawal,
                       access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
        conn, role = access
        if role != 'owner':
            raise HTTPException(404, 'Not found')
        row = call_trusted(
            conn,
            f"""SELECT * FROM public.withdraw_academy_track({tenant_sql}, %s, %s)""",
            (track_id, payload.reason),
        )
        return present_track(row)

    @router.post('/lessons', status_code=201, response_model=AcademyLessonRecord)
    def create_lesson(payload: AcademyLessonCreate, access=Depends(authorized_db, scope='function'),
                      mfa=Depends(require_mfa)):
        conn, role = access
        if role not in ('owner', 'editor'):
            raise HTTPException(404, 'Not found')
        refs = [item.strip() for item in payload.source_refs]
        if not refs or any(not item or len(item) > 40 for item in refs):
            raise HTTPException(422, 'Invalid academy lesson')
        row = call_trusted(
            conn,
            f"""SELECT * FROM public.create_academy_lesson_version(
              {tenant_sql}, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (
                payload.track_id, payload.lesson_slug, payload.title, payload.body,
                refs, payload.source_notes, payload.locale, payload.sort_order,
                payload.accessibility_summary,
            ),
        )
        return present_lesson(row)

    @router.post('/lessons/{lesson_id}/submit', response_model=AcademyLessonRecord)
    def submit_lesson(lesson_id: UUID, access=Depends(authorized_db, scope='function'),
                      mfa=Depends(require_mfa)):
        conn, role = access
        if role not in ('owner', 'editor'):
            raise HTTPException(404, 'Not found')
        row = call_trusted(
            conn,
            f"""SELECT * FROM public.submit_academy_lesson({tenant_sql}, %s)""",
            (lesson_id,),
        )
        return present_lesson(row)

    @router.post('/lessons/{lesson_id}/review', response_model=AcademyLessonRecord)
    def review_lesson(lesson_id: UUID, payload: AcademyReviewDecision,
                      access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
        conn, role = access
        if role != 'owner':
            raise HTTPException(404, 'Not found')
        row = call_trusted(
            conn,
            f"""SELECT * FROM public.review_academy_lesson({tenant_sql}, %s, %s)""",
            (lesson_id, payload.decision),
        )
        return present_lesson(row)

    @router.post('/lessons/{lesson_id}/release', response_model=AcademyLessonRecord)
    def release_lesson(lesson_id: UUID, access=Depends(authorized_db, scope='function'),
                       mfa=Depends(require_mfa)):
        conn, role = access
        if role != 'owner':
            raise HTTPException(404, 'Not found')
        row = call_trusted(
            conn,
            f"""SELECT * FROM public.release_academy_lesson({tenant_sql}, %s)""",
            (lesson_id,),
        )
        return present_lesson(row)

    @router.post('/lessons/{lesson_id}/withdraw', response_model=AcademyLessonRecord)
    def withdraw_lesson(lesson_id: UUID, payload: AcademyWithdrawal,
                        access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
        conn, role = access
        if role != 'owner':
            raise HTTPException(404, 'Not found')
        row = call_trusted(
            conn,
            f"""SELECT * FROM public.withdraw_academy_lesson({tenant_sql}, %s, %s)""",
            (lesson_id, payload.reason),
        )
        return present_lesson(row)

    @router.post('/exercises/{exercise_id}/withdraw', response_model=AcademyExerciseRecord)
    def withdraw_exercise(exercise_id: UUID, payload: AcademyWithdrawal,
                          access=Depends(authorized_db, scope='function'), mfa=Depends(require_mfa)):
        conn, role = access
        if role != 'owner':
            raise HTTPException(404, 'Not found')
        row = call_trusted(
            conn,
            f"""SELECT * FROM public.withdraw_academy_exercise({tenant_sql}, %s, %s)""",
            (exercise_id, payload.reason),
        )
        return present_exercise(row)

    return router
