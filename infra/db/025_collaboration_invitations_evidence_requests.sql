-- E03 collaboration slice: participant invitations + diligence evidence requests.
-- Follows 024_passport_and_ownership_actions.sql.
-- Acceptance grants scoped read/write via existing grant tables. Not membership discovery.
-- Evidence request submission/review is workspace tracking only — never legal verification.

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
  'evidence_request.closed','evidence_request.cancelled'));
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
 OR (event_type IN ('consent.recorded','consent.revoked','packet.exported','passport.version_recorded') AND target_subject IS NULL AND access_expires_at IS NULL AND claim_id IS NULL AND correction_id IS NULL AND document_id IS NULL AND identifier_id IS NULL AND review_id IS NULL AND consent_id IS NOT NULL)
 OR (event_type IN (
      'diligence.opened','diligence.noted','diligence.closed','conflict.disposition_recorded',
      'dedup.candidate_recorded','dedup.review_recorded',
      'ownership_action.opened','ownership_action.completed','ownership_action.cancelled',
      'evidence_request.opened','evidence_request.submitted','evidence_request.reviewed',
      'evidence_request.closed','evidence_request.cancelled')
     AND target_subject IS NULL AND access_expires_at IS NULL AND claim_id IS NULL AND correction_id IS NULL
     AND document_id IS NULL AND identifier_id IS NULL AND review_id IS NULL AND consent_id IS NULL)
 OR (event_type IN ('invitation.created','invitation.accepted','invitation.rejected','invitation.revoked')
     AND target_subject IS NOT NULL AND access_expires_at IS NULL AND claim_id IS NULL AND correction_id IS NULL
     AND document_id IS NULL AND identifier_id IS NULL AND review_id IS NULL AND consent_id IS NULL));

-- ---------------------------------------------------------------------------
-- Participant invitations (hashed token; plaintext never stored)
-- ---------------------------------------------------------------------------
CREATE TABLE public.property_participant_invitations (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 property_id uuid NOT NULL,
 invitee_subject text NOT NULL CHECK (length(invitee_subject) BETWEEN 1 AND 255),
 invited_by text NOT NULL CHECK (length(invited_by) BETWEEN 1 AND 255),
 permission_scope text NOT NULL CHECK (permission_scope IN ('read','write')),
 participant_role text NOT NULL CHECK (participant_role IN ('viewer','diligence_collaborator','professional_reviewer')),
 status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','accepted','rejected','revoked')),
 token_hash bytea NOT NULL CHECK (octet_length(token_hash) = 32),
 expires_at timestamptz NOT NULL,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 responded_at timestamptz,
 revoked_at timestamptz,
 UNIQUE (tenant_id, id),
 UNIQUE (tenant_id, property_id, id),
 UNIQUE (tenant_id, token_hash),
 FOREIGN KEY (tenant_id, property_id) REFERENCES public.properties (tenant_id, id),
 CHECK (
  (status = 'pending' AND responded_at IS NULL AND revoked_at IS NULL)
  OR (status = 'accepted' AND responded_at IS NOT NULL AND revoked_at IS NULL)
  OR (status = 'rejected' AND responded_at IS NOT NULL AND revoked_at IS NULL)
  OR (status = 'revoked' AND revoked_at IS NOT NULL)
 ),
 CHECK (invitee_subject <> invited_by)
);
CREATE INDEX property_participant_invitations_page_idx
 ON public.property_participant_invitations (tenant_id, property_id, created_at DESC, id DESC);
CREATE INDEX property_participant_invitations_invitee_idx
 ON public.property_participant_invitations (tenant_id, invitee_subject, created_at DESC, id DESC);
ALTER TABLE public.property_participant_invitations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.property_participant_invitations FORCE ROW LEVEL SECURITY;
-- Property readers may list invitations for properties they can already read.
CREATE POLICY invitation_property_read ON public.property_participant_invitations FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND EXISTS (
  SELECT 1 FROM public.properties p
  WHERE p.tenant_id = property_participant_invitations.tenant_id
    AND p.id = property_participant_invitations.property_id)
);
-- Invitees may see invitations addressed to them before they hold property ACL.
CREATE POLICY invitation_invitee_read ON public.property_participant_invitations FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND invitee_subject = nullif(current_setting('app.subject_id', true), '')
);
REVOKE ALL ON public.property_participant_invitations FROM PUBLIC;

CREATE FUNCTION public.reject_invitation_rewrite()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 RAISE EXCEPTION 'Participant invitations are append-only except status transitions via helpers' USING ERRCODE = '42501';
END $$;
REVOKE ALL ON FUNCTION public.reject_invitation_rewrite() FROM PUBLIC;

CREATE FUNCTION public.reject_invitation_unsafe_update()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 IF NEW.id IS DISTINCT FROM OLD.id
  OR NEW.tenant_id IS DISTINCT FROM OLD.tenant_id
  OR NEW.property_id IS DISTINCT FROM OLD.property_id
  OR NEW.invitee_subject IS DISTINCT FROM OLD.invitee_subject
  OR NEW.invited_by IS DISTINCT FROM OLD.invited_by
  OR NEW.permission_scope IS DISTINCT FROM OLD.permission_scope
  OR NEW.participant_role IS DISTINCT FROM OLD.participant_role
  OR NEW.token_hash IS DISTINCT FROM OLD.token_hash
  OR NEW.expires_at IS DISTINCT FROM OLD.expires_at
  OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
  RAISE EXCEPTION 'Participant invitations are append-only except status transitions via helpers' USING ERRCODE = '42501';
 END IF;
 RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION public.reject_invitation_unsafe_update() FROM PUBLIC;

CREATE TRIGGER property_participant_invitations_guard_update
 BEFORE UPDATE ON public.property_participant_invitations
 FOR EACH ROW EXECUTE FUNCTION public.reject_invitation_unsafe_update();
CREATE TRIGGER property_participant_invitations_no_delete
 BEFORE DELETE ON public.property_participant_invitations
 FOR EACH ROW EXECUTE FUNCTION public.reject_invitation_rewrite();
CREATE TRIGGER property_participant_invitations_no_truncate
 BEFORE TRUNCATE ON public.property_participant_invitations
 FOR EACH STATEMENT EXECUTE FUNCTION public.reject_invitation_rewrite();

-- ---------------------------------------------------------------------------
-- Diligence evidence requests / submissions / reviews
-- ---------------------------------------------------------------------------
CREATE TABLE public.diligence_evidence_requests (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 property_id uuid NOT NULL,
 diligence_request_id uuid NOT NULL,
 category text NOT NULL CHECK (category IN ('title_document','survey','tax','identity','other')),
 description text NOT NULL CHECK (length(btrim(description)) BETWEEN 1 AND 10000),
 responsible_subject text NOT NULL CHECK (length(responsible_subject) BETWEEN 1 AND 255),
 due_at timestamptz,
 status text NOT NULL DEFAULT 'open' CHECK (status IN ('open','submitted','reviewed','closed','cancelled')),
 created_by text NOT NULL CHECK (length(created_by) BETWEEN 1 AND 255),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 submitted_at timestamptz,
 reviewed_at timestamptz,
 closed_at timestamptz,
 cancelled_at timestamptz,
 legal_verification_claimed boolean NOT NULL DEFAULT false CHECK (legal_verification_claimed = false),
 notice text NOT NULL DEFAULT
  'Diligence evidence request only. Workspace tracking; submission or review is not legal verification.'
  CHECK (length(notice) BETWEEN 1 AND 500),
 UNIQUE (tenant_id, id),
 UNIQUE (tenant_id, property_id, id),
 FOREIGN KEY (tenant_id, property_id) REFERENCES public.properties (tenant_id, id),
 FOREIGN KEY (tenant_id, property_id, diligence_request_id)
  REFERENCES public.diligence_requests (tenant_id, property_id, id),
 CHECK (
  (status = 'open' AND submitted_at IS NULL AND reviewed_at IS NULL AND closed_at IS NULL AND cancelled_at IS NULL)
  OR (status = 'submitted' AND submitted_at IS NOT NULL AND reviewed_at IS NULL AND closed_at IS NULL AND cancelled_at IS NULL)
  OR (status = 'reviewed' AND submitted_at IS NOT NULL AND reviewed_at IS NOT NULL AND closed_at IS NULL AND cancelled_at IS NULL)
  OR (status = 'closed' AND closed_at IS NOT NULL AND cancelled_at IS NULL)
  OR (status = 'cancelled' AND cancelled_at IS NOT NULL AND closed_at IS NULL)
 )
);
CREATE INDEX diligence_evidence_requests_page_idx
 ON public.diligence_evidence_requests (tenant_id, property_id, created_at DESC, id DESC);
ALTER TABLE public.diligence_evidence_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.diligence_evidence_requests FORCE ROW LEVEL SECURITY;
CREATE POLICY evidence_request_read ON public.diligence_evidence_requests FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND EXISTS (
  SELECT 1 FROM public.properties p
  WHERE p.tenant_id = diligence_evidence_requests.tenant_id
    AND p.id = diligence_evidence_requests.property_id)
);
REVOKE ALL ON public.diligence_evidence_requests FROM PUBLIC;

CREATE FUNCTION public.reject_evidence_request_rewrite()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 RAISE EXCEPTION 'Diligence evidence requests are append-only except status transitions via helpers' USING ERRCODE = '42501';
END $$;
REVOKE ALL ON FUNCTION public.reject_evidence_request_rewrite() FROM PUBLIC;

CREATE FUNCTION public.reject_evidence_request_unsafe_update()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 IF NEW.id IS DISTINCT FROM OLD.id
  OR NEW.tenant_id IS DISTINCT FROM OLD.tenant_id
  OR NEW.property_id IS DISTINCT FROM OLD.property_id
  OR NEW.diligence_request_id IS DISTINCT FROM OLD.diligence_request_id
  OR NEW.category IS DISTINCT FROM OLD.category
  OR NEW.description IS DISTINCT FROM OLD.description
  OR NEW.responsible_subject IS DISTINCT FROM OLD.responsible_subject
  OR NEW.due_at IS DISTINCT FROM OLD.due_at
  OR NEW.created_by IS DISTINCT FROM OLD.created_by
  OR NEW.created_at IS DISTINCT FROM OLD.created_at
  OR NEW.legal_verification_claimed IS DISTINCT FROM OLD.legal_verification_claimed
  OR NEW.notice IS DISTINCT FROM OLD.notice
  OR NEW.legal_verification_claimed IS DISTINCT FROM false THEN
  RAISE EXCEPTION 'Diligence evidence requests are append-only except status transitions via helpers' USING ERRCODE = '42501';
 END IF;
 RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION public.reject_evidence_request_unsafe_update() FROM PUBLIC;

CREATE TRIGGER diligence_evidence_requests_guard_update
 BEFORE UPDATE ON public.diligence_evidence_requests
 FOR EACH ROW EXECUTE FUNCTION public.reject_evidence_request_unsafe_update();
CREATE TRIGGER diligence_evidence_requests_no_delete
 BEFORE DELETE ON public.diligence_evidence_requests
 FOR EACH ROW EXECUTE FUNCTION public.reject_evidence_request_rewrite();
CREATE TRIGGER diligence_evidence_requests_no_truncate
 BEFORE TRUNCATE ON public.diligence_evidence_requests
 FOR EACH STATEMENT EXECUTE FUNCTION public.reject_evidence_request_rewrite();

CREATE TABLE public.diligence_evidence_submissions (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 property_id uuid NOT NULL,
 evidence_request_id uuid NOT NULL,
 submitted_by text NOT NULL CHECK (length(submitted_by) BETWEEN 1 AND 255),
 document_id uuid,
 claim_id uuid,
 note text CHECK (note IS NULL OR length(btrim(note)) BETWEEN 1 AND 5000),
 submitted_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 legal_verification_claimed boolean NOT NULL DEFAULT false CHECK (legal_verification_claimed = false),
 UNIQUE (tenant_id, id),
 UNIQUE (tenant_id, property_id, evidence_request_id, id),
 FOREIGN KEY (tenant_id, property_id, evidence_request_id)
  REFERENCES public.diligence_evidence_requests (tenant_id, property_id, id),
 CHECK (document_id IS NOT NULL OR claim_id IS NOT NULL)
);
CREATE INDEX diligence_evidence_submissions_page_idx
 ON public.diligence_evidence_submissions (tenant_id, property_id, evidence_request_id, submitted_at DESC, id DESC);
ALTER TABLE public.diligence_evidence_submissions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.diligence_evidence_submissions FORCE ROW LEVEL SECURITY;
CREATE POLICY evidence_submission_read ON public.diligence_evidence_submissions FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND EXISTS (
  SELECT 1 FROM public.properties p
  WHERE p.tenant_id = diligence_evidence_submissions.tenant_id
    AND p.id = diligence_evidence_submissions.property_id)
);
REVOKE ALL ON public.diligence_evidence_submissions FROM PUBLIC;

CREATE FUNCTION public.reject_evidence_submission_rewrite()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 RAISE EXCEPTION 'Diligence evidence submissions are append-only' USING ERRCODE = '42501';
END $$;
REVOKE ALL ON FUNCTION public.reject_evidence_submission_rewrite() FROM PUBLIC;

CREATE TRIGGER diligence_evidence_submissions_no_update
 BEFORE UPDATE ON public.diligence_evidence_submissions
 FOR EACH ROW EXECUTE FUNCTION public.reject_evidence_submission_rewrite();
CREATE TRIGGER diligence_evidence_submissions_no_delete
 BEFORE DELETE ON public.diligence_evidence_submissions
 FOR EACH ROW EXECUTE FUNCTION public.reject_evidence_submission_rewrite();
CREATE TRIGGER diligence_evidence_submissions_no_truncate
 BEFORE TRUNCATE ON public.diligence_evidence_submissions
 FOR EACH STATEMENT EXECUTE FUNCTION public.reject_evidence_submission_rewrite();

CREATE TABLE public.diligence_evidence_request_reviews (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 property_id uuid NOT NULL,
 evidence_request_id uuid NOT NULL,
 reviewer_subject text NOT NULL CHECK (length(reviewer_subject) BETWEEN 1 AND 255),
 findings text NOT NULL CHECK (length(btrim(findings)) BETWEEN 1 AND 5000),
 review_status text NOT NULL CHECK (review_status IN ('noted','needs_more','accepted_workspace')),
 document_id uuid,
 claim_id uuid,
 professional_review_id uuid,
 recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 legal_conclusion boolean NOT NULL DEFAULT false CHECK (legal_conclusion = false),
 notice text NOT NULL DEFAULT
  'Workspace evidence-request review only. Not legal certification or a title conclusion.'
  CHECK (length(notice) BETWEEN 1 AND 500),
 UNIQUE (tenant_id, id),
 UNIQUE (tenant_id, property_id, evidence_request_id, id),
 FOREIGN KEY (tenant_id, property_id, evidence_request_id)
  REFERENCES public.diligence_evidence_requests (tenant_id, property_id, id)
);
CREATE INDEX diligence_evidence_request_reviews_page_idx
 ON public.diligence_evidence_request_reviews (tenant_id, property_id, evidence_request_id, recorded_at DESC, id DESC);
ALTER TABLE public.diligence_evidence_request_reviews ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.diligence_evidence_request_reviews FORCE ROW LEVEL SECURITY;
CREATE POLICY evidence_request_review_read ON public.diligence_evidence_request_reviews FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND EXISTS (
  SELECT 1 FROM public.properties p
  WHERE p.tenant_id = diligence_evidence_request_reviews.tenant_id
    AND p.id = diligence_evidence_request_reviews.property_id)
);
REVOKE ALL ON public.diligence_evidence_request_reviews FROM PUBLIC;

CREATE FUNCTION public.reject_evidence_request_review_rewrite()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 RAISE EXCEPTION 'Diligence evidence-request reviews are append-only' USING ERRCODE = '42501';
END $$;
REVOKE ALL ON FUNCTION public.reject_evidence_request_review_rewrite() FROM PUBLIC;

CREATE TRIGGER diligence_evidence_request_reviews_no_update
 BEFORE UPDATE ON public.diligence_evidence_request_reviews
 FOR EACH ROW EXECUTE FUNCTION public.reject_evidence_request_review_rewrite();
CREATE TRIGGER diligence_evidence_request_reviews_no_delete
 BEFORE DELETE ON public.diligence_evidence_request_reviews
 FOR EACH ROW EXECUTE FUNCTION public.reject_evidence_request_review_rewrite();
CREATE TRIGGER diligence_evidence_request_reviews_no_truncate
 BEFORE TRUNCATE ON public.diligence_evidence_request_reviews
 FOR EACH STATEMENT EXECUTE FUNCTION public.reject_evidence_request_review_rewrite();

-- ---------------------------------------------------------------------------
-- Invitation helpers
-- ---------------------------------------------------------------------------
CREATE FUNCTION public.create_property_invitation(
  t uuid, p uuid, invitee text, scope text, role text, hash bytea, expiry timestamptz)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, invitee_subject text, invited_by text,
  permission_scope text, participant_role text, status text,
  expires_at timestamptz, created_at timestamptz, responded_at timestamptz, revoked_at timestamptz)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 new_id uuid;
BEGIN
 invitee := nullif(btrim(invitee), '');
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR p IS NULL OR invitee IS NULL OR length(invitee) NOT BETWEEN 1 AND 255
  OR scope IS NULL OR scope NOT IN ('read','write')
  OR role IS NULL OR role NOT IN ('viewer','diligence_collaborator','professional_reviewer')
  OR hash IS NULL OR octet_length(hash) <> 32
  OR expiry IS NULL OR expiry <= clock_timestamp() OR expiry > clock_timestamp() + interval '30 days'
  OR invitee = actor THEN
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
 PERFORM 1 FROM public.tenant_memberships
  WHERE tenant_id = t AND subject_id = invitee FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended(t::text || '/invite/' || p::text || '/' || invitee, 0));

 INSERT INTO public.property_participant_invitations(
  tenant_id, property_id, invitee_subject, invited_by, permission_scope, participant_role, token_hash, expires_at)
 VALUES (t, p, invitee, actor, scope, role, hash, expiry)
 RETURNING property_participant_invitations.id INTO new_id;

 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type, target_subject)
 VALUES (t, p, actor, 'invitation.created', invitee);

 RETURN QUERY SELECT i.id, i.tenant_id, i.property_id, i.invitee_subject, i.invited_by,
  i.permission_scope, i.participant_role, i.status,
  i.expires_at, i.created_at, i.responded_at, i.revoked_at
  FROM public.property_participant_invitations i WHERE i.id = new_id;
END $$;
REVOKE ALL ON FUNCTION public.create_property_invitation(uuid, uuid, text, text, text, bytea, timestamptz) FROM PUBLIC;

CREATE FUNCTION public.accept_property_invitation(t uuid, inv uuid, hash bytea)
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

 RETURN QUERY SELECT i.id, i.tenant_id, i.property_id, i.invitee_subject, i.invited_by,
  i.permission_scope, i.participant_role, i.status,
  i.expires_at, i.created_at, i.responded_at, i.revoked_at
  FROM public.property_participant_invitations i WHERE i.id = inv;
END $$;
REVOKE ALL ON FUNCTION public.accept_property_invitation(uuid, uuid, bytea) FROM PUBLIC;

CREATE FUNCTION public.reject_property_invitation(t uuid, inv uuid, hash bytea)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, invitee_subject text, invited_by text,
  permission_scope text, participant_role text, status text,
  expires_at timestamptz, created_at timestamptz, responded_at timestamptz, revoked_at timestamptz)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 prop uuid;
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
 SELECT i.property_id INTO prop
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
 UPDATE public.property_participant_invitations
  SET status = 'rejected', responded_at = clock_timestamp()
  WHERE tenant_id = t AND id = inv AND status = 'pending';
 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type, target_subject)
 VALUES (t, prop, actor, 'invitation.rejected', actor);
 RETURN QUERY SELECT i.id, i.tenant_id, i.property_id, i.invitee_subject, i.invited_by,
  i.permission_scope, i.participant_role, i.status,
  i.expires_at, i.created_at, i.responded_at, i.revoked_at
  FROM public.property_participant_invitations i WHERE i.id = inv;
END $$;
REVOKE ALL ON FUNCTION public.reject_property_invitation(uuid, uuid, bytea) FROM PUBLIC;

CREATE FUNCTION public.revoke_property_invitation(t uuid, p uuid, inv uuid)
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
 RETURN QUERY SELECT i.id, i.tenant_id, i.property_id, i.invitee_subject, i.invited_by,
  i.permission_scope, i.participant_role, i.status,
  i.expires_at, i.created_at, i.responded_at, i.revoked_at
  FROM public.property_participant_invitations i WHERE i.id = inv;
END $$;
REVOKE ALL ON FUNCTION public.revoke_property_invitation(uuid, uuid, uuid) FROM PUBLIC;

-- ---------------------------------------------------------------------------
-- Evidence request helpers
-- ---------------------------------------------------------------------------
CREATE FUNCTION public.open_diligence_evidence_request(
  t uuid, p uuid, diligence uuid, cat text, descr text, responsible text, due timestamptz)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, diligence_request_id uuid, category text, description text,
  responsible_subject text, due_at timestamptz, status text, created_by text, created_at timestamptz,
  submitted_at timestamptz, reviewed_at timestamptz, closed_at timestamptz, cancelled_at timestamptz,
  legal_verification_claimed boolean, notice text)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 new_id uuid;
BEGIN
 descr := btrim(descr);
 responsible := nullif(btrim(responsible), '');
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR p IS NULL OR diligence IS NULL
  OR cat IS NULL OR cat NOT IN ('title_document','survey','tax','identity','other')
  OR descr IS NULL OR length(descr) NOT BETWEEN 1 AND 10000 OR descr ~ '[[:cntrl:]]'
  OR responsible IS NULL OR length(responsible) NOT BETWEEN 1 AND 255
  OR (due IS NOT NULL AND due <= clock_timestamp()) THEN
  RAISE EXCEPTION 'Invalid evidence request' USING ERRCODE = '22023';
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
 PERFORM 1 FROM public.diligence_requests
  WHERE tenant_id = t AND property_id = p AND id = diligence AND status = 'open' FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 -- Responsible party must be a current property reader (creator, or live read grant).
 IF responsible IS DISTINCT FROM actor THEN
  PERFORM 1 FROM public.property_read_grants g
   WHERE g.tenant_id = t AND g.property_id = p AND g.subject_id = responsible
     AND NOT g.revoked AND g.expires_at > clock_timestamp() FOR SHARE;
  IF NOT FOUND THEN
   RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
  END IF;
 END IF;
 PERFORM 1 FROM public.tenant_memberships
  WHERE tenant_id = t AND subject_id = responsible FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;

 INSERT INTO public.diligence_evidence_requests(
  tenant_id, property_id, diligence_request_id, category, description, responsible_subject, due_at, created_by)
 VALUES (t, p, diligence, cat, descr, responsible, due, actor)
 RETURNING diligence_evidence_requests.id INTO new_id;

 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type)
 VALUES (t, p, actor, 'evidence_request.opened');

 RETURN QUERY SELECT r.id, r.tenant_id, r.property_id, r.diligence_request_id, r.category, r.description,
  r.responsible_subject, r.due_at, r.status, r.created_by, r.created_at,
  r.submitted_at, r.reviewed_at, r.closed_at, r.cancelled_at,
  false, r.notice
  FROM public.diligence_evidence_requests r WHERE r.id = new_id;
END $$;
REVOKE ALL ON FUNCTION public.open_diligence_evidence_request(uuid, uuid, uuid, text, text, text, timestamptz) FROM PUBLIC;

CREATE FUNCTION public.submit_diligence_evidence(
  t uuid, p uuid, req uuid, doc uuid, claim uuid, submission_note text)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, evidence_request_id uuid,
  submitted_by text, document_id uuid, claim_id uuid, note text, submitted_at timestamptz,
  legal_verification_claimed boolean, request_status text)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 new_id uuid;
 note_clean text;
BEGIN
 note_clean := nullif(btrim(COALESCE(submission_note, '')), '');
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR p IS NULL OR req IS NULL
  OR (doc IS NULL AND claim IS NULL)
  OR (note_clean IS NOT NULL AND (length(note_clean) NOT BETWEEN 1 AND 5000 OR note_clean ~ '[[:cntrl:]]')) THEN
  RAISE EXCEPTION 'Invalid evidence submission' USING ERRCODE = '22023';
 END IF;
 PERFORM 1 FROM public.tenant_memberships WHERE tenant_id = t AND subject_id = actor FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 -- Property must be readable to the actor via RLS-equivalent check.
 PERFORM 1 FROM public.properties prop
  WHERE prop.tenant_id = t AND prop.id = p
    AND (prop.created_by = actor OR EXISTS (
      SELECT 1 FROM public.property_read_grants g
      WHERE g.tenant_id = t AND g.property_id = p AND g.subject_id = actor
        AND NOT g.revoked AND g.expires_at > clock_timestamp()))
  FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 PERFORM 1 FROM public.diligence_evidence_requests r
  WHERE r.tenant_id = t AND r.property_id = p AND r.id = req
    AND r.status = 'open' AND r.responsible_subject = actor
  FOR UPDATE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 IF doc IS NOT NULL THEN
  PERFORM 1 FROM public.property_documents d
   WHERE d.tenant_id = t AND d.property_id = p AND d.id = doc FOR SHARE;
  IF NOT FOUND THEN
   RAISE EXCEPTION 'Invalid evidence submission' USING ERRCODE = '22023';
  END IF;
 END IF;
 IF claim IS NOT NULL THEN
  PERFORM 1 FROM public.property_claims c
   WHERE c.tenant_id = t AND c.property_id = p AND c.id = claim FOR SHARE;
  IF NOT FOUND THEN
   RAISE EXCEPTION 'Invalid evidence submission' USING ERRCODE = '22023';
  END IF;
 END IF;

 INSERT INTO public.diligence_evidence_submissions(
  tenant_id, property_id, evidence_request_id, submitted_by, document_id, claim_id, note)
 VALUES (t, p, req, actor, doc, claim, note_clean)
 RETURNING diligence_evidence_submissions.id INTO new_id;

 UPDATE public.diligence_evidence_requests
  SET status = 'submitted', submitted_at = clock_timestamp()
  WHERE tenant_id = t AND property_id = p AND id = req AND status = 'open';
 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type)
 VALUES (t, p, actor, 'evidence_request.submitted');

 RETURN QUERY SELECT s.id, s.tenant_id, s.property_id, s.evidence_request_id,
  s.submitted_by, s.document_id, s.claim_id, s.note, s.submitted_at,
  false, 'submitted'::text
  FROM public.diligence_evidence_submissions s WHERE s.id = new_id;
END $$;
REVOKE ALL ON FUNCTION public.submit_diligence_evidence(uuid, uuid, uuid, uuid, uuid, text) FROM PUBLIC;

CREATE FUNCTION public.record_diligence_evidence_review(
  t uuid, p uuid, req uuid, findings_text text, review_state text,
  doc uuid, claim uuid, professional uuid)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, evidence_request_id uuid,
  reviewer_subject text, findings text, review_status text,
  document_id uuid, claim_id uuid, professional_review_id uuid, recorded_at timestamptz,
  legal_conclusion boolean, request_status text, notice text)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 new_id uuid;
BEGIN
 findings_text := btrim(findings_text);
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR p IS NULL OR req IS NULL
  OR findings_text IS NULL OR length(findings_text) NOT BETWEEN 1 AND 5000 OR findings_text ~ '[[:cntrl:]]'
  OR review_state IS NULL OR review_state NOT IN ('noted','needs_more','accepted_workspace') THEN
  RAISE EXCEPTION 'Invalid evidence review' USING ERRCODE = '22023';
 END IF;
 IF NOT public.actor_can_edit_property(t, p) THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 PERFORM 1 FROM public.diligence_evidence_requests r
  WHERE r.tenant_id = t AND r.property_id = p AND r.id = req AND r.status = 'submitted'
  FOR UPDATE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 IF doc IS NOT NULL THEN
  PERFORM 1 FROM public.property_documents d
   WHERE d.tenant_id = t AND d.property_id = p AND d.id = doc FOR SHARE;
  IF NOT FOUND THEN
   RAISE EXCEPTION 'Invalid evidence review' USING ERRCODE = '22023';
  END IF;
 END IF;
 IF claim IS NOT NULL THEN
  PERFORM 1 FROM public.property_claims c
   WHERE c.tenant_id = t AND c.property_id = p AND c.id = claim FOR SHARE;
  IF NOT FOUND THEN
   RAISE EXCEPTION 'Invalid evidence review' USING ERRCODE = '22023';
  END IF;
 END IF;
 IF professional IS NOT NULL THEN
  PERFORM 1 FROM public.professional_reviews pr
   WHERE pr.tenant_id = t AND pr.property_id = p AND pr.id = professional FOR SHARE;
  IF NOT FOUND THEN
   RAISE EXCEPTION 'Invalid evidence review' USING ERRCODE = '22023';
  END IF;
 END IF;

 INSERT INTO public.diligence_evidence_request_reviews(
  tenant_id, property_id, evidence_request_id, reviewer_subject, findings, review_status,
  document_id, claim_id, professional_review_id)
 VALUES (t, p, req, actor, findings_text, review_state, doc, claim, professional)
 RETURNING diligence_evidence_request_reviews.id INTO new_id;

 UPDATE public.diligence_evidence_requests
  SET status = 'reviewed', reviewed_at = clock_timestamp()
  WHERE tenant_id = t AND property_id = p AND id = req AND status = 'submitted';
 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type)
 VALUES (t, p, actor, 'evidence_request.reviewed');

 RETURN QUERY SELECT rv.id, rv.tenant_id, rv.property_id, rv.evidence_request_id,
  rv.reviewer_subject, rv.findings, rv.review_status,
  rv.document_id, rv.claim_id, rv.professional_review_id, rv.recorded_at,
  false, 'reviewed'::text, rv.notice
  FROM public.diligence_evidence_request_reviews rv WHERE rv.id = new_id;
END $$;
REVOKE ALL ON FUNCTION public.record_diligence_evidence_review(uuid, uuid, uuid, text, text, uuid, uuid, uuid) FROM PUBLIC;

CREATE FUNCTION public.close_diligence_evidence_request(t uuid, p uuid, req uuid)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, diligence_request_id uuid, category text, description text,
  responsible_subject text, due_at timestamptz, status text, created_by text, created_at timestamptz,
  submitted_at timestamptz, reviewed_at timestamptz, closed_at timestamptz, cancelled_at timestamptz,
  legal_verification_claimed boolean, notice text)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 cur_status text;
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR p IS NULL OR req IS NULL THEN
  RAISE EXCEPTION 'Invalid evidence request' USING ERRCODE = '22023';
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
 SELECT r.status INTO cur_status
  FROM public.diligence_evidence_requests r
  WHERE r.tenant_id = t AND r.property_id = p AND r.id = req
    AND r.status IN ('open','submitted','reviewed')
  FOR UPDATE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 UPDATE public.diligence_evidence_requests
  SET status = 'closed', closed_at = clock_timestamp()
  WHERE tenant_id = t AND property_id = p AND id = req AND status = cur_status;
 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type)
 VALUES (t, p, actor, 'evidence_request.closed');
 RETURN QUERY SELECT r.id, r.tenant_id, r.property_id, r.diligence_request_id, r.category, r.description,
  r.responsible_subject, r.due_at, r.status, r.created_by, r.created_at,
  r.submitted_at, r.reviewed_at, r.closed_at, r.cancelled_at,
  false, r.notice
  FROM public.diligence_evidence_requests r WHERE r.id = req;
END $$;
REVOKE ALL ON FUNCTION public.close_diligence_evidence_request(uuid, uuid, uuid) FROM PUBLIC;

CREATE FUNCTION public.cancel_diligence_evidence_request(t uuid, p uuid, req uuid)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, diligence_request_id uuid, category text, description text,
  responsible_subject text, due_at timestamptz, status text, created_by text, created_at timestamptz,
  submitted_at timestamptz, reviewed_at timestamptz, closed_at timestamptz, cancelled_at timestamptz,
  legal_verification_claimed boolean, notice text)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR p IS NULL OR req IS NULL THEN
  RAISE EXCEPTION 'Invalid evidence request' USING ERRCODE = '22023';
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
 PERFORM 1 FROM public.diligence_evidence_requests r
  WHERE r.tenant_id = t AND r.property_id = p AND r.id = req AND r.status = 'open'
  FOR UPDATE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 UPDATE public.diligence_evidence_requests
  SET status = 'cancelled', cancelled_at = clock_timestamp()
  WHERE tenant_id = t AND property_id = p AND id = req AND status = 'open';
 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type)
 VALUES (t, p, actor, 'evidence_request.cancelled');
 RETURN QUERY SELECT r.id, r.tenant_id, r.property_id, r.diligence_request_id, r.category, r.description,
  r.responsible_subject, r.due_at, r.status, r.created_by, r.created_at,
  r.submitted_at, r.reviewed_at, r.closed_at, r.cancelled_at,
  false, r.notice
  FROM public.diligence_evidence_requests r WHERE r.id = req;
END $$;
REVOKE ALL ON FUNCTION public.cancel_diligence_evidence_request(uuid, uuid, uuid) FROM PUBLIC;

-- Explicit refusal: no legal certification helpers.
DO $$
BEGIN
 IF to_regprocedure('public.certify_legal_title(uuid,uuid)') IS NOT NULL
  OR to_regprocedure('public.verify_evidence_legally(uuid,uuid,uuid)') IS NOT NULL THEN
  RAISE EXCEPTION 'Legal certification helpers must not exist in this slice';
 END IF;
END $$;

DO $$
BEGIN
 IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'oydp_app') THEN
  REVOKE ALL ON TABLE public.property_participant_invitations FROM oydp_app;
  REVOKE ALL ON TABLE public.diligence_evidence_requests FROM oydp_app;
  REVOKE ALL ON TABLE public.diligence_evidence_submissions FROM oydp_app;
  REVOKE ALL ON TABLE public.diligence_evidence_request_reviews FROM oydp_app;
  GRANT SELECT (
   id, tenant_id, property_id, invitee_subject, invited_by, permission_scope, participant_role,
   status, expires_at, created_at, responded_at, revoked_at
  ) ON TABLE public.property_participant_invitations TO oydp_app;
  GRANT SELECT ON TABLE public.diligence_evidence_requests TO oydp_app;
  GRANT SELECT ON TABLE public.diligence_evidence_submissions TO oydp_app;
  GRANT SELECT ON TABLE public.diligence_evidence_request_reviews TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.create_property_invitation(uuid, uuid, text, text, text, bytea, timestamptz) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.accept_property_invitation(uuid, uuid, bytea) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.reject_property_invitation(uuid, uuid, bytea) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.revoke_property_invitation(uuid, uuid, uuid) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.open_diligence_evidence_request(uuid, uuid, uuid, text, text, text, timestamptz) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.submit_diligence_evidence(uuid, uuid, uuid, uuid, uuid, text) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.record_diligence_evidence_review(uuid, uuid, uuid, text, text, uuid, uuid, uuid) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.close_diligence_evidence_request(uuid, uuid, uuid) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.cancel_diligence_evidence_request(uuid, uuid, uuid) TO oydp_app;
  REVOKE ALL ON FUNCTION public.reject_invitation_rewrite() FROM oydp_app;
  REVOKE ALL ON FUNCTION public.reject_invitation_unsafe_update() FROM oydp_app;
  REVOKE ALL ON FUNCTION public.reject_evidence_request_rewrite() FROM oydp_app;
  REVOKE ALL ON FUNCTION public.reject_evidence_request_unsafe_update() FROM oydp_app;
  REVOKE ALL ON FUNCTION public.reject_evidence_submission_rewrite() FROM oydp_app;
  REVOKE ALL ON FUNCTION public.reject_evidence_request_review_rewrite() FROM oydp_app;
 END IF;
END $$;
