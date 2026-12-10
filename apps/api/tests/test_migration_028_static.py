from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MIGRATION = ROOT / 'infra' / 'db' / '028_ownership_action_assignments_inbox.sql'


def test_migration_028_defines_e05_1_assignment_inbox_controls():
    text = MIGRATION.read_text(encoding='utf-8')
    assert 'due_timezone' in text
    assert 'ownership_action_due_pair' in text
    assert 'ownership_action_visible_status' in text
    assert 'actor_can_read_property' in text
    assert 'open_ownership_action_task(uuid, uuid, text, text, text, timestamptz, text)' in text
    assert 'ownership_action_tasks_assignee_inbox_idx' in text
    assert 'task_assignee = actor' in text
    assert 'actor_can_edit_property' in text
    assert 'ownership_changed' in text
    assert "legal_effect IS DISTINCT FROM 'none'" in text
    assert 'REVOKE ALL ON FUNCTION public.actor_can_read_property(uuid, uuid) FROM PUBLIC' in text
    assert 'GRANT EXECUTE ON FUNCTION public.ownership_action_visible_status(text, timestamptz) TO oydp_app' in text
    assert 'GRANT EXECUTE ON FUNCTION public.open_ownership_action_task(uuid, uuid, text, text, text, timestamptz, text) TO oydp_app' in text


def test_migration_028_provision_runtime_grants_match_migrate_py():
    migrate_py = (ROOT / 'scripts' / 'migrate.py').read_text(encoding='utf-8')
    assert 'GRANT EXECUTE ON FUNCTION public.ownership_action_visible_status(text,timestamptz) TO oydp_app' in migrate_py
    assert 'GRANT EXECUTE ON FUNCTION public.open_ownership_action_task(uuid,uuid,text,text,text,timestamptz,text) TO oydp_app' in migrate_py
    assert 'REVOKE ALL ON FUNCTION public.actor_can_read_property(uuid,uuid) FROM oydp_app' in migrate_py
    assert 'open_ownership_action_task(uuid,uuid,text,text,text,timestamptz) TO oydp_app' not in migrate_py
