-- E03 Transaction & Legal Workspace: case container, participants, threaded review,
-- versioned offers, and consent-filtered case history export.
-- Follows 026_ownership_action_rule_suggestions.sql (reuses 025 invitations/evidence patterns).
-- Reuses hashed invitations and diligence evidence requests. Offers are workspace
-- intent only — not binding contracts, payments, title, or legal verification.
-- Counsel must expand offer effects beyond workspace_intent_only.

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
  'case_history.exported'));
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
      'evidence_request.opened','evidence_request.submitted','evidence_request.reviewed',
      'evidence_request.closed','evidence_request.cancelled',
      'case.opened','case.transitioned','case.closed','case.cancelled',
      'case_comment.recorded',
      'case_review.requested','case_review.completed','case_review.cancelled',
      'case_offer.submitted','case_offer.countered','case_offer.withdrawn','case_offer.accepted','case_offer.expired')
     AND target_subject IS NULL AND access_expires_at IS NULL AND claim_id IS NULL AND correction_id IS NULL
     AND document_id IS NULL AND identifier_id IS NULL AND review_id IS NULL AND consent_id IS NULL)
 OR (event_type IN (
      'invitation.created','invitation.accepted','invitation.rejected','invitation.revoked',
      'case_participant.added','case_participant.activated','case_participant.revoked',
      'case_participant.replaced','case_participant.expired')
     AND target_subject IS NOT NULL AND access_expires_at IS NULL AND claim_id IS NULL AND correction_id IS NULL
     AND document_id IS NULL AND identifier_id IS NULL AND review_id IS NULL AND consent_id IS NULL));

-- Expand consent purposes for case history export (passport_export unchanged).
ALTER TABLE public.property_consents DROP CONSTRAINT property_consents_purpose_check;
ALTER TABLE public.property_consents ADD CONSTRAINT property_consents_purpose_check
 CHECK (purpose IN ('passport_export', 'case_history_export'));

CREATE OR REPLACE FUNCTION public.record_property_consent(t uuid, p uuid, consent_purpose text)
 RETURNS TABLE (id uuid, tenant_id uuid, property_id uuid, subject_id text, purpose text, granted_at timestamptz, revoked_at timestamptz, changed boolean)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE actor text := nullif(current_setting('app.subject_id', true), ''); existing uuid; new_id uuid;
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR consent_purpose IS NULL OR consent_purpose NOT IN ('passport_export', 'case_history_export') THEN
  RAISE EXCEPTION 'Invalid request' USING ERRCODE = '22023';
 END IF;
 PERFORM 1 FROM public.tenant_memberships WHERE tenant_id = t AND subject_id = actor AND role IN ('owner','editor') FOR SHARE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002'; END IF;
 PERFORM 1 FROM public.properties WHERE tenant_id = t AND id = p AND created_by = actor FOR SHARE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended(t::text || '/consent/' || p::text, 0));
 SELECT c.id INTO existing FROM public.property_consents c
  WHERE c.tenant_id = t AND c.property_id = p AND c.purpose = consent_purpose AND c.revoked_at IS NULL;
 IF existing IS NOT NULL THEN
  RETURN QUERY SELECT c.id, c.tenant_id, c.property_id, c.subject_id, c.purpose, c.granted_at, c.revoked_at, false
   FROM public.property_consents c WHERE c.id = existing;
  RETURN;
 END IF;
 INSERT INTO public.property_consents (tenant_id, property_id, subject_id, purpose)
 VALUES (t, p, actor, consent_purpose)
 RETURNING public.property_consents.id INTO new_id;
 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type, consent_id)
 VALUES (t, p, actor, 'consent.recorded', new_id);
 RETURN QUERY SELECT c.id, c.tenant_id, c.property_id, c.subject_id, c.purpose, c.granted_at, c.revoked_at, true
  FROM public.property_consents c WHERE c.id = new_id;
END $$;

CREATE OR REPLACE FUNCTION public.revoke_property_consent(t uuid, p uuid, consent_purpose text)
 RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE actor text := nullif(current_setting('app.subject_id', true), ''); consent uuid;
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR consent_purpose IS NULL OR consent_purpose NOT IN ('passport_export', 'case_history_export') THEN
  RAISE EXCEPTION 'Invalid request' USING ERRCODE = '22023';
 END IF;
 PERFORM 1 FROM public.tenant_memberships WHERE tenant_id = t AND subject_id = actor AND role IN ('owner','editor') FOR SHARE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002'; END IF;
 PERFORM 1 FROM public.properties WHERE tenant_id = t AND id = p AND created_by = actor FOR SHARE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended(t::text || '/consent/' || p::text, 0));
 SELECT c.id INTO consent FROM public.property_consents c
  WHERE c.tenant_id = t AND c.property_id = p AND c.purpose = consent_purpose AND c.revoked_at IS NULL
  FOR UPDATE;
 IF consent IS NULL THEN RETURN false; END IF;
 UPDATE public.property_consents SET revoked_at = clock_timestamp()
  WHERE public.property_consents.id = consent AND revoked_at IS NULL;
 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type, consent_id)
 VALUES (t, p, actor, 'consent.revoked', consent);
 RETURN true;
END $$;

-- ---------------------------------------------------------------------------
-- Case container
-- ---------------------------------------------------------------------------
CREATE TABLE public.transaction_cases (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 property_id uuid NOT NULL,
 title text NOT NULL CHECK (length(btrim(title)) BETWEEN 1 AND 200 AND title !~ '[[:cntrl:]]'),
 summary text NOT NULL CHECK (length(btrim(summary)) BETWEEN 1 AND 10000 AND summary !~ '[[:cntrl:]]'),
 status text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','open','in_review','offer_pending','closed','cancelled')),
 diligence_request_id uuid,
 created_by text NOT NULL CHECK (length(created_by) BETWEEN 1 AND 255),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 opened_at timestamptz,
 closed_at timestamptz,
 cancelled_at timestamptz,
 legal_binding boolean NOT NULL DEFAULT false CHECK (legal_binding = false),
 title_verified boolean NOT NULL DEFAULT false CHECK (title_verified = false),
 notice text NOT NULL DEFAULT
  'Transaction case only. Workspace diligence container; not a binding contract, payment, title certificate, or legal verification.'
  CHECK (length(notice) BETWEEN 1 AND 500),
 UNIQUE (tenant_id, id),
 UNIQUE (tenant_id, property_id, id),
 FOREIGN KEY (tenant_id, property_id) REFERENCES public.properties (tenant_id, id),
 FOREIGN KEY (tenant_id, property_id, diligence_request_id)
  REFERENCES public.diligence_requests (tenant_id, property_id, id),
 CHECK (
  (status = 'draft' AND opened_at IS NULL AND closed_at IS NULL AND cancelled_at IS NULL)
  OR (status IN ('open','in_review','offer_pending') AND opened_at IS NOT NULL AND closed_at IS NULL AND cancelled_at IS NULL)
  OR (status = 'closed' AND opened_at IS NOT NULL AND closed_at IS NOT NULL AND cancelled_at IS NULL)
  OR (status = 'cancelled' AND cancelled_at IS NOT NULL AND closed_at IS NULL)
 )
);
CREATE INDEX transaction_cases_page_idx
 ON public.transaction_cases (tenant_id, property_id, created_at DESC, id DESC);
ALTER TABLE public.transaction_cases ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.transaction_cases FORCE ROW LEVEL SECURITY;
CREATE POLICY transaction_case_read ON public.transaction_cases FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND EXISTS (
  SELECT 1 FROM public.properties p
  WHERE p.tenant_id = transaction_cases.tenant_id
    AND p.id = transaction_cases.property_id)
);
REVOKE ALL ON public.transaction_cases FROM PUBLIC;

CREATE FUNCTION public.reject_transaction_case_rewrite()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 RAISE EXCEPTION 'Transaction cases are append-only except status transitions via helpers' USING ERRCODE = '42501';
END $$;
REVOKE ALL ON FUNCTION public.reject_transaction_case_rewrite() FROM PUBLIC;

CREATE FUNCTION public.reject_transaction_case_unsafe_update()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 IF NEW.id IS DISTINCT FROM OLD.id
  OR NEW.tenant_id IS DISTINCT FROM OLD.tenant_id
  OR NEW.property_id IS DISTINCT FROM OLD.property_id
  OR NEW.title IS DISTINCT FROM OLD.title
  OR NEW.summary IS DISTINCT FROM OLD.summary
  OR NEW.diligence_request_id IS DISTINCT FROM OLD.diligence_request_id
  OR NEW.created_by IS DISTINCT FROM OLD.created_by
  OR NEW.created_at IS DISTINCT FROM OLD.created_at
  OR NEW.legal_binding IS DISTINCT FROM OLD.legal_binding
  OR NEW.title_verified IS DISTINCT FROM OLD.title_verified
  OR NEW.notice IS DISTINCT FROM OLD.notice
  OR NEW.legal_binding IS DISTINCT FROM false
  OR NEW.title_verified IS DISTINCT FROM false THEN
  RAISE EXCEPTION 'Transaction cases are append-only except status transitions via helpers' USING ERRCODE = '42501';
 END IF;
 RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION public.reject_transaction_case_unsafe_update() FROM PUBLIC;

CREATE TRIGGER transaction_cases_guard_update
 BEFORE UPDATE ON public.transaction_cases
 FOR EACH ROW EXECUTE FUNCTION public.reject_transaction_case_unsafe_update();
CREATE TRIGGER transaction_cases_no_delete
 BEFORE DELETE ON public.transaction_cases
 FOR EACH ROW EXECUTE FUNCTION public.reject_transaction_case_rewrite();
CREATE TRIGGER transaction_cases_no_truncate
 BEFORE TRUNCATE ON public.transaction_cases
 FOR EACH STATEMENT EXECUTE FUNCTION public.reject_transaction_case_rewrite();

-- ---------------------------------------------------------------------------
-- Participants (may link to migration-025 invitations)
-- ---------------------------------------------------------------------------
CREATE TABLE public.transaction_case_participants (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 property_id uuid NOT NULL,
 case_id uuid NOT NULL,
 subject_id text NOT NULL CHECK (length(subject_id) BETWEEN 1 AND 255),
 participant_role text NOT NULL CHECK (participant_role IN (
  'case_admin','viewer','diligence_collaborator','professional_reviewer','offer_party')),
 visibility_scope text NOT NULL CHECK (visibility_scope IN (
  'full','collaboration','review','offers','summary')),
 status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','active','revoked','replaced','expired')),
 invitation_id uuid,
 attributed_by text NOT NULL CHECK (length(attributed_by) BETWEEN 1 AND 255),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 activated_at timestamptz,
 expires_at timestamptz,
 revoked_at timestamptz,
 replaced_at timestamptz,
 replaced_by_participant_id uuid,
 UNIQUE (tenant_id, id),
 UNIQUE (tenant_id, property_id, case_id, id),
 FOREIGN KEY (tenant_id, property_id, case_id)
  REFERENCES public.transaction_cases (tenant_id, property_id, id),
 FOREIGN KEY (tenant_id, property_id, invitation_id)
  REFERENCES public.property_participant_invitations (tenant_id, property_id, id),
 CHECK (
  (status = 'pending' AND activated_at IS NULL AND revoked_at IS NULL AND replaced_at IS NULL AND replaced_by_participant_id IS NULL)
  OR (status = 'active' AND activated_at IS NOT NULL AND revoked_at IS NULL AND replaced_at IS NULL AND replaced_by_participant_id IS NULL)
  OR (status = 'revoked' AND revoked_at IS NOT NULL AND replaced_at IS NULL AND replaced_by_participant_id IS NULL)
  OR (status = 'replaced' AND replaced_at IS NOT NULL AND replaced_by_participant_id IS NOT NULL AND revoked_at IS NULL)
  OR (status = 'expired' AND revoked_at IS NULL AND replaced_at IS NULL)
 ),
 CHECK (
  (participant_role = 'case_admin' AND visibility_scope = 'full')
  OR (participant_role = 'viewer' AND visibility_scope = 'summary')
  OR (participant_role = 'diligence_collaborator' AND visibility_scope = 'collaboration')
  OR (participant_role = 'professional_reviewer' AND visibility_scope = 'review')
  OR (participant_role = 'offer_party' AND visibility_scope = 'offers')
 )
);
CREATE INDEX transaction_case_participants_page_idx
 ON public.transaction_case_participants (tenant_id, property_id, case_id, created_at DESC, id DESC);
CREATE INDEX transaction_case_participants_subject_idx
 ON public.transaction_case_participants (tenant_id, subject_id, created_at DESC, id DESC);
ALTER TABLE public.transaction_case_participants ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.transaction_case_participants FORCE ROW LEVEL SECURITY;
CREATE POLICY transaction_case_participant_read ON public.transaction_case_participants FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND EXISTS (
  SELECT 1 FROM public.properties p
  WHERE p.tenant_id = transaction_case_participants.tenant_id
    AND p.id = transaction_case_participants.property_id)
);
REVOKE ALL ON public.transaction_case_participants FROM PUBLIC;

CREATE FUNCTION public.reject_case_participant_rewrite()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 RAISE EXCEPTION 'Case participants are append-only except status transitions via helpers' USING ERRCODE = '42501';
END $$;
REVOKE ALL ON FUNCTION public.reject_case_participant_rewrite() FROM PUBLIC;

CREATE FUNCTION public.reject_case_participant_unsafe_update()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 IF NEW.id IS DISTINCT FROM OLD.id
  OR NEW.tenant_id IS DISTINCT FROM OLD.tenant_id
  OR NEW.property_id IS DISTINCT FROM OLD.property_id
  OR NEW.case_id IS DISTINCT FROM OLD.case_id
  OR NEW.subject_id IS DISTINCT FROM OLD.subject_id
  OR NEW.participant_role IS DISTINCT FROM OLD.participant_role
  OR NEW.visibility_scope IS DISTINCT FROM OLD.visibility_scope
  OR NEW.invitation_id IS DISTINCT FROM OLD.invitation_id
  OR NEW.attributed_by IS DISTINCT FROM OLD.attributed_by
  OR NEW.created_at IS DISTINCT FROM OLD.created_at
  OR NEW.expires_at IS DISTINCT FROM OLD.expires_at THEN
  RAISE EXCEPTION 'Case participants are append-only except status transitions via helpers' USING ERRCODE = '42501';
 END IF;
 RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION public.reject_case_participant_unsafe_update() FROM PUBLIC;

CREATE TRIGGER transaction_case_participants_guard_update
 BEFORE UPDATE ON public.transaction_case_participants
 FOR EACH ROW EXECUTE FUNCTION public.reject_case_participant_unsafe_update();
CREATE TRIGGER transaction_case_participants_no_delete
 BEFORE DELETE ON public.transaction_case_participants
 FOR EACH ROW EXECUTE FUNCTION public.reject_case_participant_rewrite();
CREATE TRIGGER transaction_case_participants_no_truncate
 BEFORE TRUNCATE ON public.transaction_case_participants
 FOR EACH STATEMENT EXECUTE FUNCTION public.reject_case_participant_rewrite();

ALTER TABLE public.transaction_case_participants
 ADD CONSTRAINT transaction_case_participants_replaced_by_fk
 FOREIGN KEY (tenant_id, property_id, case_id, replaced_by_participant_id)
 REFERENCES public.transaction_case_participants (tenant_id, property_id, case_id, id);

-- ---------------------------------------------------------------------------
-- Threaded comments
-- ---------------------------------------------------------------------------
CREATE TABLE public.transaction_case_comments (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 property_id uuid NOT NULL,
 case_id uuid NOT NULL,
 parent_comment_id uuid,
 author_subject text NOT NULL CHECK (length(author_subject) BETWEEN 1 AND 255),
 body text NOT NULL CHECK (length(btrim(body)) BETWEEN 1 AND 10000 AND body !~ '[[:cntrl:]]'),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE (tenant_id, id),
 UNIQUE (tenant_id, property_id, case_id, id),
 FOREIGN KEY (tenant_id, property_id, case_id)
  REFERENCES public.transaction_cases (tenant_id, property_id, id)
);
CREATE INDEX transaction_case_comments_page_idx
 ON public.transaction_case_comments (tenant_id, property_id, case_id, created_at DESC, id DESC);
ALTER TABLE public.transaction_case_comments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.transaction_case_comments FORCE ROW LEVEL SECURITY;
CREATE POLICY transaction_case_comment_read ON public.transaction_case_comments FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND EXISTS (
  SELECT 1 FROM public.properties p
  WHERE p.tenant_id = transaction_case_comments.tenant_id
    AND p.id = transaction_case_comments.property_id)
);
REVOKE ALL ON public.transaction_case_comments FROM PUBLIC;

CREATE FUNCTION public.reject_case_comment_rewrite()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 RAISE EXCEPTION 'Case comments are append-only' USING ERRCODE = '42501';
END $$;
REVOKE ALL ON FUNCTION public.reject_case_comment_rewrite() FROM PUBLIC;

CREATE TRIGGER transaction_case_comments_no_update
 BEFORE UPDATE ON public.transaction_case_comments
 FOR EACH ROW EXECUTE FUNCTION public.reject_case_comment_rewrite();
CREATE TRIGGER transaction_case_comments_no_delete
 BEFORE DELETE ON public.transaction_case_comments
 FOR EACH ROW EXECUTE FUNCTION public.reject_case_comment_rewrite();
CREATE TRIGGER transaction_case_comments_no_truncate
 BEFORE TRUNCATE ON public.transaction_case_comments
 FOR EACH STATEMENT EXECUTE FUNCTION public.reject_case_comment_rewrite();

ALTER TABLE public.transaction_case_comments
 ADD CONSTRAINT transaction_case_comments_parent_fk
 FOREIGN KEY (tenant_id, property_id, case_id, parent_comment_id)
 REFERENCES public.transaction_case_comments (tenant_id, property_id, case_id, id);

-- ---------------------------------------------------------------------------
-- Scoped review requests + professional outcomes
-- ---------------------------------------------------------------------------
CREATE TABLE public.transaction_case_review_requests (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 property_id uuid NOT NULL,
 case_id uuid NOT NULL,
 requested_of_subject text NOT NULL CHECK (length(requested_of_subject) BETWEEN 1 AND 255),
 review_scope text NOT NULL CHECK (review_scope IN ('evidence','documents','offers','full_case')),
 status text NOT NULL DEFAULT 'open' CHECK (status IN ('open','completed','cancelled')),
 instructions text NOT NULL CHECK (length(btrim(instructions)) BETWEEN 1 AND 5000 AND instructions !~ '[[:cntrl:]]'),
 created_by text NOT NULL CHECK (length(created_by) BETWEEN 1 AND 255),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 completed_at timestamptz,
 cancelled_at timestamptz,
 outcome_findings text CHECK (outcome_findings IS NULL OR (length(btrim(outcome_findings)) BETWEEN 1 AND 10000 AND outcome_findings !~ '[[:cntrl:]]')),
 outcome_status text CHECK (outcome_status IS NULL OR outcome_status IN ('noted','needs_more','accepted_workspace')),
 legal_conclusion boolean NOT NULL DEFAULT false CHECK (legal_conclusion = false),
 notice text NOT NULL DEFAULT
  'Case review request only. Professional workspace outcome; not legal certification or a title conclusion.'
  CHECK (length(notice) BETWEEN 1 AND 500),
 UNIQUE (tenant_id, id),
 UNIQUE (tenant_id, property_id, case_id, id),
 FOREIGN KEY (tenant_id, property_id, case_id)
  REFERENCES public.transaction_cases (tenant_id, property_id, id),
 CHECK (
  (status = 'open' AND completed_at IS NULL AND cancelled_at IS NULL AND outcome_findings IS NULL AND outcome_status IS NULL)
  OR (status = 'completed' AND completed_at IS NOT NULL AND cancelled_at IS NULL AND outcome_findings IS NOT NULL AND outcome_status IS NOT NULL)
  OR (status = 'cancelled' AND cancelled_at IS NOT NULL AND completed_at IS NULL AND outcome_findings IS NULL AND outcome_status IS NULL)
 )
);
CREATE INDEX transaction_case_review_requests_page_idx
 ON public.transaction_case_review_requests (tenant_id, property_id, case_id, created_at DESC, id DESC);
ALTER TABLE public.transaction_case_review_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.transaction_case_review_requests FORCE ROW LEVEL SECURITY;
CREATE POLICY transaction_case_review_read ON public.transaction_case_review_requests FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND EXISTS (
  SELECT 1 FROM public.properties p
  WHERE p.tenant_id = transaction_case_review_requests.tenant_id
    AND p.id = transaction_case_review_requests.property_id)
);
REVOKE ALL ON public.transaction_case_review_requests FROM PUBLIC;

CREATE FUNCTION public.reject_case_review_rewrite()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 RAISE EXCEPTION 'Case review requests are append-only except status transitions via helpers' USING ERRCODE = '42501';
END $$;
REVOKE ALL ON FUNCTION public.reject_case_review_rewrite() FROM PUBLIC;

CREATE FUNCTION public.reject_case_review_unsafe_update()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 IF NEW.id IS DISTINCT FROM OLD.id
  OR NEW.tenant_id IS DISTINCT FROM OLD.tenant_id
  OR NEW.property_id IS DISTINCT FROM OLD.property_id
  OR NEW.case_id IS DISTINCT FROM OLD.case_id
  OR NEW.requested_of_subject IS DISTINCT FROM OLD.requested_of_subject
  OR NEW.review_scope IS DISTINCT FROM OLD.review_scope
  OR NEW.instructions IS DISTINCT FROM OLD.instructions
  OR NEW.created_by IS DISTINCT FROM OLD.created_by
  OR NEW.created_at IS DISTINCT FROM OLD.created_at
  OR NEW.legal_conclusion IS DISTINCT FROM OLD.legal_conclusion
  OR NEW.notice IS DISTINCT FROM OLD.notice
  OR NEW.legal_conclusion IS DISTINCT FROM false THEN
  RAISE EXCEPTION 'Case review requests are append-only except status transitions via helpers' USING ERRCODE = '42501';
 END IF;
 RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION public.reject_case_review_unsafe_update() FROM PUBLIC;

CREATE TRIGGER transaction_case_review_requests_guard_update
 BEFORE UPDATE ON public.transaction_case_review_requests
 FOR EACH ROW EXECUTE FUNCTION public.reject_case_review_unsafe_update();
CREATE TRIGGER transaction_case_review_requests_no_delete
 BEFORE DELETE ON public.transaction_case_review_requests
 FOR EACH ROW EXECUTE FUNCTION public.reject_case_review_rewrite();
CREATE TRIGGER transaction_case_review_requests_no_truncate
 BEFORE TRUNCATE ON public.transaction_case_review_requests
 FOR EACH STATEMENT EXECUTE FUNCTION public.reject_case_review_rewrite();

-- ---------------------------------------------------------------------------
-- Versioned offers (counsel-bounded effects; settlement tracked separately)
-- ---------------------------------------------------------------------------
CREATE TABLE public.transaction_case_offers (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 property_id uuid NOT NULL,
 case_id uuid NOT NULL,
 version_number integer NOT NULL CHECK (version_number >= 1),
 parent_offer_id uuid,
 status text NOT NULL DEFAULT 'submitted' CHECK (status IN (
  'submitted','countered','withdrawn','accepted','expired','superseded')),
 amount_minor bigint NOT NULL CHECK (amount_minor >= 0),
 currency_code text NOT NULL DEFAULT 'INR' CHECK (currency_code ~ '^[A-Z]{3}$'),
 valid_until timestamptz NOT NULL,
 offer_effect text NOT NULL DEFAULT 'workspace_intent_only'
  CHECK (offer_effect = 'workspace_intent_only'),
 settlement_dependency text NOT NULL DEFAULT 'none'
  CHECK (settlement_dependency IN ('none','external_settlement_required')),
 legal_binding boolean NOT NULL DEFAULT false CHECK (legal_binding = false),
 terms_summary text NOT NULL CHECK (length(btrim(terms_summary)) BETWEEN 1 AND 10000 AND terms_summary !~ '[[:cntrl:]]'),
 created_by text NOT NULL CHECK (length(created_by) BETWEEN 1 AND 255),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 countered_at timestamptz,
 withdrawn_at timestamptz,
 accepted_at timestamptz,
 expired_at timestamptz,
 notice text NOT NULL DEFAULT
  'Workspace offer version only. Counsel-bounded workspace_intent_only effect; not a binding contract or payment instruction. Settlement/payment is tracked separately.'
  CHECK (length(notice) BETWEEN 1 AND 500),
 UNIQUE (tenant_id, id),
 UNIQUE (tenant_id, property_id, case_id, version_number),
 UNIQUE (tenant_id, property_id, case_id, id),
 FOREIGN KEY (tenant_id, property_id, case_id)
  REFERENCES public.transaction_cases (tenant_id, property_id, id),
 CHECK (
  (status = 'submitted' AND countered_at IS NULL AND withdrawn_at IS NULL AND accepted_at IS NULL AND expired_at IS NULL)
  OR (status = 'countered' AND countered_at IS NOT NULL AND withdrawn_at IS NULL AND accepted_at IS NULL AND expired_at IS NULL)
  OR (status = 'withdrawn' AND withdrawn_at IS NOT NULL AND accepted_at IS NULL AND expired_at IS NULL AND countered_at IS NULL)
  OR (status = 'accepted' AND accepted_at IS NOT NULL AND withdrawn_at IS NULL AND expired_at IS NULL AND countered_at IS NULL)
  OR (status = 'expired' AND expired_at IS NOT NULL AND withdrawn_at IS NULL AND accepted_at IS NULL AND countered_at IS NULL)
  OR (status = 'superseded' AND countered_at IS NULL AND withdrawn_at IS NULL AND accepted_at IS NULL AND expired_at IS NULL)
 )
);
CREATE INDEX transaction_case_offers_page_idx
 ON public.transaction_case_offers (tenant_id, property_id, case_id, version_number DESC, id DESC);
ALTER TABLE public.transaction_case_offers ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.transaction_case_offers FORCE ROW LEVEL SECURITY;
CREATE POLICY transaction_case_offer_read ON public.transaction_case_offers FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND EXISTS (
  SELECT 1 FROM public.properties p
  WHERE p.tenant_id = transaction_case_offers.tenant_id
    AND p.id = transaction_case_offers.property_id)
);
REVOKE ALL ON public.transaction_case_offers FROM PUBLIC;

CREATE FUNCTION public.reject_case_offer_rewrite()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 RAISE EXCEPTION 'Case offers are append-only except status transitions via helpers' USING ERRCODE = '42501';
END $$;
REVOKE ALL ON FUNCTION public.reject_case_offer_rewrite() FROM PUBLIC;

CREATE FUNCTION public.reject_case_offer_unsafe_update()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 IF NEW.id IS DISTINCT FROM OLD.id
  OR NEW.tenant_id IS DISTINCT FROM OLD.tenant_id
  OR NEW.property_id IS DISTINCT FROM OLD.property_id
  OR NEW.case_id IS DISTINCT FROM OLD.case_id
  OR NEW.version_number IS DISTINCT FROM OLD.version_number
  OR NEW.parent_offer_id IS DISTINCT FROM OLD.parent_offer_id
  OR NEW.amount_minor IS DISTINCT FROM OLD.amount_minor
  OR NEW.currency_code IS DISTINCT FROM OLD.currency_code
  OR NEW.valid_until IS DISTINCT FROM OLD.valid_until
  OR NEW.offer_effect IS DISTINCT FROM OLD.offer_effect
  OR NEW.settlement_dependency IS DISTINCT FROM OLD.settlement_dependency
  OR NEW.legal_binding IS DISTINCT FROM OLD.legal_binding
  OR NEW.terms_summary IS DISTINCT FROM OLD.terms_summary
  OR NEW.created_by IS DISTINCT FROM OLD.created_by
  OR NEW.created_at IS DISTINCT FROM OLD.created_at
  OR NEW.notice IS DISTINCT FROM OLD.notice
  OR NEW.offer_effect IS DISTINCT FROM 'workspace_intent_only'
  OR NEW.legal_binding IS DISTINCT FROM false THEN
  RAISE EXCEPTION 'Case offers are append-only except status transitions via helpers' USING ERRCODE = '42501';
 END IF;
 RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION public.reject_case_offer_unsafe_update() FROM PUBLIC;

CREATE TRIGGER transaction_case_offers_guard_update
 BEFORE UPDATE ON public.transaction_case_offers
 FOR EACH ROW EXECUTE FUNCTION public.reject_case_offer_unsafe_update();
CREATE TRIGGER transaction_case_offers_no_delete
 BEFORE DELETE ON public.transaction_case_offers
 FOR EACH ROW EXECUTE FUNCTION public.reject_case_offer_rewrite();
CREATE TRIGGER transaction_case_offers_no_truncate
 BEFORE TRUNCATE ON public.transaction_case_offers
 FOR EACH STATEMENT EXECUTE FUNCTION public.reject_case_offer_rewrite();

ALTER TABLE public.transaction_case_offers
 ADD CONSTRAINT transaction_case_offers_parent_fk
 FOREIGN KEY (tenant_id, property_id, case_id, parent_offer_id)
 REFERENCES public.transaction_case_offers (tenant_id, property_id, case_id, id);

-- ---------------------------------------------------------------------------
-- Visibility helper
-- ---------------------------------------------------------------------------
CREATE FUNCTION public.case_actor_visibility(t uuid, p uuid, c uuid)
 RETURNS text LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 scope text;
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL THEN
  RETURN NULL;
 END IF;
 PERFORM 1 FROM public.properties prop
  WHERE prop.tenant_id = t AND prop.id = p AND prop.created_by = actor;
 IF FOUND THEN
  RETURN 'full';
 END IF;
 SELECT part.visibility_scope INTO scope
  FROM public.transaction_case_participants part
  WHERE part.tenant_id = t AND part.property_id = p AND part.case_id = c
    AND part.subject_id = actor AND part.status = 'active'
    AND (part.expires_at IS NULL OR part.expires_at > clock_timestamp())
  ORDER BY CASE part.visibility_scope
    WHEN 'full' THEN 1 WHEN 'review' THEN 2 WHEN 'offers' THEN 3
    WHEN 'collaboration' THEN 4 ELSE 5 END
  LIMIT 1;
 RETURN scope;
END $$;
REVOKE ALL ON FUNCTION public.case_actor_visibility(uuid, uuid, uuid) FROM PUBLIC;

CREATE FUNCTION public.case_actor_can_manage(t uuid, p uuid, c uuid)
 RETURNS boolean LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
BEGIN
 IF public.case_actor_visibility(t, p, c) = 'full' THEN
  RETURN true;
 END IF;
 RETURN EXISTS (
  SELECT 1 FROM public.transaction_case_participants part
  WHERE part.tenant_id = t AND part.property_id = p AND part.case_id = c
    AND part.subject_id = actor AND part.status = 'active'
    AND part.participant_role = 'case_admin'
    AND (part.expires_at IS NULL OR part.expires_at > clock_timestamp()));
END $$;
REVOKE ALL ON FUNCTION public.case_actor_can_manage(uuid, uuid, uuid) FROM PUBLIC;

-- ---------------------------------------------------------------------------
-- Case lifecycle
-- ---------------------------------------------------------------------------
CREATE FUNCTION public.open_transaction_case(
  t uuid, p uuid, case_title text, case_summary text, diligence uuid)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, title text, summary text, status text,
  diligence_request_id uuid, created_by text, created_at timestamptz,
  opened_at timestamptz, closed_at timestamptz, cancelled_at timestamptz,
  legal_binding boolean, title_verified boolean, notice text)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 new_id uuid;
BEGIN
 case_title := btrim(case_title);
 case_summary := btrim(case_summary);
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL OR p IS NULL
  OR case_title IS NULL OR length(case_title) NOT BETWEEN 1 AND 200 OR case_title ~ '[[:cntrl:]]'
  OR case_summary IS NULL OR length(case_summary) NOT BETWEEN 1 AND 10000 OR case_summary ~ '[[:cntrl:]]' THEN
  RAISE EXCEPTION 'Invalid transaction case' USING ERRCODE = '22023';
 END IF;
 PERFORM 1 FROM public.tenant_memberships
  WHERE tenant_id = t AND subject_id = actor AND role IN ('owner','editor') FOR SHARE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002'; END IF;
 PERFORM 1 FROM public.properties WHERE tenant_id = t AND id = p AND created_by = actor FOR SHARE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002'; END IF;
 IF diligence IS NOT NULL THEN
  PERFORM 1 FROM public.diligence_requests d
   WHERE d.tenant_id = t AND d.property_id = p AND d.id = diligence FOR SHARE;
  IF NOT FOUND THEN RAISE EXCEPTION 'Invalid transaction case' USING ERRCODE = '22023'; END IF;
 END IF;

 INSERT INTO public.transaction_cases (
  tenant_id, property_id, title, summary, status, diligence_request_id, created_by, opened_at)
 VALUES (t, p, case_title, case_summary, 'open', diligence, actor, clock_timestamp())
 RETURNING public.transaction_cases.id INTO new_id;

 INSERT INTO public.transaction_case_participants (
  tenant_id, property_id, case_id, subject_id, participant_role, visibility_scope,
  status, attributed_by, activated_at)
 VALUES (t, p, new_id, actor, 'case_admin', 'full', 'active', actor, clock_timestamp());

 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type)
 VALUES (t, p, actor, 'case.opened');

 RETURN QUERY SELECT c.id, c.tenant_id, c.property_id, c.title, c.summary, c.status,
  c.diligence_request_id, c.created_by, c.created_at, c.opened_at, c.closed_at, c.cancelled_at,
  false, false, c.notice
  FROM public.transaction_cases c WHERE c.id = new_id;
END $$;
REVOKE ALL ON FUNCTION public.open_transaction_case(uuid, uuid, text, text, uuid) FROM PUBLIC;

CREATE FUNCTION public.transition_transaction_case(t uuid, p uuid, c uuid, next_status text)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, title text, summary text, status text,
  diligence_request_id uuid, created_by text, created_at timestamptz,
  opened_at timestamptz, closed_at timestamptz, cancelled_at timestamptz,
  legal_binding boolean, title_verified boolean, notice text)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 current_status text;
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR p IS NULL OR c IS NULL OR next_status IS NULL
  OR next_status NOT IN ('open','in_review','offer_pending','closed','cancelled') THEN
  RAISE EXCEPTION 'Invalid transaction case' USING ERRCODE = '22023';
 END IF;
 IF NOT public.case_actor_can_manage(t, p, c) THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended(t::text || '/case/' || c::text, 0));
 SELECT cs.status INTO current_status
  FROM public.transaction_cases cs
  WHERE cs.tenant_id = t AND cs.property_id = p AND cs.id = c
  FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002'; END IF;
 IF current_status IN ('closed','cancelled') THEN
  RAISE EXCEPTION 'Invalid transaction case' USING ERRCODE = '22023';
 END IF;
 IF current_status = 'draft' AND next_status NOT IN ('open','cancelled') THEN
  RAISE EXCEPTION 'Invalid transaction case' USING ERRCODE = '22023';
 END IF;
 IF current_status = next_status THEN
  RAISE EXCEPTION 'Invalid transaction case' USING ERRCODE = '22023';
 END IF;

 IF next_status = 'closed' THEN
  UPDATE public.transaction_cases
   SET status = 'closed', closed_at = clock_timestamp()
   WHERE tenant_id = t AND id = c;
  INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type)
  VALUES (t, p, actor, 'case.closed');
 ELSIF next_status = 'cancelled' THEN
  UPDATE public.transaction_cases
   SET status = 'cancelled', cancelled_at = clock_timestamp()
   WHERE tenant_id = t AND id = c;
  INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type)
  VALUES (t, p, actor, 'case.cancelled');
 ELSE
  UPDATE public.transaction_cases
   SET status = next_status,
       opened_at = COALESCE(opened_at, clock_timestamp())
   WHERE tenant_id = t AND id = c;
  INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type)
  VALUES (t, p, actor, 'case.transitioned');
 END IF;

 RETURN QUERY SELECT cs.id, cs.tenant_id, cs.property_id, cs.title, cs.summary, cs.status,
  cs.diligence_request_id, cs.created_by, cs.created_at, cs.opened_at, cs.closed_at, cs.cancelled_at,
  false, false, cs.notice
  FROM public.transaction_cases cs WHERE cs.id = c;
END $$;
REVOKE ALL ON FUNCTION public.transition_transaction_case(uuid, uuid, uuid, text) FROM PUBLIC;

-- ---------------------------------------------------------------------------
-- Participant lifecycle (reuses 025 invitations)
-- ---------------------------------------------------------------------------
CREATE FUNCTION public.invite_transaction_case_participant(
  t uuid, p uuid, c uuid, invitee text, scope text, role text, hash bytea, expiry timestamptz)
 RETURNS TABLE (
  participant_id uuid, invitation_id uuid, tenant_id uuid, property_id uuid, case_id uuid,
  subject_id text, participant_role text, visibility_scope text, status text,
  expires_at timestamptz, created_at timestamptz, invitation_token_present boolean)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 inv_id uuid;
 part_id uuid;
 vis text;
 case_role text;
BEGIN
 invitee := nullif(btrim(invitee), '');
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR p IS NULL OR c IS NULL OR invitee IS NULL OR length(invitee) NOT BETWEEN 1 AND 255
  OR scope IS NULL OR scope NOT IN ('read','write')
  OR role IS NULL OR role NOT IN ('viewer','diligence_collaborator','professional_reviewer','offer_party')
  OR hash IS NULL OR octet_length(hash) <> 32
  OR expiry IS NULL OR expiry <= clock_timestamp() OR expiry > clock_timestamp() + interval '30 days'
  OR invitee = actor THEN
  RAISE EXCEPTION 'Invalid case participant' USING ERRCODE = '22023';
 END IF;
 IF NOT public.case_actor_can_manage(t, p, c) THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 PERFORM 1 FROM public.transaction_cases cs
  WHERE cs.tenant_id = t AND cs.property_id = p AND cs.id = c
    AND cs.status NOT IN ('closed','cancelled') FOR SHARE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002'; END IF;
 PERFORM 1 FROM public.tenant_memberships WHERE tenant_id = t AND subject_id = invitee FOR SHARE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002'; END IF;

 case_role := role;
 vis := CASE role
  WHEN 'viewer' THEN 'summary'
  WHEN 'diligence_collaborator' THEN 'collaboration'
  WHEN 'professional_reviewer' THEN 'review'
  WHEN 'offer_party' THEN 'offers'
 END;

 -- Map offer_party invitations onto diligence_collaborator permission role for 025 invite table.
 INSERT INTO public.property_participant_invitations(
  tenant_id, property_id, invitee_subject, invited_by, permission_scope, participant_role, token_hash, expires_at)
 VALUES (
  t, p, invitee, actor, scope,
  CASE WHEN role = 'offer_party' THEN 'diligence_collaborator' ELSE role END,
  hash, expiry)
 RETURNING property_participant_invitations.id INTO inv_id;

 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type, target_subject)
 VALUES (t, p, actor, 'invitation.created', invitee);

 INSERT INTO public.transaction_case_participants (
  tenant_id, property_id, case_id, subject_id, participant_role, visibility_scope,
  status, invitation_id, attributed_by, expires_at)
 VALUES (t, p, c, invitee, case_role, vis, 'pending', inv_id, actor, expiry)
 RETURNING transaction_case_participants.id INTO part_id;

 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type, target_subject)
 VALUES (t, p, actor, 'case_participant.added', invitee);

 RETURN QUERY SELECT part_id, inv_id, t, p, c, invitee, case_role, vis, 'pending'::text,
  expiry, clock_timestamp(), true;
END $$;
REVOKE ALL ON FUNCTION public.invite_transaction_case_participant(uuid, uuid, uuid, text, text, text, bytea, timestamptz) FROM PUBLIC;

CREATE FUNCTION public.revoke_transaction_case_participant(t uuid, p uuid, c uuid, part uuid)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, case_id uuid, subject_id text,
  participant_role text, visibility_scope text, status text, invitation_id uuid,
  attributed_by text, created_at timestamptz, activated_at timestamptz, expires_at timestamptz,
  revoked_at timestamptz, replaced_at timestamptz, replaced_by_participant_id uuid)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 subj text;
 inv uuid;
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR p IS NULL OR c IS NULL OR part IS NULL THEN
  RAISE EXCEPTION 'Invalid case participant' USING ERRCODE = '22023';
 END IF;
 IF NOT public.case_actor_can_manage(t, p, c) THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 SELECT cp.subject_id, cp.invitation_id INTO subj, inv
  FROM public.transaction_case_participants cp
  WHERE cp.tenant_id = t AND cp.property_id = p AND cp.case_id = c AND cp.id = part
    AND cp.status IN ('pending','active')
  FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002'; END IF;
 IF subj = actor THEN
  RAISE EXCEPTION 'Invalid case participant' USING ERRCODE = '22023';
 END IF;

 UPDATE public.transaction_case_participants
  SET status = 'revoked', revoked_at = clock_timestamp()
  WHERE tenant_id = t AND id = part AND status IN ('pending','active');

 IF inv IS NOT NULL THEN
  UPDATE public.property_participant_invitations
   SET status = 'revoked', revoked_at = clock_timestamp()
   WHERE tenant_id = t AND id = inv AND status = 'pending';
  IF FOUND THEN
   INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type, target_subject)
   VALUES (t, p, actor, 'invitation.revoked', subj);
  END IF;
 END IF;

 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type, target_subject)
 VALUES (t, p, actor, 'case_participant.revoked', subj);

 RETURN QUERY SELECT cp.id, cp.tenant_id, cp.property_id, cp.case_id, cp.subject_id,
  cp.participant_role, cp.visibility_scope, cp.status, cp.invitation_id,
  cp.attributed_by, cp.created_at, cp.activated_at, cp.expires_at,
  cp.revoked_at, cp.replaced_at, cp.replaced_by_participant_id
  FROM public.transaction_case_participants cp WHERE cp.id = part;
END $$;
REVOKE ALL ON FUNCTION public.revoke_transaction_case_participant(uuid, uuid, uuid, uuid) FROM PUBLIC;

CREATE FUNCTION public.replace_transaction_case_participant(
  t uuid, p uuid, c uuid, old_part uuid, invitee text, scope text, role text, hash bytea, expiry timestamptz)
 RETURNS TABLE (
  old_participant_id uuid, participant_id uuid, invitation_id uuid, tenant_id uuid, property_id uuid, case_id uuid,
  subject_id text, participant_role text, visibility_scope text, status text, expires_at timestamptz)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 new_part uuid;
 new_inv uuid;
 vis text;
BEGIN
 invitee := nullif(btrim(invitee), '');
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR p IS NULL OR c IS NULL OR old_part IS NULL OR invitee IS NULL THEN
  RAISE EXCEPTION 'Invalid case participant' USING ERRCODE = '22023';
 END IF;
 IF NOT public.case_actor_can_manage(t, p, c) THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 PERFORM 1 FROM public.transaction_case_participants cp
  WHERE cp.tenant_id = t AND cp.property_id = p AND cp.case_id = c AND cp.id = old_part
    AND cp.status IN ('pending','active') FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002'; END IF;

 SELECT i.participant_id, i.invitation_id, i.visibility_scope
  INTO new_part, new_inv, vis
  FROM public.invite_transaction_case_participant(t, p, c, invitee, scope, role, hash, expiry) i;

 UPDATE public.transaction_case_participants
  SET status = 'replaced', replaced_at = clock_timestamp(), replaced_by_participant_id = new_part
  WHERE tenant_id = t AND id = old_part AND status IN ('pending','active');

 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type, target_subject)
 VALUES (t, p, actor, 'case_participant.replaced', invitee);

 RETURN QUERY SELECT old_part, new_part, new_inv, t, p, c, invitee, role,
  vis, 'pending'::text, expiry;
END $$;
REVOKE ALL ON FUNCTION public.replace_transaction_case_participant(uuid, uuid, uuid, uuid, text, text, text, bytea, timestamptz) FROM PUBLIC;

-- ---------------------------------------------------------------------------
-- Comments / reviews / offers
-- ---------------------------------------------------------------------------
CREATE FUNCTION public.add_transaction_case_comment(
  t uuid, p uuid, c uuid, parent uuid, comment_body text)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, case_id uuid, parent_comment_id uuid,
  author_subject text, body text, created_at timestamptz)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 vis text;
 new_id uuid;
BEGIN
 comment_body := btrim(comment_body);
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR p IS NULL OR c IS NULL
  OR comment_body IS NULL OR length(comment_body) NOT BETWEEN 1 AND 10000 OR comment_body ~ '[[:cntrl:]]' THEN
  RAISE EXCEPTION 'Invalid case comment' USING ERRCODE = '22023';
 END IF;
 vis := public.case_actor_visibility(t, p, c);
 IF vis IS NULL OR vis = 'summary' THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 PERFORM 1 FROM public.transaction_cases cs
  WHERE cs.tenant_id = t AND cs.property_id = p AND cs.id = c
    AND cs.status NOT IN ('closed','cancelled') FOR SHARE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002'; END IF;
 IF parent IS NOT NULL THEN
  PERFORM 1 FROM public.transaction_case_comments cm
   WHERE cm.tenant_id = t AND cm.property_id = p AND cm.case_id = c AND cm.id = parent FOR SHARE;
  IF NOT FOUND THEN RAISE EXCEPTION 'Invalid case comment' USING ERRCODE = '22023'; END IF;
 END IF;

 INSERT INTO public.transaction_case_comments (
  tenant_id, property_id, case_id, parent_comment_id, author_subject, body)
 VALUES (t, p, c, parent, actor, comment_body)
 RETURNING transaction_case_comments.id INTO new_id;

 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type)
 VALUES (t, p, actor, 'case_comment.recorded');

 RETURN QUERY SELECT cm.id, cm.tenant_id, cm.property_id, cm.case_id, cm.parent_comment_id,
  cm.author_subject, cm.body, cm.created_at
  FROM public.transaction_case_comments cm WHERE cm.id = new_id;
END $$;
REVOKE ALL ON FUNCTION public.add_transaction_case_comment(uuid, uuid, uuid, uuid, text) FROM PUBLIC;

CREATE FUNCTION public.open_transaction_case_review(
  t uuid, p uuid, c uuid, reviewer text, scope text, review_instructions text)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, case_id uuid, requested_of_subject text,
  review_scope text, status text, instructions text, created_by text, created_at timestamptz,
  completed_at timestamptz, cancelled_at timestamptz, outcome_findings text, outcome_status text,
  legal_conclusion boolean, notice text)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 new_id uuid;
BEGIN
 reviewer := nullif(btrim(reviewer), '');
 review_instructions := btrim(review_instructions);
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR p IS NULL OR c IS NULL OR reviewer IS NULL OR length(reviewer) NOT BETWEEN 1 AND 255
  OR scope IS NULL OR scope NOT IN ('evidence','documents','offers','full_case')
  OR review_instructions IS NULL OR length(review_instructions) NOT BETWEEN 1 AND 5000 OR review_instructions ~ '[[:cntrl:]]' THEN
  RAISE EXCEPTION 'Invalid case review' USING ERRCODE = '22023';
 END IF;
 IF NOT public.case_actor_can_manage(t, p, c) THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 PERFORM 1 FROM public.transaction_case_participants cp
  WHERE cp.tenant_id = t AND cp.property_id = p AND cp.case_id = c
    AND cp.subject_id = reviewer AND cp.status = 'active'
    AND cp.participant_role IN ('professional_reviewer','case_admin')
    AND (cp.expires_at IS NULL OR cp.expires_at > clock_timestamp())
  FOR SHARE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Invalid case review' USING ERRCODE = '22023'; END IF;

 INSERT INTO public.transaction_case_review_requests (
  tenant_id, property_id, case_id, requested_of_subject, review_scope, instructions, created_by)
 VALUES (t, p, c, reviewer, scope, review_instructions, actor)
 RETURNING transaction_case_review_requests.id INTO new_id;

 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type)
 VALUES (t, p, actor, 'case_review.requested');

 RETURN QUERY SELECT r.id, r.tenant_id, r.property_id, r.case_id, r.requested_of_subject,
  r.review_scope, r.status, r.instructions, r.created_by, r.created_at,
  r.completed_at, r.cancelled_at, r.outcome_findings, r.outcome_status,
  false, r.notice
  FROM public.transaction_case_review_requests r WHERE r.id = new_id;
END $$;
REVOKE ALL ON FUNCTION public.open_transaction_case_review(uuid, uuid, uuid, text, text, text) FROM PUBLIC;

CREATE FUNCTION public.complete_transaction_case_review(
  t uuid, p uuid, c uuid, review uuid, findings text, outcome text)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, case_id uuid, requested_of_subject text,
  review_scope text, status text, instructions text, created_by text, created_at timestamptz,
  completed_at timestamptz, cancelled_at timestamptz, outcome_findings text, outcome_status text,
  legal_conclusion boolean, notice text)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
BEGIN
 findings := btrim(findings);
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR p IS NULL OR c IS NULL OR review IS NULL
  OR findings IS NULL OR length(findings) NOT BETWEEN 1 AND 10000 OR findings ~ '[[:cntrl:]]'
  OR outcome IS NULL OR outcome NOT IN ('noted','needs_more','accepted_workspace') THEN
  RAISE EXCEPTION 'Invalid case review' USING ERRCODE = '22023';
 END IF;
 PERFORM 1 FROM public.transaction_case_review_requests r
  WHERE r.tenant_id = t AND r.property_id = p AND r.case_id = c AND r.id = review
    AND r.status = 'open' AND r.requested_of_subject = actor
  FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002'; END IF;

 UPDATE public.transaction_case_review_requests
  SET status = 'completed', completed_at = clock_timestamp(),
      outcome_findings = findings, outcome_status = outcome
  WHERE tenant_id = t AND id = review AND status = 'open';

 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type)
 VALUES (t, p, actor, 'case_review.completed');

 RETURN QUERY SELECT r.id, r.tenant_id, r.property_id, r.case_id, r.requested_of_subject,
  r.review_scope, r.status, r.instructions, r.created_by, r.created_at,
  r.completed_at, r.cancelled_at, r.outcome_findings, r.outcome_status,
  false, r.notice
  FROM public.transaction_case_review_requests r WHERE r.id = review;
END $$;
REVOKE ALL ON FUNCTION public.complete_transaction_case_review(uuid, uuid, uuid, uuid, text, text) FROM PUBLIC;

CREATE FUNCTION public.cancel_transaction_case_review(t uuid, p uuid, c uuid, review uuid)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, case_id uuid, requested_of_subject text,
  review_scope text, status text, instructions text, created_by text, created_at timestamptz,
  completed_at timestamptz, cancelled_at timestamptz, outcome_findings text, outcome_status text,
  legal_conclusion boolean, notice text)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR p IS NULL OR c IS NULL OR review IS NULL THEN
  RAISE EXCEPTION 'Invalid case review' USING ERRCODE = '22023';
 END IF;
 IF NOT public.case_actor_can_manage(t, p, c) THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 PERFORM 1 FROM public.transaction_case_review_requests r
  WHERE r.tenant_id = t AND r.property_id = p AND r.case_id = c AND r.id = review AND r.status = 'open'
  FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002'; END IF;

 UPDATE public.transaction_case_review_requests
  SET status = 'cancelled', cancelled_at = clock_timestamp()
  WHERE tenant_id = t AND id = review AND status = 'open';

 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type)
 VALUES (t, p, actor, 'case_review.cancelled');

 RETURN QUERY SELECT r.id, r.tenant_id, r.property_id, r.case_id, r.requested_of_subject,
  r.review_scope, r.status, r.instructions, r.created_by, r.created_at,
  r.completed_at, r.cancelled_at, r.outcome_findings, r.outcome_status,
  false, r.notice
  FROM public.transaction_case_review_requests r WHERE r.id = review;
END $$;
REVOKE ALL ON FUNCTION public.cancel_transaction_case_review(uuid, uuid, uuid, uuid) FROM PUBLIC;

CREATE FUNCTION public.submit_transaction_case_offer(
  t uuid, p uuid, c uuid, amount bigint, currency text, validity timestamptz,
  settlement text, terms text, expected_version integer)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, case_id uuid, version_number integer,
  parent_offer_id uuid, status text, amount_minor bigint, currency_code text,
  valid_until timestamptz, offer_effect text, settlement_dependency text,
  legal_binding boolean, terms_summary text, created_by text, created_at timestamptz,
  countered_at timestamptz, withdrawn_at timestamptz, accepted_at timestamptz, expired_at timestamptz,
  notice text)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 vis text;
 tip integer;
 new_id uuid;
BEGIN
 terms := btrim(terms);
 currency := upper(btrim(COALESCE(currency, 'INR')));
 settlement := COALESCE(nullif(btrim(settlement), ''), 'none');
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR p IS NULL OR c IS NULL OR amount IS NULL OR amount < 0
  OR currency !~ '^[A-Z]{3}$'
  OR validity IS NULL OR validity <= clock_timestamp() OR validity > clock_timestamp() + interval '365 days'
  OR settlement NOT IN ('none','external_settlement_required')
  OR terms IS NULL OR length(terms) NOT BETWEEN 1 AND 10000 OR terms ~ '[[:cntrl:]]'
  OR expected_version IS NULL OR expected_version < 0 THEN
  RAISE EXCEPTION 'Invalid case offer' USING ERRCODE = '22023';
 END IF;
 vis := public.case_actor_visibility(t, p, c);
 IF vis IS NULL OR vis NOT IN ('full','offers','review') THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 PERFORM 1 FROM public.transaction_cases cs
  WHERE cs.tenant_id = t AND cs.property_id = p AND cs.id = c
    AND cs.status IN ('open','in_review','offer_pending') FOR SHARE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002'; END IF;

 PERFORM pg_advisory_xact_lock(hashtextextended(t::text || '/case-offer/' || c::text, 0));
 SELECT COALESCE(MAX(o.version_number), 0) INTO tip
  FROM public.transaction_case_offers o
  WHERE o.tenant_id = t AND o.property_id = p AND o.case_id = c;
 IF tip IS DISTINCT FROM expected_version THEN
  RAISE EXCEPTION 'Offer version conflict' USING ERRCODE = '40001';
 END IF;

 UPDATE public.transaction_case_offers
  SET status = 'superseded'
  WHERE tenant_id = t AND property_id = p AND case_id = c AND status = 'submitted';

 INSERT INTO public.transaction_case_offers (
  tenant_id, property_id, case_id, version_number, status, amount_minor, currency_code,
  valid_until, settlement_dependency, terms_summary, created_by)
 VALUES (t, p, c, tip + 1, 'submitted', amount, currency, validity, settlement, terms, actor)
 RETURNING transaction_case_offers.id INTO new_id;

 UPDATE public.transaction_cases SET status = 'offer_pending'
  WHERE tenant_id = t AND id = c AND status IN ('open','in_review');

 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type)
 VALUES (t, p, actor, 'case_offer.submitted');

 RETURN QUERY SELECT o.id, o.tenant_id, o.property_id, o.case_id, o.version_number,
  o.parent_offer_id, o.status, o.amount_minor, o.currency_code, o.valid_until,
  o.offer_effect, o.settlement_dependency, false, o.terms_summary, o.created_by, o.created_at,
  o.countered_at, o.withdrawn_at, o.accepted_at, o.expired_at, o.notice
  FROM public.transaction_case_offers o WHERE o.id = new_id;
END $$;
REVOKE ALL ON FUNCTION public.submit_transaction_case_offer(uuid, uuid, uuid, bigint, text, timestamptz, text, text, integer) FROM PUBLIC;

CREATE FUNCTION public.counter_transaction_case_offer(
  t uuid, p uuid, c uuid, offer uuid, amount bigint, currency text, validity timestamptz,
  settlement text, terms text, expected_version integer)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, case_id uuid, version_number integer,
  parent_offer_id uuid, status text, amount_minor bigint, currency_code text,
  valid_until timestamptz, offer_effect text, settlement_dependency text,
  legal_binding boolean, terms_summary text, created_by text, created_at timestamptz,
  countered_at timestamptz, withdrawn_at timestamptz, accepted_at timestamptz, expired_at timestamptz,
  notice text)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 vis text;
 tip integer;
 parent_ver integer;
 new_id uuid;
BEGIN
 terms := btrim(terms);
 currency := upper(btrim(COALESCE(currency, 'INR')));
 settlement := COALESCE(nullif(btrim(settlement), ''), 'none');
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR p IS NULL OR c IS NULL OR offer IS NULL OR amount IS NULL OR amount < 0
  OR currency !~ '^[A-Z]{3}$'
  OR validity IS NULL OR validity <= clock_timestamp() OR validity > clock_timestamp() + interval '365 days'
  OR settlement NOT IN ('none','external_settlement_required')
  OR terms IS NULL OR length(terms) NOT BETWEEN 1 AND 10000 OR terms ~ '[[:cntrl:]]'
  OR expected_version IS NULL OR expected_version < 1 THEN
  RAISE EXCEPTION 'Invalid case offer' USING ERRCODE = '22023';
 END IF;
 vis := public.case_actor_visibility(t, p, c);
 IF vis IS NULL OR vis NOT IN ('full','offers','review') THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;

 PERFORM pg_advisory_xact_lock(hashtextextended(t::text || '/case-offer/' || c::text, 0));
 SELECT COALESCE(MAX(o.version_number), 0) INTO tip
  FROM public.transaction_case_offers o
  WHERE o.tenant_id = t AND o.property_id = p AND o.case_id = c;
 IF tip IS DISTINCT FROM expected_version THEN
  RAISE EXCEPTION 'Offer version conflict' USING ERRCODE = '40001';
 END IF;
 SELECT o.version_number INTO parent_ver
  FROM public.transaction_case_offers o
  WHERE o.tenant_id = t AND o.property_id = p AND o.case_id = c AND o.id = offer AND o.status = 'submitted'
  FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002'; END IF;

 UPDATE public.transaction_case_offers
  SET status = 'countered', countered_at = clock_timestamp()
  WHERE tenant_id = t AND id = offer AND status = 'submitted';

 INSERT INTO public.transaction_case_offers (
  tenant_id, property_id, case_id, version_number, parent_offer_id, status, amount_minor,
  currency_code, valid_until, settlement_dependency, terms_summary, created_by)
 VALUES (t, p, c, tip + 1, offer, 'submitted', amount, currency, validity, settlement, terms, actor)
 RETURNING transaction_case_offers.id INTO new_id;

 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type)
 VALUES (t, p, actor, 'case_offer.countered');

 RETURN QUERY SELECT o.id, o.tenant_id, o.property_id, o.case_id, o.version_number,
  o.parent_offer_id, o.status, o.amount_minor, o.currency_code, o.valid_until,
  o.offer_effect, o.settlement_dependency, false, o.terms_summary, o.created_by, o.created_at,
  o.countered_at, o.withdrawn_at, o.accepted_at, o.expired_at, o.notice
  FROM public.transaction_case_offers o WHERE o.id = new_id;
END $$;
REVOKE ALL ON FUNCTION public.counter_transaction_case_offer(uuid, uuid, uuid, uuid, bigint, text, timestamptz, text, text, integer) FROM PUBLIC;

CREATE FUNCTION public.withdraw_transaction_case_offer(
  t uuid, p uuid, c uuid, offer uuid, expected_version integer)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, case_id uuid, version_number integer,
  parent_offer_id uuid, status text, amount_minor bigint, currency_code text,
  valid_until timestamptz, offer_effect text, settlement_dependency text,
  legal_binding boolean, terms_summary text, created_by text, created_at timestamptz,
  countered_at timestamptz, withdrawn_at timestamptz, accepted_at timestamptz, expired_at timestamptz,
  notice text)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 tip integer;
 author text;
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR p IS NULL OR c IS NULL OR offer IS NULL OR expected_version IS NULL OR expected_version < 1 THEN
  RAISE EXCEPTION 'Invalid case offer' USING ERRCODE = '22023';
 END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended(t::text || '/case-offer/' || c::text, 0));
 SELECT COALESCE(MAX(o.version_number), 0) INTO tip
  FROM public.transaction_case_offers o
  WHERE o.tenant_id = t AND o.property_id = p AND o.case_id = c;
 IF tip IS DISTINCT FROM expected_version THEN
  RAISE EXCEPTION 'Offer version conflict' USING ERRCODE = '40001';
 END IF;
 SELECT o.created_by INTO author
  FROM public.transaction_case_offers o
  WHERE o.tenant_id = t AND o.property_id = p AND o.case_id = c AND o.id = offer AND o.status = 'submitted'
  FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002'; END IF;
 IF author IS DISTINCT FROM actor AND NOT public.case_actor_can_manage(t, p, c) THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;

 UPDATE public.transaction_case_offers
  SET status = 'withdrawn', withdrawn_at = clock_timestamp()
  WHERE tenant_id = t AND id = offer AND status = 'submitted';

 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type)
 VALUES (t, p, actor, 'case_offer.withdrawn');

 RETURN QUERY SELECT o.id, o.tenant_id, o.property_id, o.case_id, o.version_number,
  o.parent_offer_id, o.status, o.amount_minor, o.currency_code, o.valid_until,
  o.offer_effect, o.settlement_dependency, false, o.terms_summary, o.created_by, o.created_at,
  o.countered_at, o.withdrawn_at, o.accepted_at, o.expired_at, o.notice
  FROM public.transaction_case_offers o WHERE o.id = offer;
END $$;
REVOKE ALL ON FUNCTION public.withdraw_transaction_case_offer(uuid, uuid, uuid, uuid, integer) FROM PUBLIC;

CREATE FUNCTION public.accept_transaction_case_offer(
  t uuid, p uuid, c uuid, offer uuid, expected_version integer)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, case_id uuid, version_number integer,
  parent_offer_id uuid, status text, amount_minor bigint, currency_code text,
  valid_until timestamptz, offer_effect text, settlement_dependency text,
  legal_binding boolean, terms_summary text, created_by text, created_at timestamptz,
  countered_at timestamptz, withdrawn_at timestamptz, accepted_at timestamptz, expired_at timestamptz,
  notice text)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 tip integer;
 author text;
 validity timestamptz;
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR p IS NULL OR c IS NULL OR offer IS NULL OR expected_version IS NULL OR expected_version < 1 THEN
  RAISE EXCEPTION 'Invalid case offer' USING ERRCODE = '22023';
 END IF;
 IF public.case_actor_visibility(t, p, c) IS NULL
    OR public.case_actor_visibility(t, p, c) NOT IN ('full','offers','review') THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended(t::text || '/case-offer/' || c::text, 0));
 SELECT COALESCE(MAX(o.version_number), 0) INTO tip
  FROM public.transaction_case_offers o
  WHERE o.tenant_id = t AND o.property_id = p AND o.case_id = c;
 IF tip IS DISTINCT FROM expected_version THEN
  RAISE EXCEPTION 'Offer version conflict' USING ERRCODE = '40001';
 END IF;
 SELECT o.created_by, o.valid_until INTO author, validity
  FROM public.transaction_case_offers o
  WHERE o.tenant_id = t AND o.property_id = p AND o.case_id = c AND o.id = offer AND o.status = 'submitted'
  FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002'; END IF;
 IF author = actor THEN
  RAISE EXCEPTION 'Invalid case offer' USING ERRCODE = '22023';
 END IF;
 IF validity <= clock_timestamp() THEN
  UPDATE public.transaction_case_offers
   SET status = 'expired', expired_at = clock_timestamp()
   WHERE tenant_id = t AND id = offer;
  INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type)
  VALUES (t, p, actor, 'case_offer.expired');
  RAISE EXCEPTION 'Invalid case offer' USING ERRCODE = '22023';
 END IF;

 UPDATE public.transaction_case_offers
  SET status = 'accepted', accepted_at = clock_timestamp()
  WHERE tenant_id = t AND id = offer AND status = 'submitted';

 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type)
 VALUES (t, p, actor, 'case_offer.accepted');

 RETURN QUERY SELECT o.id, o.tenant_id, o.property_id, o.case_id, o.version_number,
  o.parent_offer_id, o.status, o.amount_minor, o.currency_code, o.valid_until,
  o.offer_effect, o.settlement_dependency, false, o.terms_summary, o.created_by, o.created_at,
  o.countered_at, o.withdrawn_at, o.accepted_at, o.expired_at, o.notice
  FROM public.transaction_case_offers o WHERE o.id = offer;
END $$;
REVOKE ALL ON FUNCTION public.accept_transaction_case_offer(uuid, uuid, uuid, uuid, integer) FROM PUBLIC;

-- ---------------------------------------------------------------------------
-- Hook invitation accept/revoke into case participant activation
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.accept_property_invitation(t uuid, inv uuid, hash bytea)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, invitee_subject text, invited_by text,
  permission_scope text, participant_role text, status text,
  expires_at timestamptz, created_at timestamptz, responded_at timestamptz, revoked_at timestamptz)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 prop uuid;
 scope text;
 expiry timestamptz;
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR inv IS NULL OR hash IS NULL OR octet_length(hash) <> 32 THEN
  RAISE EXCEPTION 'Invalid invitation' USING ERRCODE = '22023';
 END IF;
 PERFORM 1 FROM public.tenant_memberships
  WHERE tenant_id = t AND subject_id = actor FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended(t::text || '/invite-accept/' || inv::text, 0));
 SELECT i.property_id, i.permission_scope, i.expires_at
  INTO prop, scope, expiry
  FROM public.property_participant_invitations i
  WHERE i.tenant_id = t AND i.id = inv
    AND i.invitee_subject = actor
    AND i.status = 'pending'
    AND i.token_hash = hash
    AND i.expires_at > clock_timestamp()
  FOR UPDATE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 PERFORM 1 FROM public.properties WHERE tenant_id = t AND id = prop FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;

 INSERT INTO public.property_read_grants(tenant_id, property_id, subject_id, expires_at)
 VALUES (t, prop, actor, expiry)
 ON CONFLICT (tenant_id, property_id, subject_id)
 DO UPDATE SET revoked = false, expires_at = EXCLUDED.expires_at;
 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type, target_subject, access_expires_at)
 VALUES (t, prop, actor, 'access.granted', actor, expiry);

 IF scope = 'write' THEN
  INSERT INTO public.property_write_grants(tenant_id, property_id, subject_id, expires_at)
  VALUES (t, prop, actor, expiry)
  ON CONFLICT (tenant_id, property_id, subject_id)
  DO UPDATE SET revoked = false, expires_at = EXCLUDED.expires_at;
  INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type, target_subject, access_expires_at)
  VALUES (t, prop, actor, 'write.granted', actor, expiry);
 END IF;

 UPDATE public.property_participant_invitations
  SET status = 'accepted', responded_at = clock_timestamp()
  WHERE tenant_id = t AND id = inv AND status = 'pending';
 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type, target_subject)
 VALUES (t, prop, actor, 'invitation.accepted', actor);

 UPDATE public.transaction_case_participants
  SET status = 'active', activated_at = clock_timestamp()
  WHERE tenant_id = t AND property_id = prop AND invitation_id = inv AND status = 'pending';
 IF FOUND THEN
  INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type, target_subject)
  VALUES (t, prop, actor, 'case_participant.activated', actor);
 END IF;

 RETURN QUERY SELECT i.id, i.tenant_id, i.property_id, i.invitee_subject, i.invited_by,
  i.permission_scope, i.participant_role, i.status,
  i.expires_at, i.created_at, i.responded_at, i.revoked_at
  FROM public.property_participant_invitations i WHERE i.id = inv;
END $$;

CREATE OR REPLACE FUNCTION public.revoke_property_invitation(t uuid, p uuid, inv uuid)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, invitee_subject text, invited_by text,
  permission_scope text, participant_role text, status text,
  expires_at timestamptz, created_at timestamptz, responded_at timestamptz, revoked_at timestamptz)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 invitee text;
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR p IS NULL OR inv IS NULL THEN
  RAISE EXCEPTION 'Invalid invitation' USING ERRCODE = '22023';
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
 SELECT i.invitee_subject INTO invitee
  FROM public.property_participant_invitations i
  WHERE i.tenant_id = t AND i.property_id = p AND i.id = inv AND i.status = 'pending'
  FOR UPDATE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 UPDATE public.property_participant_invitations
  SET status = 'revoked', revoked_at = clock_timestamp()
  WHERE tenant_id = t AND id = inv AND status = 'pending';
 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type, target_subject)
 VALUES (t, p, actor, 'invitation.revoked', invitee);

 UPDATE public.transaction_case_participants
  SET status = 'revoked', revoked_at = clock_timestamp()
  WHERE tenant_id = t AND property_id = p AND invitation_id = inv AND status IN ('pending','active');
 IF FOUND THEN
  INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type, target_subject)
  VALUES (t, p, actor, 'case_participant.revoked', invitee);
 END IF;

 RETURN QUERY SELECT i.id, i.tenant_id, i.property_id, i.invitee_subject, i.invited_by,
  i.permission_scope, i.participant_role, i.status,
  i.expires_at, i.created_at, i.responded_at, i.revoked_at
  FROM public.property_participant_invitations i WHERE i.id = inv;
END $$;

-- ---------------------------------------------------------------------------
-- Consent-filtered case history export
-- ---------------------------------------------------------------------------
CREATE FUNCTION public.export_transaction_case_history(t uuid, p uuid, c uuid)
 RETURNS TABLE (
  event_type text, actor_subject text, recorded_at timestamptz,
  target_subject text, disclosure text, evidence_ref text, consent_id uuid)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 consent uuid;
 vis text;
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR p IS NULL OR c IS NULL THEN
  RAISE EXCEPTION 'Invalid transaction case' USING ERRCODE = '22023';
 END IF;
 vis := public.case_actor_visibility(t, p, c);
 IF vis IS NULL THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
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
 SELECT cons.id INTO consent FROM public.property_consents cons
  WHERE cons.tenant_id = t AND cons.property_id = p
    AND cons.purpose = 'case_history_export' AND cons.revoked_at IS NULL
  FOR SHARE;
 IF consent IS NULL THEN
  RAISE EXCEPTION 'Case history consent required' USING ERRCODE = '22023';
 END IF;

 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type, consent_id)
 VALUES (t, p, actor, 'case_history.exported', consent);

 RETURN QUERY
 SELECT ae.event_type, ae.actor_subject, ae.recorded_at, ae.target_subject,
  CASE
   WHEN ae.event_type LIKE 'case_offer.%' AND vis = 'summary' THEN 'offer_event_redacted'
   WHEN ae.event_type LIKE 'case_offer.%' AND vis = 'collaboration' THEN 'offer_event_redacted'
   WHEN ae.event_type LIKE 'invitation.%' AND vis = 'summary' AND ae.target_subject IS DISTINCT FROM actor THEN 'participant_redacted'
   ELSE 'disclosed'
  END AS disclosure,
  CASE
   WHEN ae.document_id IS NOT NULL THEN 'document:' || ae.document_id::text
   WHEN ae.claim_id IS NOT NULL THEN 'claim:' || ae.claim_id::text
   WHEN ae.review_id IS NOT NULL THEN 'review:' || ae.review_id::text
   WHEN ae.identifier_id IS NOT NULL THEN 'identifier:' || ae.identifier_id::text
   WHEN ae.consent_id IS NOT NULL THEN 'consent:' || ae.consent_id::text
   ELSE NULL
  END AS evidence_ref,
  consent
 FROM public.property_audit_events ae
 WHERE ae.tenant_id = t AND ae.property_id = p
   AND (
    ae.event_type LIKE 'case.%'
    OR ae.event_type LIKE 'case_participant.%'
    OR ae.event_type LIKE 'case_comment.%'
    OR ae.event_type LIKE 'case_review.%'
    OR ae.event_type LIKE 'case_offer.%'
    OR ae.event_type LIKE 'case_history.%'
    OR ae.event_type LIKE 'invitation.%'
    OR ae.event_type LIKE 'evidence_request.%'
    OR ae.event_type LIKE 'diligence.%'
   )
   AND (
    vis = 'full'
    OR (vis = 'review' AND ae.event_type NOT LIKE 'case_offer.%')
    OR (vis = 'offers' AND ae.event_type NOT LIKE 'evidence_request.%')
    OR (vis = 'collaboration' AND ae.event_type NOT LIKE 'case_offer.%')
    OR (vis = 'summary' AND ae.event_type IN (
         'case.opened','case.transitioned','case.closed','case.cancelled',
         'case_participant.added','case_participant.activated','case_participant.revoked',
         'case_history.exported'))
   )
 ORDER BY ae.recorded_at ASC, ae.event_type ASC
 LIMIT 500;
END $$;
REVOKE ALL ON FUNCTION public.export_transaction_case_history(uuid, uuid, uuid) FROM PUBLIC;

-- Explicit refusal: no payment settlement helpers and no expanded offer effects.
DO $$
BEGIN
 IF to_regprocedure('public.settle_transaction_case_payment(uuid,uuid,uuid)') IS NOT NULL
  OR to_regprocedure('public.assert_binding_case_offer(uuid,uuid,uuid)') IS NOT NULL THEN
  RAISE EXCEPTION 'Settlement / binding-offer helpers must not exist in this slice';
 END IF;
END $$;

DO $$
BEGIN
 IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'oydp_app') THEN
  REVOKE ALL ON TABLE public.transaction_cases FROM oydp_app;
  REVOKE ALL ON TABLE public.transaction_case_participants FROM oydp_app;
  REVOKE ALL ON TABLE public.transaction_case_comments FROM oydp_app;
  REVOKE ALL ON TABLE public.transaction_case_review_requests FROM oydp_app;
  REVOKE ALL ON TABLE public.transaction_case_offers FROM oydp_app;
  GRANT SELECT ON TABLE public.transaction_cases TO oydp_app;
  GRANT SELECT ON TABLE public.transaction_case_participants TO oydp_app;
  GRANT SELECT ON TABLE public.transaction_case_comments TO oydp_app;
  GRANT SELECT ON TABLE public.transaction_case_review_requests TO oydp_app;
  GRANT SELECT ON TABLE public.transaction_case_offers TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.case_actor_visibility(uuid, uuid, uuid) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.case_actor_can_manage(uuid, uuid, uuid) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.open_transaction_case(uuid, uuid, text, text, uuid) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.transition_transaction_case(uuid, uuid, uuid, text) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.invite_transaction_case_participant(uuid, uuid, uuid, text, text, text, bytea, timestamptz) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.revoke_transaction_case_participant(uuid, uuid, uuid, uuid) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.replace_transaction_case_participant(uuid, uuid, uuid, uuid, text, text, text, bytea, timestamptz) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.add_transaction_case_comment(uuid, uuid, uuid, uuid, text) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.open_transaction_case_review(uuid, uuid, uuid, text, text, text) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.complete_transaction_case_review(uuid, uuid, uuid, uuid, text, text) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.cancel_transaction_case_review(uuid, uuid, uuid, uuid) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.submit_transaction_case_offer(uuid, uuid, uuid, bigint, text, timestamptz, text, text, integer) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.counter_transaction_case_offer(uuid, uuid, uuid, uuid, bigint, text, timestamptz, text, text, integer) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.withdraw_transaction_case_offer(uuid, uuid, uuid, uuid, integer) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.accept_transaction_case_offer(uuid, uuid, uuid, uuid, integer) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.export_transaction_case_history(uuid, uuid, uuid) TO oydp_app;
  REVOKE ALL ON FUNCTION public.reject_transaction_case_rewrite() FROM oydp_app;
  REVOKE ALL ON FUNCTION public.reject_transaction_case_unsafe_update() FROM oydp_app;
  REVOKE ALL ON FUNCTION public.reject_case_participant_rewrite() FROM oydp_app;
  REVOKE ALL ON FUNCTION public.reject_case_participant_unsafe_update() FROM oydp_app;
  REVOKE ALL ON FUNCTION public.reject_case_comment_rewrite() FROM oydp_app;
  REVOKE ALL ON FUNCTION public.reject_case_review_rewrite() FROM oydp_app;
  REVOKE ALL ON FUNCTION public.reject_case_review_unsafe_update() FROM oydp_app;
  REVOKE ALL ON FUNCTION public.reject_case_offer_rewrite() FROM oydp_app;
  REVOKE ALL ON FUNCTION public.reject_case_offer_unsafe_update() FROM oydp_app;
 END IF;
END $$;
