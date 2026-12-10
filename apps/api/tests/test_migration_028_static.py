from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MIGRATION = ROOT / 'infra' / 'db' / '028_academy_introductory_tracks.sql'


def test_migration_028_defines_academy_curriculum_and_workflow():
    text = MIGRATION.read_text(encoding='utf-8')
    assert 'CREATE TABLE public.academy_tracks' in text
    assert 'CREATE TABLE public.academy_lesson_versions' in text
    assert 'CREATE TABLE public.academy_synthetic_exercises' in text
    assert 'CREATE TABLE public.academy_audit_events' in text
    assert "slug text NOT NULL CHECK (slug IN ('buyer','seller','owner','developer','investor'))" in text
    assert 'accreditation_claimed boolean NOT NULL DEFAULT false CHECK (accreditation_claimed = false)' in text
    assert 'is_synthetic boolean NOT NULL DEFAULT true CHECK (is_synthetic = true)' in text
    assert 'real_property_id uuid CHECK (real_property_id IS NULL)' in text
    assert 'oydp-curriculum-reviewer-v1' in text
    assert 'seed_academy_introductory_tracks' in text
    assert 'withdraw_academy_track' in text
    assert 'release_academy_track' in text
    assert 'FORCE ROW LEVEL SECURITY' in text
    assert 'SECURITY DEFINER SET search_path = pg_catalog, pg_temp' in text
    assert 'Not accredited education' in text


def test_migration_028_and_provision_runtime_expose_academy_helpers():
    migrate_py = (ROOT / 'scripts' / 'migrate.py').read_text(encoding='utf-8')
    assert 'seed_academy_introductory_tracks(uuid)' in migrate_py
    assert 'withdraw_academy_track(uuid,uuid,text)' in migrate_py
    assert 'create_academy_lesson_version(uuid,uuid,text,text,text,text[],text,text,integer,text)' in migrate_py
    assert 'academy_tracks, academy_lesson_versions, academy_synthetic_exercises, academy_audit_events' in migrate_py
    assert '_academy_require_owner(uuid)' in migrate_py
