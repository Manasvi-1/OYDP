from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MIGRATION = ROOT / 'infra' / 'db' / '031_passport_timeline_shares_lifecycle.sql'
MIGRATE_PY = ROOT / 'scripts' / 'migrate.py'


def test_migration_031_defines_passport_share_manifest_lifecycle_invariants():
    text = MIGRATION.read_text(encoding='utf-8')
    migrate_py = MIGRATE_PY.read_text(encoding='utf-8')
    assert 'CREATE TABLE public.property_passport_shares' in text
    assert 'CREATE TABLE public.property_passport_manifests' in text
    assert 'CREATE TABLE public.property_passport_lifecycle_requests' in text
    assert 'CREATE TABLE public.property_passport_notifications' in text
    assert 'oydp.passport.manifest.v1' in text
    assert 'oydp_held_evidence' in text
    assert 'legal_ownership_asserted boolean NOT NULL DEFAULT false CHECK (legal_ownership_asserted = false)' in text
    assert 'passport.share_created' in text
    assert 'passport.erasure_applied' in text
    assert 'ciphertext_erased_at' in text
    assert 'case.opened' in text
    assert 'CREATE FUNCTION public.create_passport_share(' in text
    assert 'CREATE FUNCTION public.record_passport_manifest(' in text
    assert 'CREATE FUNCTION public.retrieve_passport_share(' in text
    assert 'CREATE FUNCTION public.read_passport_share_package(' in text
    assert 'CREATE FUNCTION public.decide_passport_lifecycle_request(' in text
    assert 'property_passport_shares' in migrate_py
    assert 'GRANT EXECUTE ON FUNCTION public.create_passport_share(uuid,uuid,uuid,text,text,text[],uuid[],uuid[],uuid[],uuid[],uuid[],timestamptz,bytea) TO oydp_app' in migrate_py
    assert 'GRANT EXECUTE ON FUNCTION public.read_passport_share_package(uuid,uuid) TO oydp_app' in migrate_py
    assert 'REVOKE ALL ON FUNCTION public._notify_passport(uuid,uuid,text,text,text,uuid,uuid) FROM oydp_app' in migrate_py
