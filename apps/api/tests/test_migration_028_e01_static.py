from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MIGRATION = ROOT / 'infra' / 'db' / '028_property_candidate_search_corrections.sql'


def test_migration_028_defines_jurisdiction_tags_and_correction_request_lifecycle():
    text = MIGRATION.read_text(encoding='utf-8')
    assert 'ALTER TABLE public.property_identifiers' in text
    assert 'jurisdiction_tag text' in text
    assert 'property_identifiers_candidate_search_idx' in text
    assert 'CREATE TABLE public.property_correction_requests' in text
    assert 'property_correction_requests_one_open' in text
    assert 'correction.requested' in text
    assert 'correction.approved' in text
    assert 'correction.rejected' in text
    assert 'BB-06' in text
    assert 'caller must supply jurisdiction_tag' in text.lower() or 'callers must supply jurisdiction_tag' in text.lower()
    assert 'FORCE ROW LEVEL SECURITY' in text
    assert 'property_correction_requests_no_delete' in text
    assert 'property_correction_requests_no_truncate' in text
    assert "SECURITY DEFINER SET search_path = pg_catalog, pg_temp" in text
    assert 'CREATE FUNCTION public.request_property_correction' in text
    assert 'CREATE FUNCTION public.decide_property_correction' in text
    assert 'Open correction request exists' in text
    assert 'REVOKE ALL ON FUNCTION public.request_property_correction(uuid, uuid, text, text, text) FROM PUBLIC' in text
    assert 'REVOKE ALL ON FUNCTION public.decide_property_correction(uuid, uuid, uuid, text, text) FROM PUBLIC' in text


def test_migration_028_and_provision_runtime_keep_select_only_writes_via_function():
    text = MIGRATION.read_text(encoding='utf-8')
    assert 'GRANT SELECT ON TABLE public.property_correction_requests TO oydp_app' in text
    assert 'GRANT EXECUTE ON FUNCTION public.request_property_correction(uuid, uuid, text, text, text) TO oydp_app' in text
    assert 'GRANT EXECUTE ON FUNCTION public.decide_property_correction(uuid, uuid, uuid, text, text) TO oydp_app' in text
    assert 'REVOKE ALL ON FUNCTION public.reject_property_correction_request_rewrite() FROM oydp_app' in text
    assert 'REVOKE ALL ON FUNCTION public.reject_property_correction_request_unsafe_update() FROM oydp_app' in text
    migrate_py = (ROOT / 'scripts' / 'migrate.py').read_text(encoding='utf-8')
    assert 'property_correction_requests' in migrate_py
    assert 'GRANT EXECUTE ON FUNCTION public.request_property_correction(uuid,uuid,text,text,text) TO oydp_app' in migrate_py
    assert 'GRANT EXECUTE ON FUNCTION public.decide_property_correction(uuid,uuid,uuid,text,text) TO oydp_app' in migrate_py
    assert 'REVOKE ALL ON FUNCTION public.reject_property_correction_request_rewrite() FROM oydp_app' in migrate_py
    assert 'REVOKE ALL ON FUNCTION public.reject_property_correction_request_unsafe_update() FROM oydp_app' in migrate_py
