from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MIGRATION = ROOT / 'infra' / 'db' / '029_ownership_action_notifications.sql'


def test_migration_029_defines_opted_in_notification_controls():
    text = MIGRATION.read_text(encoding='utf-8')
    assert 'CREATE TABLE public.notification_channel_preferences' in text
    assert 'CREATE TABLE public.ownership_action_reminder_rules' in text
    assert 'CREATE TABLE public.ownership_action_notifications' in text
    assert 'opted_in boolean NOT NULL DEFAULT false' in text
    assert 'quiet_start_minute' in text
    assert 'quiet_end_minute' in text
    assert 'dedupe_key text NOT NULL' in text
    assert "UNIQUE (tenant_id, dedupe_key)" in text
    assert 'OYDP workspace task assignment reminder' in text
    assert 'OYDP workspace task due reminder' in text
    assert 'Workspace completion still records task state only' in text
    assert 'FORCE ROW LEVEL SECURITY' in text
    assert 'SECURITY DEFINER SET search_path = pg_catalog, pg_temp' in text
    assert 'enqueue_ownership_action_notifications' in text
    assert 'process_ownership_action_notification' in text
    assert 'retry_failed_ownership_action_notification' in text
    assert 'withdraw_ownership_action_reminder_rule' in text
    assert "cancel_reason = 'opt_out'" in text
    assert "'membership_revoked'" in text
    assert "'task_cancelled'" in text
    assert 'ownership_action_region_supported' in text
    assert 'REVOKE ALL ON FUNCTION public._cancel_ownership_action_notifications(uuid, uuid, text, text, text) FROM oydp_app' in text


def test_migration_029_and_provision_runtime_wire_notification_grants():
    text = MIGRATION.read_text(encoding='utf-8')
    assert 'GRANT SELECT ON TABLE public.notification_channel_preferences TO oydp_app' in text
    assert 'GRANT SELECT ON TABLE public.ownership_action_reminder_rules TO oydp_app' in text
    assert 'preview_text' in text
    assert 'task title' in text.lower() or 'Previews omit' in text or 'never include task title' in text.lower()
    migrate_py = (ROOT / 'scripts' / 'migrate.py').read_text(encoding='utf-8')
    assert 'notification_channel_preferences' in migrate_py
    assert 'ownership_action_notifications' in migrate_py
    assert 'GRANT EXECUTE ON FUNCTION public.upsert_notification_channel_preference(uuid,text,boolean,smallint,smallint,text) TO oydp_app' in migrate_py
    assert 'GRANT EXECUTE ON FUNCTION public.enqueue_ownership_action_notifications(uuid,uuid,uuid) TO oydp_app' in migrate_py
    assert 'GRANT EXECUTE ON FUNCTION public.process_ownership_action_notification(uuid,uuid) TO oydp_app' in migrate_py
    assert 'REVOKE ALL ON FUNCTION public._cancel_ownership_action_notifications(uuid,uuid,text,text,text) FROM oydp_app' in migrate_py
