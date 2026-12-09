from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MIGRATION = ROOT / 'infra' / 'db' / '028_academy_course_completion.sql'


def test_migration_028_defines_academy_course_completion_invariants():
    text = MIGRATION.read_text(encoding='utf-8')
    assert 'CREATE TABLE public.academy_lesson_progress' in text
    assert 'CREATE TABLE public.academy_exercise_attempts' in text
    assert 'CREATE TABLE public.academy_quiz_attempts' in text
    assert 'CREATE TABLE public.academy_completions' in text
    assert 'CREATE TABLE public.academy_certificates' in text
    assert 'FORCE ROW LEVEL SECURITY' in text
    assert 'subject_id = nullif(current_setting(' in text
    assert 'Academy quiz attempts exhausted' in text
    assert "accredited boolean NOT NULL DEFAULT false CHECK (accredited = false)" in text
    assert 'Not a government, university, or professional licence.' in text
    assert 'OYDP course-completion certificate only' in text
    assert 'accreditation_claimed boolean NOT NULL DEFAULT false CHECK (accreditation_claimed = false)' in text
    assert 'SECURITY DEFINER SET search_path = pg_catalog, pg_temp' in text
    assert 'REVOKE ALL ON FUNCTION public.complete_academy_lesson(uuid, text, text, text) FROM PUBLIC' in text
    assert 'REVOKE ALL ON FUNCTION public.issue_academy_certificate(uuid, text, text, text, text, bytea, timestamptz) FROM PUBLIC' in text
    assert 'REVOKE ALL ON FUNCTION public.verify_academy_certificate(text) FROM PUBLIC' in text
    assert 'GRANT SELECT ON TABLE public.academy_lesson_progress TO oydp_app' in text
    assert 'GRANT SELECT ON TABLE public.academy_certificates TO oydp_app' in text
    assert 'GRANT EXECUTE ON FUNCTION public.issue_academy_certificate(uuid, text, text, text, text, bytea, timestamptz) TO oydp_app' in text
    migrate_py = (ROOT / 'scripts' / 'migrate.py').read_text(encoding='utf-8')
    assert 'academy_lesson_progress' in migrate_py
    assert 'academy_certificates' in migrate_py
    assert 'issue_academy_certificate' in migrate_py
    assert 'verify_academy_certificate' in migrate_py
    assert 'reject_academy_certificate_unsafe_update' in migrate_py
