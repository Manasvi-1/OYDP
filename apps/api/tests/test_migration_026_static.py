from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MIGRATION = ROOT / 'infra' / 'db' / '026_ownership_action_rule_suggestions.sql'


def test_migration_026_defines_rule_driven_suggestion_invariants():
    text = MIGRATION.read_text(encoding='utf-8')
    assert 'CREATE TABLE public.ownership_action_rules' in text
    assert 'CREATE TABLE public.ownership_action_rule_versions' in text
    assert "status text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'published', 'withdrawn'))" in text
    assert 'applicability_jurisdiction' in text
    assert 'effective_from' in text
    assert 'effective_to' in text
    assert 'source_context' in text
    assert 'acknowledgment_text' in text
    assert 'mandatory_claim boolean NOT NULL DEFAULT false CHECK (mandatory_claim = false)' in text
    assert "legal_effect text NOT NULL DEFAULT 'none' CHECK (legal_effect = 'none')" in text
    assert "CHECK (source_kind IN ('user_defined', 'rule_suggested'))" in text
    assert 'accept_ownership_action_suggestion' in text
    assert 'list_applicable_ownership_action_suggestions' in text
    assert 'Acknowledgment required' in text
    assert 'Ownership action rule not applicable' in text
    assert 'ownership_action_tasks_one_open_suggestion' in text
    assert 'transfer_property_ownership' in text
    assert 'Ownership transfer / legal ownership helpers must not exist' in text
    assert 'FORCE ROW LEVEL SECURITY' in text
    assert 'GRANT SELECT ON TABLE public.ownership_action_rules TO oydp_app' in text
    assert 'GRANT SELECT ON TABLE public.ownership_action_rule_versions TO oydp_app' in text
    assert 'REVOKE ALL ON FUNCTION public.create_ownership_action_rule_version(' in text
    assert 'REVOKE ALL ON FUNCTION public.accept_ownership_action_suggestion(uuid, uuid, uuid, text, text, timestamptz) FROM PUBLIC' in text


def test_migration_026_and_provision_runtime_keep_select_only_writes_via_function():
    text = MIGRATION.read_text(encoding='utf-8')
    assert 'GRANT EXECUTE ON FUNCTION public.create_ownership_action_rule_version(' in text
    assert 'GRANT EXECUTE ON FUNCTION public.publish_ownership_action_rule_version(uuid, uuid) TO oydp_app' in text
    assert 'GRANT EXECUTE ON FUNCTION public.withdraw_ownership_action_rule_version(uuid, uuid, text) TO oydp_app' in text
    assert 'GRANT EXECUTE ON FUNCTION public.list_applicable_ownership_action_suggestions(uuid, uuid) TO oydp_app' in text
    assert 'GRANT EXECUTE ON FUNCTION public.accept_ownership_action_suggestion(uuid, uuid, uuid, text, text, timestamptz) TO oydp_app' in text
    migrate_py = (ROOT / 'scripts' / 'migrate.py').read_text(encoding='utf-8')
    assert 'ownership_action_rules' in migrate_py
    assert 'ownership_action_rule_versions' in migrate_py
    assert 'GRANT EXECUTE ON FUNCTION public.create_ownership_action_rule_version(uuid,text,text,timestamptz,timestamptz,text,text,text,text,text,text) TO oydp_app' in migrate_py
    assert 'GRANT EXECUTE ON FUNCTION public.accept_ownership_action_suggestion(uuid,uuid,uuid,text,text,timestamptz) TO oydp_app' in migrate_py
    assert 'REVOKE ALL ON FUNCTION public.reject_ownership_action_rule_rewrite() FROM oydp_app' in migrate_py
    assert 'REVOKE ALL ON FUNCTION public.reject_ownership_action_rule_unsafe_update() FROM oydp_app' in migrate_py
