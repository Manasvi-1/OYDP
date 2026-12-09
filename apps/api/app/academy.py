"""E06 Real Estate Academy — reviewed curriculum, quiz scoring, and progress rules.

Content ships through git review. Quiz answers stay server-side. Certificates never
imply government, university, or professional accreditation. Synthetic exercises
use in-repo fixtures only and must not read or create tenant properties.
"""
from __future__ import annotations

from typing import Any

CURRICULUM_VERSION = '2026-12-09.1'
WITHDRAWN_CURRICULUM_VERSION = '2026-11-01.0'
TRACK_ID = 'lifecycle-intro'
PASS_MARK = 4
MAX_QUIZ_ATTEMPTS = 5
SUPPORTED_LOCALES = ('en-IN',)
DEFAULT_LOCALE = 'en-IN'
CERTIFICATE_NOTICE = (
    'OYDP course-completion certificate only. Not professional accreditation, '
    'governmental authority, or a license.'
)
COMPLETION_NOTICE = (
    'OYDP Academy completion record. Not a government, university, or professional licence.'
)
ACADEMY_NOTICE = (
    'OYDP Academy content only. Lessons are instructional and non-accredited; '
    'they are not legal advice, title verification, or a professional licence.'
)
CURRICULUM_CATALOG = {
    CURRICULUM_VERSION: {'status': 'published', 'locale': DEFAULT_LOCALE},
    WITHDRAWN_CURRICULUM_VERSION: {'status': 'withdrawn', 'locale': DEFAULT_LOCALE},
}

# Planned GA tracks remain commitments; only lifecycle-intro is published in this slice.
PLANNED_TRACKS: tuple[dict[str, str], ...] = (
    {'id': 'buyer-intro', 'title': 'Introductory buyer track', 'status': 'planned'},
    {'id': 'seller-intro', 'title': 'Introductory seller track', 'status': 'planned'},
    {'id': 'owner-intro', 'title': 'Introductory owner track', 'status': 'planned'},
    {'id': 'developer-intro', 'title': 'Introductory developer track', 'status': 'planned'},
    {'id': 'investing-intro', 'title': 'Introductory investing track', 'status': 'planned'},
)

LESSONS: tuple[dict[str, Any], ...] = (
    {
        'id': 'oydp-boundaries',
        'title': 'What OYDP does and does not claim',
        'reviewed_at': '2026-12-09',
        'body': (
            'OYDP helps tenants organize property identity records, evidence, and workspace '
            'workflows. OYDP is not a government authority and does not certify title, '
            'guarantee investment returns, or replace licensed counsel. Treat every claim as '
            'unverified until an authorized human review says otherwise.'
        ),
    },
    {
        'id': 'evidence-claims',
        'title': 'Evidence, claims, and source limits',
        'reviewed_at': '2026-12-09',
        'body': (
            'Property claims remain unverified by default. Documents are untrusted until scan '
            'and authorization gates pass. Source attribution and conflict signals describe '
            'OYDP-held evidence, not a government registry extract. Missing evidence must be '
            'shown as missing rather than invented.'
        ),
    },
    {
        'id': 'consent-passport',
        'title': 'Consent and living passport versions',
        'reviewed_at': '2026-12-09',
        'body': (
            'A living property passport version is a consented snapshot of OYDP-held evidence '
            'identifiers. It is not a title certificate and never asserts independent legal '
            'ownership. Export and snapshot flows require live consent for the stated purpose.'
        ),
    },
    {
        'id': 'ownership-tasks',
        'title': 'Ownership action tasks stay workspace-only',
        'reviewed_at': '2026-12-09',
        'body': (
            'Ownership action tasks track follow-up work inside the workspace. Completing or '
            'cancelling a task records task state only. Tasks do not transfer ownership, change '
            'title, or create legal effect outside OYDP.'
        ),
    },
    {
        'id': 'synthetic-deal',
        'title': 'Synthetic deal exercise (fixture only)',
        'reviewed_at': '2026-12-09',
        'body': (
            'Practice with the synthetic Bengaluru Urban apartment fixture described in this '
            'track. The exercise is instructional. It must not load customer property rows and '
            'must not create a property in your tenant. Use the fixture label, jurisdiction, '
            'and caution notes exactly as published.'
        ),
    },
)

QUIZ: tuple[dict[str, Any], ...] = (
    {
        'id': 'q-boundaries',
        'prompt': 'Which statement matches OYDP product boundaries?',
        'choices': (
            {'id': 'a', 'label': 'OYDP certifies government title for every property.'},
            {'id': 'b', 'label': 'OYDP organizes workspace evidence and does not certify title.'},
            {'id': 'c', 'label': 'OYDP guarantees investment returns after passport export.'},
        ),
        'correct_choice_id': 'b',
        'feedback': (
            'OYDP organizes private workspace evidence. It does not certify title or guarantee returns.'
        ),
    },
    {
        'id': 'q-claims',
        'prompt': 'How should an unverified property claim be treated?',
        'choices': (
            {'id': 'a', 'label': 'As an official title conclusion.'},
            {'id': 'b', 'label': 'As unverified workspace evidence until authorized review says otherwise.'},
            {'id': 'c', 'label': 'As a substitute for licensed counsel.'},
        ),
        'correct_choice_id': 'b',
        'feedback': (
            'Claims stay unverified workspace evidence until an authorized human review says otherwise.'
        ),
    },
    {
        'id': 'q-passport',
        'prompt': 'What is a living property passport version?',
        'choices': (
            {'id': 'a', 'label': 'A consented OYDP-held evidence snapshot, not a title certificate.'},
            {'id': 'b', 'label': 'A government-issued ownership deed.'},
            {'id': 'c', 'label': 'An automatic ownership transfer.'},
        ),
        'correct_choice_id': 'a',
        'feedback': (
            'Passport versions are consented evidence snapshots. They are not title certificates.'
        ),
    },
    {
        'id': 'q-tasks',
        'prompt': 'What happens when an ownership action task is completed?',
        'choices': (
            {'id': 'a', 'label': 'Legal ownership transfers immediately.'},
            {'id': 'b', 'label': 'Only the workspace task state is recorded.'},
            {'id': 'c', 'label': 'Title conflict status is cleared for all tenants.'},
        ),
        'correct_choice_id': 'b',
        'feedback': (
            'Completing a task updates workspace task state only. It has no external legal effect.'
        ),
    },
    {
        'id': 'q-exercise',
        'prompt': 'What may the synthetic deal exercise do?',
        'choices': (
            {'id': 'a', 'label': 'Create a real property row in the learner tenant.'},
            {'id': 'b', 'label': 'Read another tenant’s private claims for quiz answers.'},
            {'id': 'c', 'label': 'Use an in-repo fixture property description only.'},
        ),
        'correct_choice_id': 'c',
        'feedback': (
            'The exercise uses a published synthetic fixture only. It must not touch customer properties.'
        ),
    },
)

SYNTHETIC_EXERCISE: dict[str, Any] = {
    'fixture_id': 'synthetic-bengaluru-urban-apartment-4b',
    'label': '[SYNTHETIC] Koramangala apartment 4B',
    'jurisdiction': 'Bengaluru Urban',
    'asset_class': 'apartment',
    'caution': (
        'Instructional fixture only. Not a customer property, not a surveyed boundary, '
        'and not title evidence. Do not create this record in a learner tenant.'
    ),
    'deal_prompt': (
        'A buyer asks whether an OYDP passport version proves ownership of this synthetic '
        'apartment. Explain the correct product boundary using the lessons in this track.'
    ),
    'expected_learner_focus': (
        'Passport versions are consented evidence snapshots; they are not title certificates.'
    ),
    'required_phrases': (
        'passport',
        'not a title',
        'consent',
    ),
    'touches_properties_table': False,
}


def published_track() -> dict[str, Any]:
    return {
        'id': TRACK_ID,
        'title': 'Property lifecycle introduction',
        'status': 'published',
        'curriculum_version': CURRICULUM_VERSION,
        'locale': DEFAULT_LOCALE,
        'pass_mark': PASS_MARK,
        'max_quiz_attempts': MAX_QUIZ_ATTEMPTS,
        'lesson_count': len(LESSONS),
        'quiz_question_count': len(QUIZ),
        'learning_outcome': (
            'Explain OYDP boundaries for evidence, consent-gated passports, ownership tasks, '
            'and synthetic practice without claiming accreditation.'
        ),
        'notice': ACADEMY_NOTICE,
    }


def require_supported_locale(locale: str | None) -> str:
    chosen = (locale or DEFAULT_LOCALE).strip()
    if chosen not in SUPPORTED_LOCALES:
        raise ValueError('Unsupported academy locale')
    return chosen


def require_active_curriculum(version: str) -> str:
    meta = CURRICULUM_CATALOG.get(version)
    if meta is None:
        raise KeyError(version)
    if meta['status'] != 'published':
        raise ValueError('Curriculum version withdrawn')
    return version


def list_tracks() -> list[dict[str, Any]]:
    tracks = [published_track()]
    tracks.extend(
        {
            **item,
            'curriculum_version': None,
            'pass_mark': None,
            'max_quiz_attempts': None,
            'lesson_count': 0,
            'quiz_question_count': 0,
            'learning_outcome': 'Planned introductory track; content not published in this slice.',
            'notice': ACADEMY_NOTICE,
        }
        for item in PLANNED_TRACKS
    )
    return tracks


def require_published_track(track_id: str) -> dict[str, Any]:
    if track_id != TRACK_ID:
        raise KeyError(track_id)
    return published_track()


def lesson_ids() -> list[str]:
    return [lesson['id'] for lesson in LESSONS]


def get_lesson(lesson_id: str) -> dict[str, Any]:
    for lesson in LESSONS:
        if lesson['id'] == lesson_id:
            return {
                'id': lesson['id'],
                'track_id': TRACK_ID,
                'title': lesson['title'],
                'reviewed_at': lesson['reviewed_at'],
                'curriculum_version': CURRICULUM_VERSION,
                'body': lesson['body'],
                'notice': ACADEMY_NOTICE,
            }
    raise KeyError(lesson_id)


def public_lessons() -> list[dict[str, Any]]:
    return [
        {
            'id': lesson['id'],
            'title': lesson['title'],
            'reviewed_at': lesson['reviewed_at'],
            'curriculum_version': CURRICULUM_VERSION,
        }
        for lesson in LESSONS
    ]


def public_quiz() -> dict[str, Any]:
    return {
        'track_id': TRACK_ID,
        'curriculum_version': CURRICULUM_VERSION,
        'pass_mark': PASS_MARK,
        'max_attempts': MAX_QUIZ_ATTEMPTS,
        'questions': [
            {
                'id': question['id'],
                'prompt': question['prompt'],
                'choices': [{'id': choice['id'], 'label': choice['label']} for choice in question['choices']],
            }
            for question in QUIZ
        ],
        'notice': ACADEMY_NOTICE,
    }


def score_quiz(answers: list[dict[str, str]]) -> dict[str, Any]:
    """Score submitted choice ids against the reviewed key. Client pass flags are ignored."""
    by_question = {item['question_id']: item['choice_id'] for item in answers}
    if set(by_question) != {question['id'] for question in QUIZ}:
        raise ValueError('Quiz answers must cover every question exactly once')
    if len(by_question) != len(answers):
        raise ValueError('Duplicate quiz answers are not allowed')
    choice_ids: list[str] = []
    feedback: list[dict[str, Any]] = []
    score = 0
    for question in QUIZ:
        choice_id = by_question[question['id']]
        allowed = {choice['id'] for choice in question['choices']}
        if choice_id not in allowed:
            raise ValueError('Unknown quiz choice')
        correct = choice_id == question['correct_choice_id']
        choice_ids.append(choice_id)
        if correct:
            score += 1
        feedback.append(
            {
                'question_id': question['id'],
                'choice_id': choice_id,
                'correct': correct,
                'feedback': question['feedback'],
            }
        )
    return {
        'score': score,
        'pass_mark': PASS_MARK,
        'passed': score >= PASS_MARK,
        'choice_ids': choice_ids,
        'feedback': feedback,
        'curriculum_version': CURRICULUM_VERSION,
        'max_attempts': MAX_QUIZ_ATTEMPTS,
    }


def synthetic_exercise() -> dict[str, Any]:
    payload = {
        'track_id': TRACK_ID,
        'curriculum_version': CURRICULUM_VERSION,
        **SYNTHETIC_EXERCISE,
        'notice': ACADEMY_NOTICE,
    }
    # Never expose required_phrases to clients; scoring stays server-side.
    payload.pop('required_phrases', None)
    return payload


def score_exercise_response(response_text: str) -> dict[str, Any]:
    """Deterministic fixture exercise scoring. Does not touch property tables."""
    text = ' '.join(response_text.strip().lower().split())
    if not text or len(text) > 4000:
        raise ValueError('Invalid exercise response')
    required = SYNTHETIC_EXERCISE['required_phrases']
    matched = [phrase for phrase in required if phrase in text]
    passed = len(matched) == len(required)
    return {
        'passed': passed,
        'matched_phrase_count': len(matched),
        'required_phrase_count': len(required),
        'feedback': (
            'Your response covers the reviewed boundary: passport versions are consented '
            'evidence snapshots and are not title certificates.'
            if passed
            else (
                'Include that a passport is a consented evidence snapshot and is not a title '
                'certificate. Do not invent ownership conclusions for the synthetic fixture.'
            )
        ),
        'curriculum_version': CURRICULUM_VERSION,
        'touches_properties_table': False,
    }


def build_resume(
    *,
    completed_lesson_ids: list[str],
    attempt_count: int,
    quiz_passed: bool,
    exercise_passed: bool,
    completion_issued: bool,
    certificate_issued: bool = False,
) -> dict[str, Any]:
    published = set(lesson_ids())
    completed = [lesson_id for lesson_id in lesson_ids() if lesson_id in set(completed_lesson_ids)]
    remaining_lessons = [lesson_id for lesson_id in lesson_ids() if lesson_id not in set(completed)]
    attempts_remaining = max(0, MAX_QUIZ_ATTEMPTS - attempt_count)
    if remaining_lessons:
        next_step = 'resume_lesson'
    elif not exercise_passed:
        next_step = 'complete_exercise'
    elif not quiz_passed and attempts_remaining > 0:
        next_step = 'take_quiz'
    elif quiz_passed and not completion_issued:
        next_step = 'issue_completion'
    elif completion_issued and not certificate_issued:
        next_step = 'issue_certificate'
    elif certificate_issued:
        next_step = 'completed'
    elif attempts_remaining == 0:
        next_step = 'attempts_exhausted'
    else:
        next_step = 'complete_lessons'
    return {
        'track_id': TRACK_ID,
        'curriculum_version': CURRICULUM_VERSION,
        'locale': DEFAULT_LOCALE,
        'completed_lesson_ids': completed,
        'remaining_lesson_ids': remaining_lessons,
        'next_lesson_id': remaining_lessons[0] if remaining_lessons else None,
        'lessons_complete': not remaining_lessons and set(completed) == published,
        'exercise_passed': exercise_passed,
        'quiz_attempt_count': attempt_count,
        'quiz_attempts_remaining': attempts_remaining,
        'quiz_passed': quiz_passed,
        'can_retry_quiz': (not quiz_passed) and attempts_remaining > 0,
        'completion_issued': completion_issued,
        'certificate_issued': certificate_issued,
        'next_step': next_step,
        'notice': ACADEMY_NOTICE,
    }


def certificate_mac_key() -> bytes:
    import hashlib
    import os

    raw = os.getenv('OYDP_ACADEMY_CERT_MAC_KEY')
    if raw:
        return hashlib.sha256(raw.encode('utf-8')).digest()
    if os.getenv('OYDP_OIDC_DEV_HTTP') == '1':
        return hashlib.sha256(b'oydp-dev-only-academy-cert-mac-key').digest()
    raise RuntimeError('Academy certificate signing is not configured')


def new_certificate_code() -> str:
    import secrets

    return secrets.token_urlsafe(32)[:48]


def issued_at_token(issued_at) -> str:
    return str(int(issued_at.timestamp() * 1_000_000))


def certificate_integrity_mac(
    *,
    subject_id: str,
    track_id: str,
    curriculum_version: str,
    locale: str,
    certificate_code: str,
    issued_at,
) -> bytes:
    import hashlib
    import hmac

    payload = '|'.join(
        (
            'oydp-academy-cert-v1',
            subject_id,
            track_id,
            curriculum_version,
            locale,
            certificate_code,
            issued_at_token(issued_at),
        )
    )
    return hmac.new(certificate_mac_key(), payload.encode('utf-8'), hashlib.sha256).digest()


def certificate_integrity_valid(row: dict[str, Any]) -> bool:
    import hmac

    expected = certificate_integrity_mac(
        subject_id=row['subject_id'],
        track_id=row['track_id'],
        curriculum_version=row['curriculum_version'],
        locale=row['locale'],
        certificate_code=row['certificate_code'],
        issued_at=row['issued_at'],
    )
    return hmac.compare_digest(expected, bytes(row['integrity_mac']))
