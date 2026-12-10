"""Transactional, checksum-verified migrations. Run with an owner DSN, never runtime credentials."""
import argparse
import hashlib
from pathlib import Path
import os

import psycopg

REPO = Path(__file__).resolve().parents[1]
ROOT = REPO / 'infra' / 'db'
# PR #1 reference tree. Never apply it through this script against the active public schema.
REFERENCE_MIGRATIONS = REPO / 'migrations'


def migrate(dsn, directory=ROOT):
    directory = Path(directory).resolve()
    if directory == REFERENCE_MIGRATIONS.resolve():
        raise ValueError(
            'Root migrations/ is the PR #1 reference tree; use infra/db for the active API'
        )
    files = sorted(directory.glob('[0-9][0-9][0-9]_*.sql'))
    if not files:
        raise ValueError('No migrations found')
    versions = [p.name.split('_')[0] for p in files]
    if len(versions) != len(set(versions)):
        raise ValueError('Duplicate migration version')
    applied = []
    with psycopg.connect(dsn) as conn:
        # One transaction and advisory lock prevent partially applied/concurrent runs.
        conn.execute('SELECT pg_advisory_xact_lock(78653421)')
        conn.execute('CREATE TABLE IF NOT EXISTS public.schema_migrations (name text PRIMARY KEY, checksum text NOT NULL, applied_at timestamptz NOT NULL DEFAULT now())')
        existing = dict(conn.execute('SELECT name, checksum FROM public.schema_migrations').fetchall())
        available = {p.name for p in files}
        if set(existing) - available:
            raise ValueError('Applied migration missing from source')
        for path in files:
            content = path.read_text(encoding='utf-8')
            digest = hashlib.sha256(content.encode()).hexdigest()
            if path.name in existing:
                if existing[path.name] != digest:
                    raise ValueError('Applied migration checksum mismatch: ' + path.name)
                continue
            if existing and path.name < max(existing):
                raise ValueError('Out-of-order migration: ' + path.name)
            conn.execute(content, prepare=False)
            conn.execute('INSERT INTO public.schema_migrations(name, checksum) VALUES (%s, %s)', (path.name, digest))
            applied.append(path.name)
    return applied


def provision_runtime(dsn, password):
    if len(password) < 24:
        raise ValueError('Runtime password must contain at least 24 characters')
    from psycopg import sql
    with psycopg.connect(dsn) as conn:
        if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname='oydp_app'").fetchone():
            conn.execute('CREATE ROLE oydp_app LOGIN')
        conn.execute(sql.SQL('ALTER ROLE oydp_app WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS PASSWORD {}').format(sql.Literal(password)))
        # Refuse inherited privileges or ownership instead of silently accepting an unsafe role.
        if conn.execute("SELECT 1 FROM pg_auth_members WHERE member=(SELECT oid FROM pg_roles WHERE rolname='oydp_app')").fetchone():
            raise ValueError('Runtime role must have no role memberships')
        if conn.execute("SELECT 1 FROM pg_class WHERE relowner=(SELECT oid FROM pg_roles WHERE rolname='oydp_app')").fetchone():
            raise ValueError('Runtime role must not own relations')
        conn.execute('REVOKE CREATE ON SCHEMA public FROM PUBLIC')
        conn.execute('GRANT USAGE ON SCHEMA public TO oydp_app')
        conn.execute('GRANT SELECT, INSERT, UPDATE, DELETE ON properties TO oydp_app')
        # Legacy evidence_assertions is frozen; trusted evidence uses SECURITY DEFINER helpers.
        conn.execute('REVOKE ALL ON evidence_assertions FROM oydp_app')
        conn.execute('GRANT SELECT ON evidence_assertions TO oydp_app')
        conn.execute('REVOKE ALL ON tenant_memberships, schema_migrations FROM oydp_app')
        conn.execute('GRANT SELECT ON tenant_memberships TO oydp_app')
        conn.execute('GRANT UPDATE(subject_id) ON tenant_memberships TO oydp_app')
        conn.execute('REVOKE ALL ON membership_session_invalidations FROM oydp_app')
        conn.execute('GRANT SELECT ON membership_session_invalidations TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.revoke_tenant_membership(uuid, text) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.invalidate_tenant_member_sessions(uuid, text) TO oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public._record_membership_session_invalidation(uuid, text, text, text) FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_membership_session_rewrite() FROM oydp_app')
        conn.execute('REVOKE ALL ON property_read_grants FROM oydp_app')
        conn.execute('GRANT SELECT, UPDATE(subject_id) ON property_read_grants TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.set_property_read_access(uuid,uuid,text,timestamptz) TO oydp_app')
        conn.execute('REVOKE ALL ON property_write_grants FROM oydp_app')
        conn.execute('GRANT SELECT, UPDATE(subject_id) ON property_write_grants TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.set_property_write_access(uuid,uuid,text,timestamptz) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.correct_property(uuid,uuid,text,text) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.actor_has_live_write_grant(uuid,uuid) TO oydp_app')
        conn.execute('REVOKE ALL ON property_corrections FROM oydp_app')
        conn.execute('GRANT SELECT ON property_corrections TO oydp_app')
        conn.execute('REVOKE ALL ON property_audit_events FROM oydp_app')
        # Audit rows append only through SECURITY DEFINER helpers (never direct INSERT).
        conn.execute('GRANT SELECT ON property_audit_events TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.record_property_created_audit(uuid,uuid) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.record_document_quarantined_audit(uuid,uuid,uuid) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.record_diligence_audit(uuid,uuid,text) TO oydp_app')
        conn.execute('REVOKE ALL ON property_claims FROM oydp_app')
        # Claims are append-only through record_property_claim so source citations stay gated.
        conn.execute('GRANT SELECT ON property_claims TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.record_property_claim(uuid, uuid, text, uuid) TO oydp_app')
        conn.execute('REVOKE ALL ON property_documents FROM oydp_app')
        conn.execute('GRANT SELECT (id, tenant_id, property_id, created_by, media_type, byte_size, sha256, scan_state, created_at, scanned_at, claim_id, source_id, identifier_id) ON property_documents TO oydp_app')
        conn.execute('GRANT INSERT ON property_documents TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.record_document_scan(uuid,uuid,uuid,text,bytea) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.load_quarantined_document(uuid,uuid,uuid) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.load_document_ciphertext(uuid,uuid,uuid) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.attribute_property_document(uuid,uuid,uuid,uuid,uuid,uuid) TO oydp_app')
        # Trusted evidence is readable by the runtime role and writable only through the functions below.
        # The role cannot insert its own ledger rows or call the trigger and edit-check functions.
        conn.execute('REVOKE ALL ON property_identifiers, evidence_sources, professional_reviews, property_consents, tenant_audit_events, audit_ledger, evidence_conflict_dispositions, property_dedup_candidates, property_dedup_reviews, property_passport_versions, ownership_action_tasks, ownership_action_rules, ownership_action_rule_versions, property_participant_invitations, diligence_evidence_requests, diligence_evidence_submissions, diligence_evidence_request_reviews, transaction_cases, transaction_case_participants, transaction_case_comments, transaction_case_review_requests, transaction_case_offers, academy_lesson_progress, academy_exercise_attempts, academy_quiz_attempts, academy_completions, academy_certificates, property_correction_requests FROM oydp_app')
        conn.execute('GRANT SELECT ON property_identifiers, evidence_sources, professional_reviews, property_consents, tenant_audit_events, audit_ledger, evidence_conflict_dispositions, property_dedup_candidates, property_dedup_reviews, property_passport_versions, ownership_action_tasks, ownership_action_rules, ownership_action_rule_versions, diligence_evidence_requests, diligence_evidence_submissions, diligence_evidence_request_reviews, transaction_cases, transaction_case_participants, transaction_case_comments, transaction_case_review_requests, transaction_case_offers, academy_lesson_progress, academy_exercise_attempts, academy_quiz_attempts, academy_completions, academy_certificates, property_correction_requests TO oydp_app')
        conn.execute('REVOKE ALL ON notification_channel_preferences, ownership_action_reminder_rules, ownership_action_notifications FROM oydp_app')
        conn.execute('GRANT SELECT ON notification_channel_preferences, ownership_action_reminder_rules TO oydp_app')
        conn.execute('GRANT SELECT (id, tenant_id, property_id, task_id, rule_id, recipient_subject, channel, event_kind, dedupe_key, preview_text, status, scheduled_for, attempt_count, max_attempts, last_attempt_at, delivered_at, cancelled_at, cancel_reason, created_at) ON ownership_action_notifications TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.record_property_identifier(uuid,uuid,text,text,text) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.register_evidence_source(uuid,text,text,text) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.withdraw_evidence_source(uuid,uuid,text) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.record_professional_review(uuid,uuid,text,text,uuid,uuid,uuid,uuid) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.record_evidence_conflict_disposition(uuid,uuid,text,uuid,text,text) TO oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_evidence_conflict_disposition_rewrite() FROM oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.generate_property_dedup_candidates(uuid) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.record_property_dedup_review(uuid,uuid,text,text) TO oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_property_dedup_rewrite() FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_property_dedup_review_rewrite() FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_property_dedup_candidate_unsafe_update() FROM oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.request_property_correction(uuid,uuid,text,text,text) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.decide_property_correction(uuid,uuid,uuid,text,text) TO oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_property_correction_request_rewrite() FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_property_correction_request_unsafe_update() FROM oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.record_property_passport_version(uuid,uuid) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.ownership_action_visible_status(text,timestamptz) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.open_ownership_action_task(uuid,uuid,text,text,text,timestamptz,text) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.complete_ownership_action_task(uuid,uuid,uuid,text,uuid) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.cancel_ownership_action_task(uuid,uuid,uuid) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.create_ownership_action_rule_version(uuid,text,text,timestamptz,timestamptz,text,text,text,text,text,text) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.publish_ownership_action_rule_version(uuid,uuid) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.withdraw_ownership_action_rule_version(uuid,uuid,text) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.list_applicable_ownership_action_suggestions(uuid,uuid) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.accept_ownership_action_suggestion(uuid,uuid,uuid,text,text,timestamptz) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.ownership_action_region_supported(text) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.upsert_notification_channel_preference(uuid,text,boolean,smallint,smallint,text) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.enqueue_ownership_action_notifications(uuid,uuid,uuid) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.withdraw_ownership_action_reminder_rule(uuid,uuid) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.process_ownership_action_notification(uuid,uuid) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.retry_failed_ownership_action_notification(uuid,uuid) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.process_due_ownership_action_notifications(uuid,integer) TO oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public._cancel_ownership_action_notifications(uuid,uuid,text,text,text) FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public._notification_after_quiet_period(timestamptz,text,smallint,smallint) FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public._ownership_action_status_cancel_notifications() FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_notification_preference_rewrite() FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_reminder_rule_rewrite() FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_reminder_rule_unsafe_update() FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_notification_rewrite() FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_notification_unsafe_update() FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.actor_can_read_property(uuid,uuid) FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_property_passport_rewrite() FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_ownership_action_rewrite() FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_ownership_action_unsafe_update() FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_ownership_action_rule_rewrite() FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_ownership_action_rule_unsafe_update() FROM oydp_app')
        conn.execute('GRANT SELECT (id, tenant_id, property_id, invitee_subject, invited_by, permission_scope, participant_role, status, expires_at, created_at, responded_at, revoked_at) ON property_participant_invitations TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.create_property_invitation(uuid,uuid,text,text,text,bytea,timestamptz) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.accept_property_invitation(uuid,uuid,bytea) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.reject_property_invitation(uuid,uuid,bytea) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.revoke_property_invitation(uuid,uuid,uuid) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.open_diligence_evidence_request(uuid,uuid,uuid,text,text,text,timestamptz) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.submit_diligence_evidence(uuid,uuid,uuid,uuid,uuid,text) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.record_diligence_evidence_review(uuid,uuid,uuid,text,text,uuid,uuid,uuid) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.close_diligence_evidence_request(uuid,uuid,uuid) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.cancel_diligence_evidence_request(uuid,uuid,uuid) TO oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_invitation_rewrite() FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_invitation_unsafe_update() FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_evidence_request_rewrite() FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_evidence_request_unsafe_update() FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_evidence_submission_rewrite() FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_evidence_request_review_rewrite() FROM oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.complete_academy_lesson(uuid,text,text,text) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.record_academy_exercise_attempt(uuid,text,text,text,boolean,integer,integer) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.record_academy_quiz_attempt(uuid,text,text,integer,integer,text[],integer) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.issue_academy_completion(uuid,text,text,text[],integer) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.issue_academy_certificate(uuid,text,text,text,text,bytea,timestamptz) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.reissue_academy_certificate(uuid,uuid,text,bytea,text,timestamptz) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.verify_academy_certificate(text) TO oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_academy_rewrite() FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_academy_certificate_unsafe_update() FROM oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.case_actor_visibility(uuid,uuid,uuid) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.case_actor_can_manage(uuid,uuid,uuid) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.open_transaction_case(uuid,uuid,text,text,uuid) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.transition_transaction_case(uuid,uuid,uuid,text) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.invite_transaction_case_participant(uuid,uuid,uuid,text,text,text,bytea,timestamptz) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.revoke_transaction_case_participant(uuid,uuid,uuid,uuid) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.replace_transaction_case_participant(uuid,uuid,uuid,uuid,text,text,text,bytea,timestamptz) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.add_transaction_case_comment(uuid,uuid,uuid,uuid,text) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.open_transaction_case_review(uuid,uuid,uuid,text,text,text) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.complete_transaction_case_review(uuid,uuid,uuid,uuid,text,text) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.cancel_transaction_case_review(uuid,uuid,uuid,uuid) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.submit_transaction_case_offer(uuid,uuid,uuid,bigint,text,timestamptz,text,text,integer) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.counter_transaction_case_offer(uuid,uuid,uuid,uuid,bigint,text,timestamptz,text,text,integer) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.withdraw_transaction_case_offer(uuid,uuid,uuid,uuid,integer) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.accept_transaction_case_offer(uuid,uuid,uuid,uuid,integer) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.export_transaction_case_history(uuid,uuid,uuid) TO oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_transaction_case_rewrite() FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_transaction_case_unsafe_update() FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_case_participant_rewrite() FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_case_participant_unsafe_update() FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_case_comment_rewrite() FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_case_review_rewrite() FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_case_review_unsafe_update() FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_case_offer_rewrite() FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_case_offer_unsafe_update() FROM oydp_app')
        conn.execute('REVOKE ALL ON advisor_rules, advisor_answers, advisor_eval_cases, advisor_rollout_gates FROM oydp_app')
        conn.execute('GRANT SELECT ON advisor_rules, advisor_answers, advisor_eval_cases, advisor_rollout_gates TO oydp_app')
        conn.execute('SELECT pg_advisory_xact_lock(78653421)')
        conn.execute('GRANT EXECUTE ON FUNCTION public.draft_advisor_rule(uuid,text,text,text,text,text[],text[],text,text,text,text,text,text[],jsonb,timestamptz,timestamptz) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.submit_advisor_rule(uuid,uuid) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.review_advisor_rule(uuid,uuid,text) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.publish_advisor_rule(uuid,uuid) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.withdraw_advisor_rule(uuid,uuid,text) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.retrieve_approved_advisor_rules(uuid,text,text,text,text,integer) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.record_advisor_answer(uuid,uuid,text,text,text,text,bytea,text,text,text,text,uuid[],text[],jsonb,uuid[],uuid[],text,text,bytea,boolean,timestamptz) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.register_advisor_eval_case(uuid,text,text,text,text,text,text,text[],text) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.upsert_advisor_rollout_gates(uuid,numeric,numeric,numeric,numeric,integer) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.expand_advisor_rollout(uuid,numeric,numeric,numeric,numeric,integer) TO oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_advisor_rule_delete() FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_advisor_answer_rewrite() FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_advisor_eval_rewrite() FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public._advisor_require_writer(uuid) FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public._advisor_require_owner(uuid) FROM oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.record_property_consent(uuid,uuid,text) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.revoke_property_consent(uuid,uuid,text) TO oydp_app')
        conn.execute('GRANT EXECUTE ON FUNCTION public.authorize_property_export(uuid,uuid) TO oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.actor_can_edit_property(uuid,uuid) FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.ledger_row_must_match_outbox() FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.copy_property_audit() FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.copy_tenant_audit() FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.reject_ledger_rewrite() FROM oydp_app')
        conn.execute('REVOKE ALL ON audit_outbox FROM oydp_app')
        conn.execute('GRANT SELECT ON audit_outbox TO oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.enqueue_audit_outbox() FROM oydp_app')
        conn.execute('REVOKE ALL ON FUNCTION public.protect_delivered_audit() FROM oydp_app')
        conn.execute('REVOKE ALL ON diligence_requests, diligence_notes FROM oydp_app')
        conn.execute('GRANT SELECT, INSERT ON diligence_requests, diligence_notes TO oydp_app')
        conn.execute('GRANT UPDATE (status, closed_at) ON diligence_requests TO oydp_app')
        conn.execute("ALTER ROLE oydp_app SET search_path = public")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--provision-runtime', action='store_true')
    args = parser.parse_args()
    dsn = os.environ['MIGRATION_DATABASE_URL']
    print('Applied:', ', '.join(migrate(dsn)) or 'none')
    if args.provision_runtime:
        provision_runtime(dsn, os.environ['RUNTIME_DATABASE_PASSWORD'])
        print('Runtime role provisioned')
