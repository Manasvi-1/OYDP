from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MIGRATION = ROOT / 'infra' / 'db' / '025_collaboration_invitations_evidence_requests.sql'


def test_migration_025_defines_invitations_and_evidence_requests():
    text = MIGRATION.read_text(encoding='utf-8')
    assert 'CREATE TABLE public.property_participant_invitations' in text
    assert 'CREATE TABLE public.diligence_evidence_requests' in text
    assert 'CREATE TABLE public.diligence_evidence_submissions' in text
    assert 'CREATE TABLE public.diligence_evidence_request_reviews' in text
    assert 'token_hash bytea NOT NULL CHECK (octet_length(token_hash) = 32)' in text
    assert 'legal_verification_claimed boolean NOT NULL DEFAULT false CHECK (legal_verification_claimed = false)' in text
    assert 'legal_conclusion boolean NOT NULL DEFAULT false CHECK (legal_conclusion = false)' in text
    assert 'invitation.created' in text
    assert 'invitation.accepted' in text
    assert 'evidence_request.opened' in text
    assert 'FORCE ROW LEVEL SECURITY' in text
    assert 'SECURITY DEFINER SET search_path = pg_catalog, pg_temp' in text
    assert 'REVOKE ALL ON FUNCTION public.create_property_invitation(uuid, uuid, text, text, text, bytea, timestamptz) FROM PUBLIC' in text
    assert 'REVOKE ALL ON FUNCTION public.accept_property_invitation(uuid, uuid, bytea) FROM PUBLIC' in text
    assert 'not legal verification' in text.lower()


def test_migration_025_and_provision_runtime_hide_token_hash():
    text = MIGRATION.read_text(encoding='utf-8')
    grant = (
        'GRANT SELECT (\n'
        '   id, tenant_id, property_id, invitee_subject, invited_by, permission_scope, participant_role,\n'
        '   status, expires_at, created_at, responded_at, revoked_at\n'
        '  ) ON TABLE public.property_participant_invitations TO oydp_app'
    )
    assert grant in text
    assert 'token_hash' not in grant
    migrate_py = (ROOT / 'scripts' / 'migrate.py').read_text(encoding='utf-8')
    assert 'create_property_invitation(uuid,uuid,text,text,text,bytea,timestamptz)' in migrate_py
    assert 'accept_property_invitation(uuid,uuid,bytea)' in migrate_py
    assert 'open_diligence_evidence_request(uuid,uuid,uuid,text,text,text,timestamptz)' in migrate_py
    assert 'submit_diligence_evidence(uuid,uuid,uuid,uuid,uuid,text)' in migrate_py
    assert 'record_diligence_evidence_review(uuid,uuid,uuid,text,text,uuid,uuid,uuid)' in migrate_py
    runtime_grant = (
        'GRANT SELECT (id, tenant_id, property_id, invitee_subject, invited_by, permission_scope, '
        'participant_role, status, expires_at, created_at, responded_at, revoked_at) '
        'ON property_participant_invitations TO oydp_app'
    )
    assert runtime_grant in migrate_py
    assert 'token_hash' not in runtime_grant
