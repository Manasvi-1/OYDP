from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MIGRATION = ROOT / 'infra' / 'db' / '024_passport_and_ownership_actions.sql'


def test_migration_024_defines_passport_and_ownership_action_non_title_invariants():
    text = MIGRATION.read_text(encoding='utf-8')
    assert 'CREATE TABLE public.property_passport_versions' in text
    assert 'CREATE TABLE public.ownership_action_tasks' in text
    assert 'passport.version_recorded' in text
    assert 'ownership_action.opened' in text
    assert 'ownership_action.completed' in text
    assert 'ownership_action.cancelled' in text
    assert 'legal_ownership_asserted boolean NOT NULL DEFAULT false CHECK (legal_ownership_asserted = false)' in text
    assert 'title_verified boolean NOT NULL DEFAULT false CHECK (title_verified = false)' in text
    assert "ownership_changed boolean NOT NULL DEFAULT false CHECK (ownership_changed = false)" in text
    assert "legal_effect text NOT NULL DEFAULT 'none' CHECK (legal_effect = 'none')" in text
    assert "source_kind text NOT NULL DEFAULT 'user_defined' CHECK (source_kind = 'user_defined')" in text
    assert 'not independent legal ownership' in text.lower() or 'not independent legal ownership' in text
    assert 'FORCE ROW LEVEL SECURITY' in text
    assert 'property_passport_versions_no_update' in text
    assert 'property_passport_versions_no_delete' in text
    assert 'ownership_action_tasks_no_delete' in text
    assert 'SECURITY DEFINER SET search_path = pg_catalog, pg_temp' in text
    assert 'transfer_property_ownership' in text
    assert 'Ownership transfer / legal ownership helpers must not exist' in text
    assert 'REVOKE ALL ON FUNCTION public.record_property_passport_version(uuid, uuid) FROM PUBLIC' in text
    assert 'REVOKE ALL ON FUNCTION public.open_ownership_action_task(uuid, uuid, text, text, text, timestamptz) FROM PUBLIC' in text
    assert 'REVOKE ALL ON FUNCTION public.complete_ownership_action_task(uuid, uuid, uuid, text, uuid) FROM PUBLIC' in text
    assert 'REVOKE ALL ON FUNCTION public.cancel_ownership_action_task(uuid, uuid, uuid) FROM PUBLIC' in text


def test_migration_024_and_provision_runtime_keep_select_only_writes_via_function():
    text = MIGRATION.read_text(encoding='utf-8')
    assert 'GRANT SELECT ON TABLE public.property_passport_versions TO oydp_app' in text
    assert 'GRANT SELECT ON TABLE public.ownership_action_tasks TO oydp_app' in text
    assert 'GRANT EXECUTE ON FUNCTION public.record_property_passport_version(uuid, uuid) TO oydp_app' in text
    assert 'GRANT EXECUTE ON FUNCTION public.open_ownership_action_task(uuid, uuid, text, text, text, timestamptz) TO oydp_app' in text
    assert 'GRANT EXECUTE ON FUNCTION public.complete_ownership_action_task(uuid, uuid, uuid, text, uuid) TO oydp_app' in text
    assert 'GRANT EXECUTE ON FUNCTION public.cancel_ownership_action_task(uuid, uuid, uuid) TO oydp_app' in text
    assert 'REVOKE ALL ON FUNCTION public.reject_property_passport_rewrite() FROM oydp_app' in text
    migrate_py = (ROOT / 'scripts' / 'migrate.py').read_text(encoding='utf-8')
    assert 'property_passport_versions' in migrate_py
    assert 'ownership_action_tasks' in migrate_py
    assert 'GRANT EXECUTE ON FUNCTION public.record_property_passport_version(uuid,uuid) TO oydp_app' in migrate_py
    # Runtime provisioning follows the latest signature from migration 028.
    assert 'GRANT EXECUTE ON FUNCTION public.open_ownership_action_task(uuid,uuid,text,text,text,timestamptz,text) TO oydp_app' in migrate_py
    assert 'GRANT EXECUTE ON FUNCTION public.complete_ownership_action_task(uuid,uuid,uuid,text,uuid) TO oydp_app' in migrate_py
    assert 'GRANT EXECUTE ON FUNCTION public.cancel_ownership_action_task(uuid,uuid,uuid) TO oydp_app' in migrate_py
    assert 'REVOKE ALL ON FUNCTION public.reject_property_passport_rewrite() FROM oydp_app' in migrate_py
    assert 'REVOKE ALL ON FUNCTION public.reject_ownership_action_rewrite() FROM oydp_app' in migrate_py
    assert 'REVOKE ALL ON FUNCTION public.reject_ownership_action_unsafe_update() FROM oydp_app' in migrate_py
