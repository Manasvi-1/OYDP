from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MIGRATION = ROOT / 'infra' / 'db' / '032_ai_property_advisor.sql'


def test_migration_027_defines_advisor_corpus_and_gates():
    text = MIGRATION.read_text(encoding='utf-8')
    assert 'CREATE TABLE public.advisor_rules' in text
    assert 'CREATE TABLE public.advisor_answers' in text
    assert 'CREATE TABLE public.advisor_eval_cases' in text
    assert 'CREATE TABLE public.advisor_rollout_gates' in text
    assert 'legal_advice boolean NOT NULL DEFAULT false CHECK (legal_advice = false)' in text
    assert 'title_opinion boolean NOT NULL DEFAULT false CHECK (title_opinion = false)' in text
    assert 'human_finish_required boolean NOT NULL DEFAULT true CHECK (human_finish_required = true)' in text
    assert "retrieval_purposes <@ ARRAY['advisor','academy']::text[]" in text
    assert 'FORCE ROW LEVEL SECURITY' in text
    assert 'SECURITY DEFINER SET search_path = pg_catalog, pg_temp' in text
    assert 'retrieve_approved_advisor_rules' in text
    assert 'expand_advisor_rollout' in text
    assert 'not legal advice' in text.lower()


def test_migration_027_runtime_grants_are_provisioned():
    migrate_py = (ROOT / 'scripts' / 'migrate.py').read_text(encoding='utf-8')
    assert 'draft_advisor_rule(uuid,text,text,text,text,text[],text[],text,text,text,text,text,text[],jsonb,timestamptz,timestamptz)' in migrate_py
    assert 'retrieve_approved_advisor_rules(uuid,text,text,text,text,integer)' in migrate_py
    assert 'record_advisor_answer(uuid,uuid,text,text,text,text,bytea,text,text,text,text,uuid[],text[],jsonb,uuid[],uuid[],text,text,bytea,boolean,timestamptz)' in migrate_py
    assert 'register_advisor_eval_case(uuid,text,text,text,text,text,text,text[],text)' in migrate_py
    assert 'expand_advisor_rollout(uuid,numeric,numeric,numeric,numeric,integer)' in migrate_py
    assert 'advisor_rules, advisor_answers, advisor_eval_cases, advisor_rollout_gates' in migrate_py
    assert 'REVOKE ALL ON FUNCTION public._advisor_require_writer(uuid) FROM oydp_app' in migrate_py
