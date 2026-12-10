-- E04 Living Property Passport: timeline, selective sharing, signed manifests, lifecycle.
-- Follows 030_spatialledger_gis.sql.
-- Signed manifests describe OYDP-held evidence only. Not a title certificate.

ALTER TABLE public.property_audit_events DROP CONSTRAINT property_audit_events_event_type_check;
ALTER TABLE public.property_audit_events ADD CONSTRAINT property_audit_events_event_type_check
 CHECK (event_type IN (
  'property.created','access.granted','access.revoked','claim.recorded','property.corrected',
  'write.granted','write.revoked','document.quarantined','document.scan_passed','document.scan_failed',
  'document.attributed',
  'identifier.recorded','identifier.conflict','review.recorded','consent.recorded','consent.revoked','packet.exported',
  'diligence.opened','diligence.noted','diligence.closed',
  'conflict.disposition_recorded',
  'dedup.candidate_recorded','dedup.review_recorded',
  'passport.version_recorded',
  'passport.share_created','passport.share_revoked','passport.manifest_signed','passport.share_retrieved',
  'passport.lifecycle_requested','passport.lifecycle_held','passport.lifecycle_completed',
  'passport.lifecycle_denied','passport.erasure_applied','passport.notification_recorded',
  'ownership_action.opened','ownership_action.completed','ownership_action.cancelled',
  'invitation.created','invitation.accepted','invitation.rejected','invitation.revoked',
  'evidence_request.opened','evidence_request.submitted','evidence_request.reviewed',
  'evidence_request.closed','evidence_request.cancelled',
  'case.opened','case.transitioned','case.closed','case.cancelled',
  'case_participant.added','case_participant.activated','case_participant.revoked',
  'case_participant.replaced','case_participant.expired',
  'case_comment.recorded',
  'case_review.requested','case_review.completed','case_review.cancelled',
  'case_offer.submitted','case_offer.countered','case_offer.withdrawn','case_offer.accepted','case_offer.expired',
  'case_history.exported',
  'correction.requested','correction.approved','correction.rejected',
  'spatial.location_recorded','spatial.layer_imported','spatial.feature_recorded','spatial.export_recorded'));

ALTER TABLE public.property_audit_events DROP CONSTRAINT access_audit_shape;
ALTER TABLE public.property_audit_events ADD CONSTRAINT access_audit_shape CHECK (
 (event_type = 'property.created' AND target_subject IS NULL AND access_expires_at IS NULL AND claim_id IS NULL AND correction_id IS NULL AND document_id IS NULL AND identifier_id IS NULL AND review_id IS NULL AND consent_id IS NULL)
 OR (event_type = 'access.granted' AND target_subject IS NOT NULL AND access_expires_at IS NOT NULL AND claim_id IS NULL AND correction_id IS NULL AND document_id IS NULL AND identifier_id IS NULL AND review_id IS NULL AND consent_id IS NULL)
 OR (event_type = 'access.revoked' AND target_subject IS NOT NULL AND access_expires_at IS NULL AND claim_id IS NULL AND correction_id IS NULL AND document_id IS NULL AND identifier_id IS NULL AND review_id IS NULL AND consent_id IS NULL)
 OR (event_type = 'claim.recorded' AND target_subject IS NULL AND access_expires_at IS NULL AND claim_id IS NOT NULL AND correction_id IS NULL AND document_id IS NULL AND identifier_id IS NULL AND review_id IS NULL AND consent_id IS NULL)
 OR (event_type = 'property.corrected' AND target_subject IS NULL AND access_expires_at IS NULL AND claim_id IS NULL AND correction_id IS NOT NULL AND document_id IS NULL AND identifier_id IS NULL AND review_id IS NULL AND consent_id IS NULL)
 OR (event_type = 'write.granted' AND target_subject IS NOT NULL AND access_expires_at IS NOT NULL AND claim_id IS NULL AND correction_id IS NULL AND document_id IS NULL AND identifier_id IS NULL AND review_id IS NULL AND consent_id IS NULL)
 OR (event_type = 'write.revoked' AND target_subject IS NOT NULL AND access_expires_at IS NULL AND claim_id IS NULL AND correction_id IS NULL AND document_id IS NULL AND identifier_id IS NULL AND review_id IS NULL AND consent_id IS NULL)
 OR (event_type IN ('document.quarantined','document.scan_passed','document.scan_failed','document.attributed') AND target_subject IS NULL AND access_expires_at IS NULL AND claim_id IS NULL AND correction_id IS NULL AND document_id IS NOT NULL AND identifier_id IS NULL AND review_id IS NULL AND consent_id IS NULL)
 OR (event_type IN ('identifier.recorded','identifier.conflict') AND target_subject IS NULL AND access_expires_at IS NULL AND claim_id IS NULL AND correction_id IS NULL AND document_id IS NULL AND identifier_id IS NOT NULL AND review_id IS NULL AND consent_id IS NULL)
 OR (event_type = 'review.recorded' AND target_subject IS NULL AND access_expires_at IS NULL AND claim_id IS NULL AND correction_id IS NULL AND document_id IS NULL AND identifier_id IS NULL AND review_id IS NOT NULL AND consent_id IS NULL)
 OR (event_type IN ('consent.recorded','consent.revoked','packet.exported','passport.version_recorded','case_history.exported') AND target_subject IS NULL AND access_expires_at IS NULL AND claim_id IS NULL AND correction_id IS NULL AND document_id IS NULL AND identifier_id IS NULL AND review_id IS NULL AND consent_id IS NOT NULL)
 OR (event_type IN (
      'diligence.opened','diligence.noted','diligence.closed','conflict.disposition_recorded',
      'dedup.candidate_recorded','dedup.review_recorded',
      'ownership_action.opened','ownership_action.completed','ownership_action.cancelled',
      'passport.manifest_signed','passport.lifecycle_requested','passport.lifecycle_held',
      'passport.lifecycle_completed','passport.lifecycle_denied','passport.erasure_applied',
      'passport.notification_recorded',
      'evidence_request.opened','evidence_request.submitted','evidence_request.reviewed',
      'evidence_request.closed','evidence_request.cancelled',
      'case.opened','case.transitioned','case.closed','case.cancelled',
      'case_comment.recorded',
      'case_review.requested','case_review.completed','case_review.cancelled',
      'case_offer.submitted','case_offer.countered','case_offer.withdrawn','case_offer.accepted','case_offer.expired',
      'correction.requested','correction.approved','correction.rejected',
      'spatial.location_recorded','spatial.layer_imported','spatial.feature_recorded','spatial.export_recorded')
     AND target_subject IS NULL AND access_expires_at IS NULL AND claim_id IS NULL AND correction_id IS NULL
     AND document_id IS NULL AND identifier_id IS NULL AND review_id IS NULL AND consent_id IS NULL)
 OR (event_type IN ('invitation.created','invitation.accepted','invitation.rejected','invitation.revoked',
                   'passport.share_created','passport.share_revoked','passport.share_retrieved',
                   'case_participant.added','case_participant.activated','case_participant.revoked',
                   'case_participant.replaced','case_participant.expired')
     AND target_subject IS NOT NULL AND access_expires_at IS NULL AND claim_id IS NULL AND correction_id IS NULL
     AND document_id IS NULL AND identifier_id IS NULL AND review_id IS NULL AND consent_id IS NULL)
);

-- ---------------------------------------------------------------------------
-- Selective shares (named recipient, field subset, purpose, validity, consent)
-- ---------------------------------------------------------------------------
CREATE TABLE public.property_passport_shares (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 property_id uuid NOT NULL,
 passport_version_id uuid NOT NULL,
 recipient_subject text NOT NULL CHECK (length(recipient_subject) BETWEEN 1 AND 255),
 purpose text NOT NULL CHECK (purpose IN (
  'diligence_review','lender_packet','professional_advice','owner_archive')),
 selected_fields text[] NOT NULL CHECK (
  cardinality(selected_fields) BETWEEN 1 AND 8
  AND selected_fields <@ ARRAY[
   'property_label','property_jurisdiction','claims','identifiers','reviews','documents','sources','scan_state'
  ]::text[]),
 selected_claim_ids uuid[] NOT NULL DEFAULT '{}'::uuid[],
 selected_identifier_ids uuid[] NOT NULL DEFAULT '{}'::uuid[],
 selected_review_ids uuid[] NOT NULL DEFAULT '{}'::uuid[],
 selected_document_ids uuid[] NOT NULL DEFAULT '{}'::uuid[],
 selected_source_ids uuid[] NOT NULL DEFAULT '{}'::uuid[],
 consent_id uuid NOT NULL,
 valid_from timestamptz NOT NULL DEFAULT clock_timestamp(),
 valid_until timestamptz NOT NULL,
 retrieval_token_hash bytea NOT NULL CHECK (octet_length(retrieval_token_hash) = 32),
 created_by text NOT NULL CHECK (length(created_by) BETWEEN 1 AND 255),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 revoked_at timestamptz,
 revoked_by text CHECK (revoked_by IS NULL OR length(revoked_by) BETWEEN 1 AND 255),
 retrieval_count integer NOT NULL DEFAULT 0 CHECK (retrieval_count >= 0),
 last_retrieved_at timestamptz,
 legal_ownership_asserted boolean NOT NULL DEFAULT false CHECK (legal_ownership_asserted = false),
 title_verified boolean NOT NULL DEFAULT false CHECK (title_verified = false),
 notice text NOT NULL DEFAULT
  'Selective passport share of OYDP-held evidence only. Not a title certificate; not independent legal ownership.'
  CHECK (length(notice) BETWEEN 1 AND 500),
 UNIQUE (tenant_id, id),
 UNIQUE (tenant_id, property_id, id),
 CHECK (valid_until > valid_from),
 CHECK (
  (revoked_at IS NULL AND revoked_by IS NULL)
  OR (revoked_at IS NOT NULL AND revoked_by IS NOT NULL)
 ),
 FOREIGN KEY (tenant_id, property_id) REFERENCES public.properties (tenant_id, id),
 FOREIGN KEY (tenant_id, passport_version_id) REFERENCES public.property_passport_versions (tenant_id, id),
 FOREIGN KEY (consent_id) REFERENCES public.property_consents (id)
);
CREATE INDEX property_passport_shares_page_idx
 ON public.property_passport_shares (tenant_id, property_id, created_at DESC, id DESC);
CREATE INDEX property_passport_shares_recipient_idx
 ON public.property_passport_shares (tenant_id, recipient_subject, created_at DESC);
ALTER TABLE public.property_passport_shares ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.property_passport_shares FORCE ROW LEVEL SECURITY;
CREATE POLICY property_passport_share_read ON public.property_passport_shares FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND EXISTS (
  SELECT 1 FROM public.properties p
  WHERE p.tenant_id = property_passport_shares.tenant_id
    AND p.id = property_passport_shares.property_id)
);
REVOKE ALL ON public.property_passport_shares FROM PUBLIC;

CREATE FUNCTION public.reject_passport_share_rewrite()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 RAISE EXCEPTION 'Passport shares are append-only except revoke/retrieve helpers' USING ERRCODE = '42501';
END $$;
REVOKE ALL ON FUNCTION public.reject_passport_share_rewrite() FROM PUBLIC;

CREATE FUNCTION public.reject_passport_share_unsafe_update()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 IF NEW.id IS DISTINCT FROM OLD.id
  OR NEW.tenant_id IS DISTINCT FROM OLD.tenant_id
  OR NEW.property_id IS DISTINCT FROM OLD.property_id
  OR NEW.passport_version_id IS DISTINCT FROM OLD.passport_version_id
  OR NEW.recipient_subject IS DISTINCT FROM OLD.recipient_subject
  OR NEW.purpose IS DISTINCT FROM OLD.purpose
  OR NEW.selected_fields IS DISTINCT FROM OLD.selected_fields
  OR NEW.selected_claim_ids IS DISTINCT FROM OLD.selected_claim_ids
  OR NEW.selected_identifier_ids IS DISTINCT FROM OLD.selected_identifier_ids
  OR NEW.selected_review_ids IS DISTINCT FROM OLD.selected_review_ids
  OR NEW.selected_document_ids IS DISTINCT FROM OLD.selected_document_ids
  OR NEW.selected_source_ids IS DISTINCT FROM OLD.selected_source_ids
  OR NEW.consent_id IS DISTINCT FROM OLD.consent_id
  OR NEW.valid_from IS DISTINCT FROM OLD.valid_from
  OR NEW.valid_until IS DISTINCT FROM OLD.valid_until
  OR NEW.retrieval_token_hash IS DISTINCT FROM OLD.retrieval_token_hash
  OR NEW.created_by IS DISTINCT FROM OLD.created_by
  OR NEW.created_at IS DISTINCT FROM OLD.created_at
  OR NEW.legal_ownership_asserted IS DISTINCT FROM false
  OR NEW.title_verified IS DISTINCT FROM false
  OR NEW.notice IS DISTINCT FROM OLD.notice THEN
  RAISE EXCEPTION 'Passport shares are append-only except revoke/retrieve helpers' USING ERRCODE = '42501';
 END IF;
 RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION public.reject_passport_share_unsafe_update() FROM PUBLIC;

CREATE TRIGGER property_passport_shares_guard_update
 BEFORE UPDATE ON public.property_passport_shares
 FOR EACH ROW EXECUTE FUNCTION public.reject_passport_share_unsafe_update();
CREATE TRIGGER property_passport_shares_no_delete
 BEFORE DELETE ON public.property_passport_shares
 FOR EACH ROW EXECUTE FUNCTION public.reject_passport_share_rewrite();
CREATE TRIGGER property_passport_shares_no_truncate
 BEFORE TRUNCATE ON public.property_passport_shares
 FOR EACH STATEMENT EXECUTE FUNCTION public.reject_passport_share_rewrite();

-- ---------------------------------------------------------------------------
-- Signed manifests (deterministic, versioned, key ID + digest + report date)
-- ---------------------------------------------------------------------------
CREATE TABLE public.property_passport_manifests (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 property_id uuid NOT NULL,
 share_id uuid NOT NULL,
 manifest_schema text NOT NULL DEFAULT 'oydp.passport.manifest.v1'
  CHECK (manifest_schema = 'oydp.passport.manifest.v1'),
 key_id text NOT NULL CHECK (length(btrim(key_id)) BETWEEN 1 AND 64),
 report_date date NOT NULL,
 canonical_json text NOT NULL CHECK (length(canonical_json) BETWEEN 1 AND 200000),
 digest bytea NOT NULL CHECK (octet_length(digest) = 32),
 signature bytea NOT NULL CHECK (octet_length(signature) BETWEEN 32 AND 128),
 verification_instructions text NOT NULL CHECK (length(verification_instructions) BETWEEN 1 AND 2000),
 evidence_scope text NOT NULL DEFAULT 'oydp_held_evidence'
  CHECK (evidence_scope = 'oydp_held_evidence'),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 legal_ownership_asserted boolean NOT NULL DEFAULT false CHECK (legal_ownership_asserted = false),
 title_verified boolean NOT NULL DEFAULT false CHECK (title_verified = false),
 notice text NOT NULL DEFAULT
  'Signed passport manifest of OYDP-held evidence references. Not a title certificate; not governmental attestation.'
  CHECK (length(notice) BETWEEN 1 AND 500),
 UNIQUE (tenant_id, id),
 UNIQUE (tenant_id, share_id),
 FOREIGN KEY (tenant_id, property_id) REFERENCES public.properties (tenant_id, id),
 FOREIGN KEY (tenant_id, property_id, share_id)
  REFERENCES public.property_passport_shares (tenant_id, property_id, id)
);
CREATE INDEX property_passport_manifests_page_idx
 ON public.property_passport_manifests (tenant_id, property_id, created_at DESC, id DESC);
ALTER TABLE public.property_passport_manifests ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.property_passport_manifests FORCE ROW LEVEL SECURITY;
CREATE POLICY property_passport_manifest_read ON public.property_passport_manifests FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND EXISTS (
  SELECT 1 FROM public.properties p
  WHERE p.tenant_id = property_passport_manifests.tenant_id
    AND p.id = property_passport_manifests.property_id)
);
REVOKE ALL ON public.property_passport_manifests FROM PUBLIC;

CREATE FUNCTION public.reject_passport_manifest_rewrite()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 RAISE EXCEPTION 'Passport manifests are append-only' USING ERRCODE = '42501';
END $$;
REVOKE ALL ON FUNCTION public.reject_passport_manifest_rewrite() FROM PUBLIC;

CREATE TRIGGER property_passport_manifests_no_update
 BEFORE UPDATE ON public.property_passport_manifests
 FOR EACH ROW EXECUTE FUNCTION public.reject_passport_manifest_rewrite();
CREATE TRIGGER property_passport_manifests_no_delete
 BEFORE DELETE ON public.property_passport_manifests
 FOR EACH ROW EXECUTE FUNCTION public.reject_passport_manifest_rewrite();
CREATE TRIGGER property_passport_manifests_no_truncate
 BEFORE TRUNCATE ON public.property_passport_manifests
 FOR EACH STATEMENT EXECUTE FUNCTION public.reject_passport_manifest_rewrite();

-- ---------------------------------------------------------------------------
-- Lifecycle requests (access / deletion / hold) + in-app notifications
-- ---------------------------------------------------------------------------
CREATE TABLE public.property_passport_lifecycle_requests (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 property_id uuid NOT NULL,
 request_kind text NOT NULL CHECK (request_kind IN ('access','deletion','hold')),
 status text NOT NULL DEFAULT 'open'
  CHECK (status IN ('open','held','completed','denied','cancelled')),
 reason text NOT NULL CHECK (length(btrim(reason)) BETWEEN 1 AND 2000),
 created_by text NOT NULL CHECK (length(created_by) BETWEEN 1 AND 255),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 hold_until timestamptz,
 decision_note text CHECK (decision_note IS NULL OR length(btrim(decision_note)) BETWEEN 1 AND 2000),
 decided_by text CHECK (decided_by IS NULL OR length(decided_by) BETWEEN 1 AND 255),
 decided_at timestamptz,
 active_shares_revoked integer CHECK (active_shares_revoked IS NULL OR active_shares_revoked >= 0),
 ciphertext_cleared integer CHECK (ciphertext_cleared IS NULL OR ciphertext_cleared >= 0),
 indices_retained boolean NOT NULL DEFAULT true CHECK (indices_retained = true),
 backup_policy text NOT NULL DEFAULT 'retain_encrypted_backup_until_policy_window'
  CHECK (backup_policy IN (
   'retain_encrypted_backup_until_policy_window',
   'no_eligible_erasure_under_hold',
   'erasure_applied_primary_store')),
 legal_ownership_asserted boolean NOT NULL DEFAULT false CHECK (legal_ownership_asserted = false),
 notice text NOT NULL DEFAULT
  'Passport data-rights request only. Not a title change; erasure follows policy and legal holds.'
  CHECK (length(notice) BETWEEN 1 AND 500),
 UNIQUE (tenant_id, id),
 UNIQUE (tenant_id, property_id, id),
 CHECK (
  (status = 'open' AND decided_at IS NULL AND decided_by IS NULL)
  OR (status = 'held' AND hold_until IS NOT NULL)
  OR (status IN ('completed','denied','cancelled') AND decided_at IS NOT NULL AND decided_by IS NOT NULL)
 ),
 FOREIGN KEY (tenant_id, property_id) REFERENCES public.properties (tenant_id, id)
);
CREATE INDEX property_passport_lifecycle_page_idx
 ON public.property_passport_lifecycle_requests (tenant_id, property_id, created_at DESC, id DESC);
ALTER TABLE public.property_passport_lifecycle_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.property_passport_lifecycle_requests FORCE ROW LEVEL SECURITY;
CREATE POLICY property_passport_lifecycle_read ON public.property_passport_lifecycle_requests FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND EXISTS (
  SELECT 1 FROM public.properties p
  WHERE p.tenant_id = property_passport_lifecycle_requests.tenant_id
    AND p.id = property_passport_lifecycle_requests.property_id)
);
REVOKE ALL ON public.property_passport_lifecycle_requests FROM PUBLIC;

CREATE FUNCTION public.reject_passport_lifecycle_rewrite()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 RAISE EXCEPTION 'Passport lifecycle requests are append-only except status helpers' USING ERRCODE = '42501';
END $$;
REVOKE ALL ON FUNCTION public.reject_passport_lifecycle_rewrite() FROM PUBLIC;

CREATE FUNCTION public.reject_passport_lifecycle_unsafe_update()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 IF NEW.id IS DISTINCT FROM OLD.id
  OR NEW.tenant_id IS DISTINCT FROM OLD.tenant_id
  OR NEW.property_id IS DISTINCT FROM OLD.property_id
  OR NEW.request_kind IS DISTINCT FROM OLD.request_kind
  OR NEW.reason IS DISTINCT FROM OLD.reason
  OR NEW.created_by IS DISTINCT FROM OLD.created_by
  OR NEW.created_at IS DISTINCT FROM OLD.created_at
  OR NEW.indices_retained IS DISTINCT FROM true
  OR NEW.legal_ownership_asserted IS DISTINCT FROM false
  OR NEW.notice IS DISTINCT FROM OLD.notice THEN
  RAISE EXCEPTION 'Passport lifecycle requests are append-only except status helpers' USING ERRCODE = '42501';
 END IF;
 RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION public.reject_passport_lifecycle_unsafe_update() FROM PUBLIC;

CREATE TRIGGER property_passport_lifecycle_guard_update
 BEFORE UPDATE ON public.property_passport_lifecycle_requests
 FOR EACH ROW EXECUTE FUNCTION public.reject_passport_lifecycle_unsafe_update();
CREATE TRIGGER property_passport_lifecycle_no_delete
 BEFORE DELETE ON public.property_passport_lifecycle_requests
 FOR EACH ROW EXECUTE FUNCTION public.reject_passport_lifecycle_rewrite();
CREATE TRIGGER property_passport_lifecycle_no_truncate
 BEFORE TRUNCATE ON public.property_passport_lifecycle_requests
 FOR EACH STATEMENT EXECUTE FUNCTION public.reject_passport_lifecycle_rewrite();

CREATE TABLE public.property_passport_notifications (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 property_id uuid NOT NULL,
 audience_subject text NOT NULL CHECK (length(audience_subject) BETWEEN 1 AND 255),
 event_kind text NOT NULL CHECK (event_kind IN (
  'share_created','share_revoked','lifecycle_requested','lifecycle_held',
  'lifecycle_completed','lifecycle_denied','erasure_applied')),
 body text NOT NULL CHECK (length(btrim(body)) BETWEEN 1 AND 2000),
 share_id uuid,
 lifecycle_request_id uuid,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 read_at timestamptz,
 UNIQUE (tenant_id, id),
 FOREIGN KEY (tenant_id, property_id) REFERENCES public.properties (tenant_id, id),
 FOREIGN KEY (tenant_id, property_id, share_id)
  REFERENCES public.property_passport_shares (tenant_id, property_id, id),
 FOREIGN KEY (tenant_id, property_id, lifecycle_request_id)
  REFERENCES public.property_passport_lifecycle_requests (tenant_id, property_id, id)
);
CREATE INDEX property_passport_notifications_page_idx
 ON public.property_passport_notifications (tenant_id, audience_subject, created_at DESC, id DESC);
ALTER TABLE public.property_passport_notifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.property_passport_notifications FORCE ROW LEVEL SECURITY;
CREATE POLICY property_passport_notification_read ON public.property_passport_notifications FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND audience_subject = nullif(current_setting('app.subject_id', true), '')
);
REVOKE ALL ON public.property_passport_notifications FROM PUBLIC;

CREATE FUNCTION public.reject_passport_notification_rewrite()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 RAISE EXCEPTION 'Passport notifications are append-only except read markers' USING ERRCODE = '42501';
END $$;
REVOKE ALL ON FUNCTION public.reject_passport_notification_rewrite() FROM PUBLIC;

CREATE FUNCTION public.reject_passport_notification_unsafe_update()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 IF NEW.id IS DISTINCT FROM OLD.id
  OR NEW.tenant_id IS DISTINCT FROM OLD.tenant_id
  OR NEW.property_id IS DISTINCT FROM OLD.property_id
  OR NEW.audience_subject IS DISTINCT FROM OLD.audience_subject
  OR NEW.event_kind IS DISTINCT FROM OLD.event_kind
  OR NEW.body IS DISTINCT FROM OLD.body
  OR NEW.share_id IS DISTINCT FROM OLD.share_id
  OR NEW.lifecycle_request_id IS DISTINCT FROM OLD.lifecycle_request_id
  OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
  RAISE EXCEPTION 'Passport notifications are append-only except read markers' USING ERRCODE = '42501';
 END IF;
 RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION public.reject_passport_notification_unsafe_update() FROM PUBLIC;

CREATE TRIGGER property_passport_notifications_guard_update
 BEFORE UPDATE ON public.property_passport_notifications
 FOR EACH ROW EXECUTE FUNCTION public.reject_passport_notification_unsafe_update();
CREATE TRIGGER property_passport_notifications_no_delete
 BEFORE DELETE ON public.property_passport_notifications
 FOR EACH ROW EXECUTE FUNCTION public.reject_passport_notification_rewrite();
CREATE TRIGGER property_passport_notifications_no_truncate
 BEFORE TRUNCATE ON public.property_passport_notifications
 FOR EACH STATEMENT EXECUTE FUNCTION public.reject_passport_notification_rewrite();

-- Primary-store erasure marker. Sealed bytes are overwritten; metadata indices remain.
ALTER TABLE public.property_documents
 ADD COLUMN IF NOT EXISTS ciphertext_erased_at timestamptz;

-- ---------------------------------------------------------------------------
-- Helpers
-- ---------------------------------------------------------------------------
CREATE FUNCTION public._notify_passport(
  t uuid, p uuid, audience text, kind text, body text, share uuid, life uuid)
 RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
 nid uuid;
BEGIN
 INSERT INTO public.property_passport_notifications(
  tenant_id, property_id, audience_subject, event_kind, body, share_id, lifecycle_request_id)
 VALUES (t, p, audience, kind, body, share, life)
 RETURNING id INTO nid;
 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type)
 VALUES (t, p, nullif(current_setting('app.subject_id', true), ''), 'passport.notification_recorded');
 RETURN nid;
END $$;
REVOKE ALL ON FUNCTION public._notify_passport(uuid, uuid, text, text, text, uuid, uuid) FROM PUBLIC;

CREATE FUNCTION public.create_passport_share(
  t uuid, p uuid, version_id uuid, recipient text, share_purpose text,
  fields text[], claim_ids uuid[], identifier_ids uuid[], review_ids uuid[],
  document_ids uuid[], source_ids uuid[], share_valid_until timestamptz, token_hash bytea)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, passport_version_id uuid,
  recipient_subject text, purpose text, selected_fields text[],
  selected_claim_ids uuid[], selected_identifier_ids uuid[], selected_review_ids uuid[],
  selected_document_ids uuid[], selected_source_ids uuid[],
  consent_id uuid, valid_from timestamptz, valid_until timestamptz,
  created_by text, created_at timestamptz, revoked_at timestamptz, revoked_by text,
  retrieval_count integer, last_retrieved_at timestamptz,
  legal_ownership_asserted boolean, title_verified boolean, notice text)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 consent uuid;
 snap record;
 new_id uuid;
BEGIN
 recipient := nullif(btrim(recipient), '');
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR p IS NULL OR version_id IS NULL OR recipient IS NULL OR length(recipient) NOT BETWEEN 1 AND 255
  OR share_purpose IS NULL OR share_purpose NOT IN ('diligence_review','lender_packet','professional_advice','owner_archive')
  OR fields IS NULL OR cardinality(fields) < 1
  OR NOT (fields <@ ARRAY[
   'property_label','property_jurisdiction','claims','identifiers','reviews','documents','sources','scan_state'
  ]::text[])
  OR token_hash IS NULL OR octet_length(token_hash) <> 32
  OR share_valid_until IS NULL OR share_valid_until <= clock_timestamp()
  OR share_valid_until > clock_timestamp() + interval '90 days'
  OR recipient = actor THEN
  RAISE EXCEPTION 'Invalid passport share' USING ERRCODE = '22023';
 END IF;
 PERFORM 1 FROM public.tenant_memberships
  WHERE tenant_id = t AND subject_id = actor AND role IN ('owner','editor') FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 PERFORM 1 FROM public.properties
  WHERE tenant_id = t AND id = p AND created_by = actor FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 PERFORM 1 FROM public.tenant_memberships
  WHERE tenant_id = t AND subject_id = recipient FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 -- Block new shares while an active hold exists.
 PERFORM 1 FROM public.property_passport_lifecycle_requests lr
  WHERE lr.tenant_id = t AND lr.property_id = p AND lr.request_kind = 'hold'
    AND lr.status IN ('open','held')
    AND (lr.hold_until IS NULL OR lr.hold_until > clock_timestamp())
  FOR SHARE;
 IF FOUND THEN
  RAISE EXCEPTION 'Passport hold active' USING ERRCODE = '22023';
 END IF;
 SELECT c.id INTO consent FROM public.property_consents c
  WHERE c.tenant_id = t AND c.property_id = p AND c.purpose = 'passport_export' AND c.revoked_at IS NULL
  FOR SHARE;
 IF consent IS NULL THEN
  RAISE EXCEPTION 'Export consent required' USING ERRCODE = '22023';
 END IF;
 SELECT v.* INTO snap FROM public.property_passport_versions v
  WHERE v.tenant_id = t AND v.property_id = p AND v.id = version_id FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 claim_ids := COALESCE(claim_ids, '{}'::uuid[]);
 identifier_ids := COALESCE(identifier_ids, '{}'::uuid[]);
 review_ids := COALESCE(review_ids, '{}'::uuid[]);
 document_ids := COALESCE(document_ids, '{}'::uuid[]);
 source_ids := COALESCE(source_ids, '{}'::uuid[]);
 IF claim_ids <@ snap.claim_ids IS NOT TRUE
  OR identifier_ids <@ snap.identifier_ids IS NOT TRUE
  OR review_ids <@ snap.review_ids IS NOT TRUE
  OR document_ids <@ snap.document_ids IS NOT TRUE
  OR source_ids <@ snap.source_ids IS NOT TRUE THEN
  RAISE EXCEPTION 'Invalid passport share' USING ERRCODE = '22023';
 END IF;
 IF ('claims' = ANY(fields) AND cardinality(claim_ids) = 0)
  OR ('identifiers' = ANY(fields) AND cardinality(identifier_ids) = 0)
  OR ('reviews' = ANY(fields) AND cardinality(review_ids) = 0)
  OR ('documents' = ANY(fields) AND cardinality(document_ids) = 0)
  OR ('sources' = ANY(fields) AND cardinality(source_ids) = 0) THEN
  RAISE EXCEPTION 'Invalid passport share' USING ERRCODE = '22023';
 END IF;

 PERFORM pg_advisory_xact_lock(hashtextextended(t::text || '/passport-share/' || p::text, 0));
 INSERT INTO public.property_passport_shares (
  tenant_id, property_id, passport_version_id, recipient_subject, purpose, selected_fields,
  selected_claim_ids, selected_identifier_ids, selected_review_ids, selected_document_ids,
  selected_source_ids, consent_id, valid_until, retrieval_token_hash, created_by)
 VALUES (
  t, p, version_id, recipient, share_purpose, fields,
  claim_ids, identifier_ids, review_ids, document_ids, source_ids,
  consent, share_valid_until, token_hash, actor)
 RETURNING property_passport_shares.id INTO new_id;

 INSERT INTO public.property_audit_events (
  tenant_id, property_id, actor_subject, event_type, target_subject)
 VALUES (t, p, actor, 'passport.share_created', recipient);

 PERFORM public._notify_passport(
  t, p, recipient, 'share_created',
  'A selective living-property-passport share was created for you.',
  new_id, NULL);
 PERFORM public._notify_passport(
  t, p, actor, 'share_created',
  'You created a selective living-property-passport share.',
  new_id, NULL);

 RETURN QUERY SELECT s.id, s.tenant_id, s.property_id, s.passport_version_id,
  s.recipient_subject, s.purpose, s.selected_fields,
  s.selected_claim_ids, s.selected_identifier_ids, s.selected_review_ids,
  s.selected_document_ids, s.selected_source_ids,
  s.consent_id, s.valid_from, s.valid_until,
  s.created_by, s.created_at, s.revoked_at, s.revoked_by,
  s.retrieval_count, s.last_retrieved_at, false, false, s.notice
  FROM public.property_passport_shares s WHERE s.id = new_id;
END $$;
REVOKE ALL ON FUNCTION public.create_passport_share(
 uuid, uuid, uuid, text, text, text[], uuid[], uuid[], uuid[], uuid[], uuid[], timestamptz, bytea) FROM PUBLIC;

CREATE FUNCTION public.record_passport_manifest(
  t uuid, p uuid, target_share uuid, signing_key text, report_on date,
  canonical text, digest_bytes bytea, signature_bytes bytea, instructions text)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, share_id uuid, manifest_schema text,
  key_id text, report_date date, canonical_json text, digest bytea, signature bytea,
  verification_instructions text, evidence_scope text, created_at timestamptz,
  legal_ownership_asserted boolean, title_verified boolean, notice text)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 new_id uuid;
BEGIN
 signing_key := nullif(btrim(signing_key), '');
 instructions := nullif(btrim(instructions), '');
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR p IS NULL OR target_share IS NULL OR signing_key IS NULL OR length(signing_key) NOT BETWEEN 1 AND 64
  OR report_on IS NULL OR canonical IS NULL OR length(canonical) NOT BETWEEN 1 AND 200000
  OR digest_bytes IS NULL OR octet_length(digest_bytes) <> 32
  OR signature_bytes IS NULL OR octet_length(signature_bytes) NOT BETWEEN 32 AND 128
  OR instructions IS NULL OR length(instructions) NOT BETWEEN 1 AND 2000 THEN
  RAISE EXCEPTION 'Invalid passport manifest' USING ERRCODE = '22023';
 END IF;
 PERFORM 1 FROM public.tenant_memberships
  WHERE tenant_id = t AND subject_id = actor AND role IN ('owner','editor') FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 PERFORM 1 FROM public.property_passport_shares s
  WHERE s.tenant_id = t AND s.property_id = p AND s.id = target_share
    AND s.created_by = actor AND s.revoked_at IS NULL
  FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 INSERT INTO public.property_passport_manifests (
  tenant_id, property_id, share_id, key_id, report_date, canonical_json, digest, signature,
  verification_instructions)
 VALUES (t, p, target_share, signing_key, report_on, canonical, digest_bytes, signature_bytes, instructions)
 RETURNING property_passport_manifests.id INTO new_id;
 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type)
 VALUES (t, p, actor, 'passport.manifest_signed');
 RETURN QUERY SELECT m.id, m.tenant_id, m.property_id, m.share_id, m.manifest_schema,
  m.key_id, m.report_date, m.canonical_json, m.digest, m.signature,
  m.verification_instructions, m.evidence_scope, m.created_at, false, false, m.notice
  FROM public.property_passport_manifests m WHERE m.id = new_id;
END $$;
REVOKE ALL ON FUNCTION public.record_passport_manifest(
 uuid, uuid, uuid, text, date, text, bytea, bytea, text) FROM PUBLIC;

CREATE FUNCTION public.revoke_passport_share(t uuid, p uuid, share_id uuid)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, passport_version_id uuid,
  recipient_subject text, purpose text, selected_fields text[],
  selected_claim_ids uuid[], selected_identifier_ids uuid[], selected_review_ids uuid[],
  selected_document_ids uuid[], selected_source_ids uuid[],
  consent_id uuid, valid_from timestamptz, valid_until timestamptz,
  created_by text, created_at timestamptz, revoked_at timestamptz, revoked_by text,
  retrieval_count integer, last_retrieved_at timestamptz,
  legal_ownership_asserted boolean, title_verified boolean, notice text)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 recip text;
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR p IS NULL OR share_id IS NULL THEN
  RAISE EXCEPTION 'Invalid passport share' USING ERRCODE = '22023';
 END IF;
 PERFORM 1 FROM public.tenant_memberships
  WHERE tenant_id = t AND subject_id = actor AND role IN ('owner','editor') FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 PERFORM 1 FROM public.properties
  WHERE tenant_id = t AND id = p AND created_by = actor FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 UPDATE public.property_passport_shares s
  SET revoked_at = clock_timestamp(), revoked_by = actor
  WHERE s.tenant_id = t AND s.property_id = p AND s.id = share_id AND s.revoked_at IS NULL
  RETURNING s.recipient_subject INTO recip;
 IF recip IS NULL THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 INSERT INTO public.property_audit_events (
  tenant_id, property_id, actor_subject, event_type, target_subject)
 VALUES (t, p, actor, 'passport.share_revoked', recip);
 PERFORM public._notify_passport(
  t, p, recip, 'share_revoked',
  'A selective living-property-passport share was revoked. Fresh retrieval is blocked; prior exports are not re-issued.',
  share_id, NULL);
 PERFORM public._notify_passport(
  t, p, actor, 'share_revoked',
  'You revoked a selective living-property-passport share.',
  share_id, NULL);
 RETURN QUERY SELECT s.id, s.tenant_id, s.property_id, s.passport_version_id,
  s.recipient_subject, s.purpose, s.selected_fields,
  s.selected_claim_ids, s.selected_identifier_ids, s.selected_review_ids,
  s.selected_document_ids, s.selected_source_ids,
  s.consent_id, s.valid_from, s.valid_until,
  s.created_by, s.created_at, s.revoked_at, s.revoked_by,
  s.retrieval_count, s.last_retrieved_at, false, false, s.notice
  FROM public.property_passport_shares s WHERE s.id = share_id;
END $$;
REVOKE ALL ON FUNCTION public.revoke_passport_share(uuid, uuid, uuid) FROM PUBLIC;

CREATE FUNCTION public.retrieve_passport_share(t uuid, share_id uuid, token_hash bytea)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, passport_version_id uuid,
  recipient_subject text, purpose text, selected_fields text[],
  selected_claim_ids uuid[], selected_identifier_ids uuid[], selected_review_ids uuid[],
  selected_document_ids uuid[], selected_source_ids uuid[],
  consent_id uuid, valid_from timestamptz, valid_until timestamptz,
  created_by text, created_at timestamptz, revoked_at timestamptz, revoked_by text,
  retrieval_count integer, last_retrieved_at timestamptz,
  legal_ownership_asserted boolean, title_verified boolean, notice text)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 prop uuid;
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR share_id IS NULL OR token_hash IS NULL OR octet_length(token_hash) <> 32 THEN
  RAISE EXCEPTION 'Invalid passport share' USING ERRCODE = '22023';
 END IF;
 PERFORM 1 FROM public.tenant_memberships
  WHERE tenant_id = t AND subject_id = actor FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 UPDATE public.property_passport_shares s
  SET retrieval_count = s.retrieval_count + 1,
      last_retrieved_at = clock_timestamp()
  WHERE s.tenant_id = t AND s.id = share_id
    AND s.recipient_subject = actor
    AND s.retrieval_token_hash = token_hash
    AND s.revoked_at IS NULL
    AND s.valid_until > clock_timestamp()
    AND s.valid_from <= clock_timestamp()
  RETURNING s.property_id INTO prop;
 IF prop IS NULL THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 INSERT INTO public.property_audit_events (
  tenant_id, property_id, actor_subject, event_type, target_subject)
 VALUES (t, prop, actor, 'passport.share_retrieved', actor);
 RETURN QUERY SELECT s.id, s.tenant_id, s.property_id, s.passport_version_id,
  s.recipient_subject, s.purpose, s.selected_fields,
  s.selected_claim_ids, s.selected_identifier_ids, s.selected_review_ids,
  s.selected_document_ids, s.selected_source_ids,
  s.consent_id, s.valid_from, s.valid_until,
  s.created_by, s.created_at, s.revoked_at, s.revoked_by,
  s.retrieval_count, s.last_retrieved_at, false, false, s.notice
  FROM public.property_passport_shares s WHERE s.id = share_id;
END $$;
REVOKE ALL ON FUNCTION public.retrieve_passport_share(uuid, uuid, bytea) FROM PUBLIC;

CREATE FUNCTION public.open_passport_lifecycle_request(
  t uuid, p uuid, kind text, reason_text text, hold_ends timestamptz)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, request_kind text, status text, reason text,
  created_by text, created_at timestamptz, hold_until timestamptz, decision_note text,
  decided_by text, decided_at timestamptz, active_shares_revoked integer,
  ciphertext_cleared integer, indices_retained boolean, backup_policy text,
  legal_ownership_asserted boolean, notice text)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 new_id uuid;
 initial_status text;
 audit_type text;
 notify_kind text;
BEGIN
 reason_text := nullif(btrim(reason_text), '');
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR p IS NULL OR kind IS NULL OR kind NOT IN ('access','deletion','hold')
  OR reason_text IS NULL OR length(reason_text) NOT BETWEEN 1 AND 2000 THEN
  RAISE EXCEPTION 'Invalid passport lifecycle request' USING ERRCODE = '22023';
 END IF;
 IF kind = 'hold' AND (hold_ends IS NULL OR hold_ends <= clock_timestamp()) THEN
  RAISE EXCEPTION 'Invalid passport lifecycle request' USING ERRCODE = '22023';
 END IF;
 IF kind <> 'hold' AND hold_ends IS NOT NULL THEN
  RAISE EXCEPTION 'Invalid passport lifecycle request' USING ERRCODE = '22023';
 END IF;
 PERFORM 1 FROM public.tenant_memberships
  WHERE tenant_id = t AND subject_id = actor AND role IN ('owner','editor') FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 PERFORM 1 FROM public.properties
  WHERE tenant_id = t AND id = p AND created_by = actor FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 initial_status := CASE WHEN kind = 'hold' THEN 'held' ELSE 'open' END;
 audit_type := CASE WHEN kind = 'hold' THEN 'passport.lifecycle_held' ELSE 'passport.lifecycle_requested' END;
 notify_kind := CASE WHEN kind = 'hold' THEN 'lifecycle_held' ELSE 'lifecycle_requested' END;
 INSERT INTO public.property_passport_lifecycle_requests (
  tenant_id, property_id, request_kind, status, reason, created_by, hold_until,
  backup_policy)
 VALUES (
  t, p, kind, initial_status, reason_text, actor, hold_ends,
  CASE WHEN kind = 'hold' THEN 'no_eligible_erasure_under_hold'
       ELSE 'retain_encrypted_backup_until_policy_window' END)
 RETURNING property_passport_lifecycle_requests.id INTO new_id;
 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type)
 VALUES (t, p, actor, audit_type);
 PERFORM public._notify_passport(
  t, p, actor, notify_kind,
  'Passport lifecycle request recorded: ' || kind || '.',
  NULL, new_id);
 RETURN QUERY SELECT r.id, r.tenant_id, r.property_id, r.request_kind, r.status, r.reason,
  r.created_by, r.created_at, r.hold_until, r.decision_note, r.decided_by, r.decided_at,
  r.active_shares_revoked, r.ciphertext_cleared, r.indices_retained, r.backup_policy,
  false, r.notice
  FROM public.property_passport_lifecycle_requests r WHERE r.id = new_id;
END $$;
REVOKE ALL ON FUNCTION public.open_passport_lifecycle_request(uuid, uuid, text, text, timestamptz) FROM PUBLIC;

CREATE FUNCTION public.decide_passport_lifecycle_request(
  t uuid, p uuid, request_id uuid, decision text, note_text text)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, request_kind text, status text, reason text,
  created_by text, created_at timestamptz, hold_until timestamptz, decision_note text,
  decided_by text, decided_at timestamptz, active_shares_revoked integer,
  ciphertext_cleared integer, indices_retained boolean, backup_policy text,
  legal_ownership_asserted boolean, notice text)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 req record;
 revoked_count integer := 0;
 cleared_count integer := 0;
 active_hold boolean := false;
 audit_type text;
 notify_kind text;
 policy text;
 cleaned_note text;
BEGIN
 cleaned_note := nullif(btrim(note_text), '');
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR p IS NULL OR request_id IS NULL
  OR decision IS NULL OR decision NOT IN ('complete','deny','cancel')
  OR cleaned_note IS NULL OR length(cleaned_note) NOT BETWEEN 1 AND 2000 THEN
  RAISE EXCEPTION 'Invalid passport lifecycle request' USING ERRCODE = '22023';
 END IF;
 PERFORM 1 FROM public.tenant_memberships
  WHERE tenant_id = t AND subject_id = actor AND role IN ('owner','editor') FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 PERFORM 1 FROM public.properties
  WHERE tenant_id = t AND id = p AND created_by = actor FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 SELECT * INTO req FROM public.property_passport_lifecycle_requests r
  WHERE r.tenant_id = t AND r.property_id = p AND r.id = request_id
    AND r.status IN ('open','held')
  FOR UPDATE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;

 IF decision = 'complete' AND req.request_kind = 'deletion' THEN
  SELECT EXISTS (
   SELECT 1 FROM public.property_passport_lifecycle_requests h
   WHERE h.tenant_id = t AND h.property_id = p AND h.request_kind = 'hold'
     AND h.status IN ('open','held')
     AND (h.hold_until IS NULL OR h.hold_until > clock_timestamp())
     AND h.id IS DISTINCT FROM request_id
  ) INTO active_hold;
  IF active_hold THEN
   RAISE EXCEPTION 'Passport hold active' USING ERRCODE = '22023';
  END IF;
  UPDATE public.property_passport_shares s
   SET revoked_at = COALESCE(s.revoked_at, clock_timestamp()),
       revoked_by = COALESCE(s.revoked_by, actor)
   WHERE s.tenant_id = t AND s.property_id = p AND s.revoked_at IS NULL;
  GET DIAGNOSTICS revoked_count = ROW_COUNT;
  -- Eligible erasure: overwrite sealed bytes for quarantined/failed docs only; keep indices.
  UPDATE public.property_documents d
   SET ciphertext = decode(rpad('', 34, '0'), 'hex'),
       nonce = decode(rpad('', 24, '0'), 'hex'),
       ciphertext_erased_at = clock_timestamp()
   WHERE d.tenant_id = t AND d.property_id = p
     AND d.scan_state IN ('quarantined','fail')
     AND d.ciphertext_erased_at IS NULL;
  GET DIAGNOSTICS cleared_count = ROW_COUNT;
  policy := 'erasure_applied_primary_store';
  audit_type := 'passport.erasure_applied';
  notify_kind := 'erasure_applied';
 ELSIF decision = 'complete' THEN
  policy := req.backup_policy;
  audit_type := 'passport.lifecycle_completed';
  notify_kind := 'lifecycle_completed';
 ELSIF decision = 'deny' THEN
  policy := req.backup_policy;
  audit_type := 'passport.lifecycle_denied';
  notify_kind := 'lifecycle_denied';
 ELSE
  policy := req.backup_policy;
  audit_type := 'passport.lifecycle_completed';
  notify_kind := 'lifecycle_completed';
 END IF;

 UPDATE public.property_passport_lifecycle_requests r
  SET status = CASE
        WHEN decision = 'complete' THEN 'completed'
        WHEN decision = 'deny' THEN 'denied'
        ELSE 'cancelled' END,
      decision_note = cleaned_note,
      decided_by = actor,
      decided_at = clock_timestamp(),
      active_shares_revoked = CASE WHEN decision = 'complete' AND req.request_kind = 'deletion'
                                   THEN revoked_count ELSE r.active_shares_revoked END,
      ciphertext_cleared = CASE WHEN decision = 'complete' AND req.request_kind = 'deletion'
                                THEN cleared_count ELSE r.ciphertext_cleared END,
      backup_policy = policy
  WHERE r.id = request_id;

 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type)
 VALUES (t, p, actor, audit_type);
 IF decision = 'complete' AND req.request_kind = 'deletion' THEN
  INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type)
  VALUES (t, p, actor, 'passport.lifecycle_completed');
 END IF;
 PERFORM public._notify_passport(
  t, p, actor, notify_kind,
  'Passport lifecycle decision: ' || decision || ' for ' || req.request_kind || '.',
  NULL, request_id);

 RETURN QUERY SELECT r.id, r.tenant_id, r.property_id, r.request_kind, r.status, r.reason,
  r.created_by, r.created_at, r.hold_until, r.decision_note, r.decided_by, r.decided_at,
  r.active_shares_revoked, r.ciphertext_cleared, r.indices_retained, r.backup_policy,
  false, r.notice
  FROM public.property_passport_lifecycle_requests r WHERE r.id = request_id;
END $$;
REVOKE ALL ON FUNCTION public.decide_passport_lifecycle_request(uuid, uuid, uuid, text, text) FROM PUBLIC;

CREATE FUNCTION public.mark_passport_notification_read(t uuid, note_id uuid)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, audience_subject text, event_kind text,
  body text, share_id uuid, lifecycle_request_id uuid, created_at timestamptz, read_at timestamptz)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR note_id IS NULL THEN
  RAISE EXCEPTION 'Invalid request' USING ERRCODE = '22023';
 END IF;
 UPDATE public.property_passport_notifications n
  SET read_at = COALESCE(n.read_at, clock_timestamp())
  WHERE n.tenant_id = t AND n.id = note_id AND n.audience_subject = actor
  RETURNING n.id INTO note_id;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 RETURN QUERY SELECT n.id, n.tenant_id, n.property_id, n.audience_subject, n.event_kind,
  n.body, n.share_id, n.lifecycle_request_id, n.created_at, n.read_at
  FROM public.property_passport_notifications n WHERE n.id = note_id;
END $$;
REVOKE ALL ON FUNCTION public.mark_passport_notification_read(uuid, uuid) FROM PUBLIC;

CREATE FUNCTION public.read_passport_share_package(t uuid, share_id uuid)
 RETURNS TABLE (
  property_label text, property_jurisdiction text,
  claims jsonb, identifiers jsonb, reviews jsonb, documents jsonb, sources jsonb,
  manifest jsonb)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 share record;
 version record;
 fields text[];
 manifest_row record;
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL OR share_id IS NULL THEN
  RAISE EXCEPTION 'Invalid passport share' USING ERRCODE = '22023';
 END IF;
 SELECT s.* INTO share FROM public.property_passport_shares s
  WHERE s.tenant_id = t AND s.id = share_id AND s.recipient_subject = actor
  FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 SELECT v.* INTO version FROM public.property_passport_versions v
  WHERE v.tenant_id = t AND v.id = share.passport_version_id;
 SELECT m.* INTO manifest_row FROM public.property_passport_manifests m
  WHERE m.tenant_id = t AND m.share_id = share.id;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 fields := share.selected_fields;
 RETURN QUERY SELECT
  CASE WHEN 'property_label' = ANY(fields) THEN version.property_label ELSE NULL END,
  CASE WHEN 'property_jurisdiction' = ANY(fields) THEN version.property_jurisdiction ELSE NULL END,
  CASE WHEN 'claims' = ANY(fields) THEN COALESCE((
    SELECT jsonb_agg(to_jsonb(c) ORDER BY c.recorded_at DESC, c.id DESC)
    FROM public.property_claims c
    WHERE c.tenant_id = t AND c.property_id = share.property_id AND c.id = ANY(share.selected_claim_ids)
  ), '[]'::jsonb) ELSE '[]'::jsonb END,
  CASE WHEN 'identifiers' = ANY(fields) THEN COALESCE((
    SELECT jsonb_agg(to_jsonb(i) ORDER BY i.recorded_at DESC, i.id DESC)
    FROM public.property_identifiers i
    WHERE i.tenant_id = t AND i.property_id = share.property_id AND i.id = ANY(share.selected_identifier_ids)
  ), '[]'::jsonb) ELSE '[]'::jsonb END,
  CASE WHEN 'reviews' = ANY(fields) THEN COALESCE((
    SELECT jsonb_agg(to_jsonb(r) ORDER BY r.recorded_at DESC, r.id DESC)
    FROM public.professional_reviews r
    WHERE r.tenant_id = t AND r.property_id = share.property_id AND r.id = ANY(share.selected_review_ids)
  ), '[]'::jsonb) ELSE '[]'::jsonb END,
  CASE WHEN 'documents' = ANY(fields) THEN COALESCE((
    SELECT jsonb_agg(jsonb_build_object(
      'id', d.id, 'tenant_id', d.tenant_id, 'property_id', d.property_id,
      'created_by', d.created_by, 'media_type', d.media_type, 'byte_size', d.byte_size,
      'sha256', encode(d.sha256, 'hex'), 'scan_state', d.scan_state,
      'created_at', d.created_at, 'scanned_at', d.scanned_at,
      'claim_id', d.claim_id, 'source_id', d.source_id, 'identifier_id', d.identifier_id,
      'ciphertext_erased_at', d.ciphertext_erased_at
    ) ORDER BY d.created_at DESC, d.id DESC)
    FROM public.property_documents d
    WHERE d.tenant_id = t AND d.property_id = share.property_id AND d.id = ANY(share.selected_document_ids)
  ), '[]'::jsonb) ELSE '[]'::jsonb END,
  CASE WHEN 'sources' = ANY(fields) THEN COALESCE((
    SELECT jsonb_agg(to_jsonb(src) ORDER BY src.created_at DESC, src.id DESC)
    FROM public.evidence_sources src
    WHERE src.tenant_id = t AND src.id = ANY(share.selected_source_ids)
  ), '[]'::jsonb) ELSE '[]'::jsonb END,
  jsonb_build_object(
    'id', manifest_row.id,
    'tenant_id', manifest_row.tenant_id,
    'property_id', manifest_row.property_id,
    'share_id', manifest_row.share_id,
    'manifest_schema', manifest_row.manifest_schema,
    'key_id', manifest_row.key_id,
    'report_date', manifest_row.report_date,
    'canonical_json', manifest_row.canonical_json,
    'digest', encode(manifest_row.digest, 'hex'),
    'signature', encode(manifest_row.signature, 'hex'),
    'verification_instructions', manifest_row.verification_instructions,
    'evidence_scope', manifest_row.evidence_scope,
    'created_at', manifest_row.created_at,
    'notice', manifest_row.notice
  );
END $$;
REVOKE ALL ON FUNCTION public.read_passport_share_package(uuid, uuid) FROM PUBLIC;
