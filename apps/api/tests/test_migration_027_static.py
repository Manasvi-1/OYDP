from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MIGRATION = ROOT / 'infra' / 'db' / '027_transaction_legal_workspace.sql'


def test_migration_027_defines_transaction_workspace_invariants():
    text = MIGRATION.read_text(encoding='utf-8')
    assert 'CREATE TABLE public.transaction_cases' in text
    assert 'CREATE TABLE public.transaction_case_participants' in text
    assert 'CREATE TABLE public.transaction_case_comments' in text
    assert 'CREATE TABLE public.transaction_case_review_requests' in text
    assert 'CREATE TABLE public.transaction_case_offers' in text
    assert "CHECK (offer_effect = 'workspace_intent_only')" in text
    assert "CHECK (settlement_dependency IN ('none','external_settlement_required'))" in text
    assert 'case_history_export' in text
    assert "RAISE EXCEPTION 'Offer version conflict' USING ERRCODE = '40001'" in text
    assert "RAISE EXCEPTION 'Case history consent required'" in text
    assert 'Settlement / binding-offer helpers must not exist' in text
    assert 'FORCE ROW LEVEL SECURITY' in text
    assert 'SECURITY DEFINER SET search_path = pg_catalog, pg_temp' in text
    assert 'CREATE OR REPLACE FUNCTION public.accept_property_invitation' in text
    assert 'transaction_case_participants' in text.split('CREATE OR REPLACE FUNCTION public.accept_property_invitation')[1][:4000]


def test_migration_027_and_provision_runtime_expose_helpers_not_triggers():
    text = MIGRATION.read_text(encoding='utf-8')
    assert 'GRANT EXECUTE ON FUNCTION public.open_transaction_case(uuid, uuid, text, text, uuid) TO oydp_app' in text
    migrate_py = (ROOT / 'scripts' / 'migrate.py').read_text(encoding='utf-8')
    assert 'open_transaction_case(uuid,uuid,text,text,uuid)' in migrate_py
    assert 'export_transaction_case_history(uuid,uuid,uuid)' in migrate_py
    assert 'reject_case_offer_unsafe_update()' in migrate_py
    assert 'transaction_case_offers' in migrate_py