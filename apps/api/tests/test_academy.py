"""Unit tests for E06 academy scoring, feedback, and resume rules."""
from fastapi.testclient import TestClient

from app.academy import (
    CURRICULUM_VERSION,
    MAX_QUIZ_ATTEMPTS,
    PASS_MARK,
    TRACK_ID,
    build_resume,
    public_quiz,
    score_exercise_response,
    score_quiz,
    synthetic_exercise,
)
from app.main import app

client = TestClient(app)


def _correct_answers():
    quiz = public_quiz()
    # Reconstruct from score_quiz using known keys in curriculum module.
    from app.academy import QUIZ

    return [{'question_id': q['id'], 'choice_id': q['correct_choice_id']} for q in QUIZ]


def test_academy_routes_fail_closed_without_oidc():
    assert client.get('/v1/academy/tracks').status_code == 503
    assert client.get(f'/v1/academy/tracks/{TRACK_ID}/progress').status_code == 503
    assert client.get(f'/v1/academy/tracks/{TRACK_ID}/quiz').status_code == 503
    assert client.post(
        f'/v1/academy/tracks/{TRACK_ID}/quiz/attempts',
        json={'answers': _correct_answers()},
    ).status_code == 503
    assert client.get(f'/v1/academy/tracks/{TRACK_ID}/exercise').status_code == 503
    assert client.post(
        f'/v1/academy/tracks/{TRACK_ID}/exercise/attempts',
        json={'response_text': 'passport not a title with consent'},
    ).status_code == 503


def test_score_quiz_is_deterministic_and_ignores_client_pass_semantics():
    scored = score_quiz(_correct_answers())
    assert scored['score'] == len(public_quiz()['questions'])
    assert scored['passed'] is True
    assert scored['pass_mark'] == PASS_MARK
    assert scored['curriculum_version'] == CURRICULUM_VERSION
    assert all(item['correct'] is True for item in scored['feedback'])
    assert all('feedback' in item for item in scored['feedback'])


def test_score_quiz_rejects_incomplete_and_duplicate_answers():
    answers = _correct_answers()
    try:
        score_quiz(answers[:-1])
        assert False, 'expected incomplete answers to fail'
    except ValueError:
        pass
    try:
        score_quiz(answers + [answers[0]])
        assert False, 'expected duplicates to fail'
    except ValueError:
        pass


def test_public_quiz_hides_correct_answers():
    quiz = public_quiz()
    blob = str(quiz)
    assert 'correct_choice_id' not in blob
    assert quiz['max_attempts'] == MAX_QUIZ_ATTEMPTS


def test_synthetic_exercise_does_not_touch_properties():
    exercise = synthetic_exercise()
    assert exercise['touches_properties_table'] is False
    assert 'required_phrases' not in exercise
    assert '[SYNTHETIC]' in exercise['label']


def test_exercise_scoring_is_deterministic():
    passed = score_exercise_response(
        'A passport is a consented evidence snapshot and is not a title certificate.'
    )
    assert passed['passed'] is True
    failed = score_exercise_response('This apartment is owned by the buyer now.')
    assert failed['passed'] is False
    assert 'not a title' in failed['feedback'].lower() or 'passport' in failed['feedback'].lower()


def test_resume_points_to_next_lesson_then_exercise_then_quiz():
    first = build_resume(
        completed_lesson_ids=['oydp-boundaries'],
        attempt_count=0,
        quiz_passed=False,
        exercise_passed=False,
        completion_issued=False,
    )
    assert first['next_step'] == 'resume_lesson'
    assert first['next_lesson_id'] == 'evidence-claims'
    all_lessons = build_resume(
        completed_lesson_ids=[
            'oydp-boundaries',
            'evidence-claims',
            'consent-passport',
            'ownership-tasks',
            'synthetic-deal',
        ],
        attempt_count=1,
        quiz_passed=False,
        exercise_passed=False,
        completion_issued=False,
    )
    assert all_lessons['next_step'] == 'complete_exercise'
    ready = build_resume(
        completed_lesson_ids=[
            'oydp-boundaries',
            'evidence-claims',
            'consent-passport',
            'ownership-tasks',
            'synthetic-deal',
        ],
        attempt_count=1,
        quiz_passed=False,
        exercise_passed=True,
        completion_issued=False,
    )
    assert ready['next_step'] == 'take_quiz'
    assert ready['can_retry_quiz'] is True
    exhausted = build_resume(
        completed_lesson_ids=[
            'oydp-boundaries',
            'evidence-claims',
            'consent-passport',
            'ownership-tasks',
            'synthetic-deal',
        ],
        attempt_count=MAX_QUIZ_ATTEMPTS,
        quiz_passed=False,
        exercise_passed=True,
        completion_issued=False,
    )
    assert exhausted['next_step'] == 'attempts_exhausted'
    assert exhausted['can_retry_quiz'] is False


def test_openapi_includes_academy_course_completion_paths():
    spec = app.openapi()
    assert spec['info']['version'] == '0.25.0'
    paths = spec['paths']
    assert '/v1/academy/tracks' in paths
    assert '/v1/academy/tracks/{track_id}/progress' in paths
    assert '/v1/academy/tracks/{track_id}/quiz/attempts' in paths
    assert '/v1/academy/tracks/{track_id}/exercise/attempts' in paths
    assert '/v1/academy/tracks/{track_id}/certificates' in paths
    assert '/v1/academy/certificates/verify/{certificate_code}' in paths
    assert '/v1/academy/certificates/{certificate_id}/reissue' in paths
    quiz_body = paths['/v1/academy/tracks/{track_id}/quiz/attempts']['post']['requestBody']
    assert quiz_body['content']['application/json']['schema']['$ref'].endswith('QuizSubmit')
