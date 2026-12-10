-- E01.1 / E01.2: jurisdiction-tagged identifiers, correction request/decision lifecycle.
-- Search is API-side against readable identifiers; 023 remains the review store for pairs.
-- Automatic geographic scope stays deferred to BB-06; callers must supply jurisdiction_tag.
-- Follows 027_transaction_legal_workspace.sql.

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
  'case_history.exported',
  'correction.requested','correction.approved','correction.rejected'));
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
      'case_offer.submitted','case_offer.countered','case_offer.withdrawn','case_offer.accepted','case_offer.expired',
      'correction.requested','correction.approved','correction.rejected')
     AND target_subject IS NULL AND access_expires_at IS NULL AND claim_id IS NULL AND correction_id IS NULL
     AND document_id IS NULL AND identifier_id IS NULL AND review_id IS NULL AND consent_id IS NULL)
 OR (event_type IN (
      'invitation.created','invitation.accepted','invitation.rejected','invitation.revoked',
      'case_participant.added','case_participant.activated','case_participant.revoked',
      'case_participant.replaced','case_participant.expired')
     AND target_subject IS NOT NULL AND access_expires_at IS NULL AND claim_id IS NULL AND correction_id IS NULL
     AND document_id IS NULL AND identifier_id IS NULL AND review_id IS NULL AND consent_id IS NULL));

ALTER TABLE public.property_identifiers
 ADD COLUMN jurisdiction_tag text;
UPDATE public.property_identifiers i
 SET jurisdiction_tag = p.jurisdiction
 FROM public.properties p
 WHERE p.tenant_id = i.tenant_id AND p.id = i.property_id AND i.jurisdiction_tag IS NULL;
ALTER TABLE public.property_identifiers
 ALTER COLUMN jurisdiction_tag SET NOT NULL;
ALTER TABLE public.property_identifiers
 ADD CONSTRAINT property_identifiers_jurisdiction_tag_len
 CHECK (length(jurisdiction_tag) BETWEEN 1 AND 100);
CREATE INDEX property_identifiers_candidate_search_idx
 ON public.property_identifiers (
  tenant_id,
  scheme,
  lower(btrim(identifier_value)),
  lower(btrim(jurisdiction_tag)),
  recorded_at DESC,
  id DESC
) WHERE status IN ('current', 'conflict');

DROP FUNCTION IF EXISTS public.record_property_identifier(uuid, uuid, text, text, text);
CREATE FUNCTION public.record_property_identifier(
  t uuid, p uuid, identifier_scheme text, next_value text, resolution text)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, scheme text, identifier_value text, version integer,
  status text, recorded_by text, recorded_at timestamptz, changed boolean, jurisdiction_tag text)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 current_id uuid; current_value text; current_jurisdiction_tag text; next_version integer; new_id uuid; new_status text;
 prop_jurisdiction text;
BEGIN
 next_value := btrim(next_value);
 IF actor IS NULL OR identifier_scheme IS NULL OR identifier_scheme NOT IN ('internal','survey','municipal','khata')
  OR next_value IS NULL OR length(next_value) NOT BETWEEN 1 AND 120
  OR next_value ~ '[[:cntrl:]]'
  OR (resolution IS NOT NULL AND resolution NOT IN ('supersede','conflict')) THEN
  RAISE EXCEPTION 'Invalid identifier' USING ERRCODE = '22023';
 END IF;
 IF NOT public.actor_can_edit_property(t, p) THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 SELECT properties.jurisdiction INTO prop_jurisdiction
  FROM public.properties
  WHERE properties.tenant_id = t AND properties.id = p FOR SHARE;
 IF prop_jurisdiction IS NULL OR length(btrim(prop_jurisdiction)) NOT BETWEEN 1 AND 100 THEN
  RAISE EXCEPTION 'Invalid identifier' USING ERRCODE = '22023';
 END IF;
 prop_jurisdiction := btrim(prop_jurisdiction);
 PERFORM pg_advisory_xact_lock(hashtextextended(t::text || '/identifier/' || p::text || '/' || identifier_scheme, 0));
 SELECT i.id, i.identifier_value, i.jurisdiction_tag
  INTO current_id, current_value, current_jurisdiction_tag
  FROM public.property_identifiers i
  WHERE i.tenant_id = t AND i.property_id = p AND i.scheme = identifier_scheme AND i.status = 'current'
  FOR UPDATE;
 IF current_id IS NOT NULL AND current_value = next_value
   AND current_jurisdiction_tag = prop_jurisdiction THEN
  RETURN QUERY SELECT i.id, i.tenant_id, i.property_id, i.scheme, i.identifier_value, i.version,
   i.status, i.recorded_by, i.recorded_at, false, i.jurisdiction_tag
   FROM public.property_identifiers i WHERE i.id = current_id;
  RETURN;
 END IF;
 IF current_id IS NULL THEN
  IF resolution IS NOT NULL THEN
   RAISE EXCEPTION 'Invalid identifier' USING ERRCODE = '22023';
  END IF;
  next_version := 1;
  new_status := 'current';
 ELSE
  IF resolution IS NULL THEN
   RAISE EXCEPTION 'Identifier resolution required' USING ERRCODE = '22023';
  END IF;
  SELECT COALESCE(MAX(i.version), 0) + 1 INTO next_version
   FROM public.property_identifiers i WHERE i.tenant_id = t AND i.property_id = p AND i.scheme = identifier_scheme;
  IF resolution = 'supersede' THEN
   UPDATE public.property_identifiers SET status = 'superseded'
    WHERE public.property_identifiers.id = current_id AND status = 'current';
   new_status := 'current';
  ELSE
   new_status := 'conflict';
  END IF;
 END IF;
 INSERT INTO public.property_identifiers (
  tenant_id, property_id, scheme, identifier_value, version, status, recorded_by, related_id, jurisdiction_tag)
 VALUES (t, p, identifier_scheme, next_value, next_version, new_status, actor,
  CASE WHEN current_id IS NULL THEN NULL ELSE current_id END, prop_jurisdiction)
 RETURNING public.property_identifiers.id INTO new_id;
 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type, identifier_id)
 VALUES (t, p, actor, CASE WHEN new_status = 'conflict' THEN 'identifier.conflict' ELSE 'identifier.recorded' END, new_id);
 RETURN QUERY SELECT i.id, i.tenant_id, i.property_id, i.scheme, i.identifier_value, i.version,
  i.status, i.recorded_by, i.recorded_at, true, i.jurisdiction_tag
  FROM public.property_identifiers i WHERE i.id = new_id;
END $$;
REVOKE ALL ON FUNCTION public.record_property_identifier(uuid, uuid, text, text, text) FROM PUBLIC;

CREATE TABLE public.property_correction_requests (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 property_id uuid NOT NULL,
 requested_label text NOT NULL CHECK (length(requested_label) BETWEEN 1 AND 200),
 requested_jurisdiction text NOT NULL CHECK (length(requested_jurisdiction) BETWEEN 1 AND 100),
 request_reason text NOT NULL CHECK (length(btrim(request_reason)) BETWEEN 1 AND 500),
 status text NOT NULL DEFAULT 'requested' CHECK (status IN ('requested', 'approved', 'rejected')),
 requested_by text NOT NULL CHECK (length(requested_by) BETWEEN 1 AND 255),
 requested_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 decided_by text CHECK (length(decided_by) BETWEEN 1 AND 255),
 decided_at timestamptz,
 decision_reason text CHECK (decision_reason IS NULL OR length(btrim(decision_reason)) BETWEEN 1 AND 500),
 applied_correction_id uuid,
 UNIQUE (tenant_id, id),
 UNIQUE (tenant_id, property_id, id),
 FOREIGN KEY (tenant_id, property_id) REFERENCES public.properties (tenant_id, id),
 FOREIGN KEY (tenant_id, property_id, applied_correction_id)
  REFERENCES public.property_corrections (tenant_id, property_id, id),
 CHECK (
  (status = 'requested' AND decided_by IS NULL AND decided_at IS NULL
   AND decision_reason IS NULL AND applied_correction_id IS NULL)
  OR (status = 'approved' AND decided_by IS NOT NULL AND decided_at IS NOT NULL
   AND decision_reason IS NOT NULL AND applied_correction_id IS NOT NULL)
  OR (status = 'rejected' AND decided_by IS NOT NULL AND decided_at IS NOT NULL
   AND decision_reason IS NOT NULL AND applied_correction_id IS NULL)
 )
);
CREATE UNIQUE INDEX property_correction_requests_one_open
 ON public.property_correction_requests (tenant_id, property_id)
 WHERE status = 'requested';
CREATE INDEX property_correction_requests_page_idx
 ON public.property_correction_requests (tenant_id, property_id, requested_at DESC, id DESC);
ALTER TABLE public.property_correction_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.property_correction_requests FORCE ROW LEVEL SECURITY;
CREATE POLICY property_correction_request_read ON public.property_correction_requests FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND EXISTS (
  SELECT 1 FROM public.properties p
  WHERE p.tenant_id = property_correction_requests.tenant_id
    AND p.id = property_correction_requests.property_id)
);
REVOKE ALL ON public.property_correction_requests FROM PUBLIC;

CREATE FUNCTION public.reject_property_correction_request_rewrite()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 RAISE EXCEPTION 'Property correction requests are append-only except decision via helper' USING ERRCODE = '42501';
END $$;
REVOKE ALL ON FUNCTION public.reject_property_correction_request_rewrite() FROM PUBLIC;

CREATE FUNCTION public.reject_property_correction_request_unsafe_update()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 IF TG_OP = 'DELETE' THEN
  RAISE EXCEPTION 'Property correction requests are append-only except decision via helper' USING ERRCODE = '42501';
 END IF;
 IF NEW.id IS DISTINCT FROM OLD.id
  OR NEW.tenant_id IS DISTINCT FROM OLD.tenant_id
  OR NEW.property_id IS DISTINCT FROM OLD.property_id
  OR NEW.requested_label IS DISTINCT FROM OLD.requested_label
  OR NEW.requested_jurisdiction IS DISTINCT FROM OLD.requested_jurisdiction
  OR NEW.request_reason IS DISTINCT FROM OLD.request_reason
  OR NEW.requested_by IS DISTINCT FROM OLD.requested_by
  OR NEW.requested_at IS DISTINCT FROM OLD.requested_at THEN
  RAISE EXCEPTION 'Property correction requests are append-only except decision via helper' USING ERRCODE = '42501';
 END IF;
 IF OLD.status <> 'requested' THEN
  RAISE EXCEPTION 'Property correction requests are append-only except decision via helper' USING ERRCODE = '42501';
 END IF;
 IF NEW.status NOT IN ('approved', 'rejected') THEN
  RAISE EXCEPTION 'Property correction requests are append-only except decision via helper' USING ERRCODE = '42501';
 END IF;
 RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION public.reject_property_correction_request_unsafe_update() FROM PUBLIC;

CREATE TRIGGER property_correction_requests_guard_update
 BEFORE UPDATE ON public.property_correction_requests
 FOR EACH ROW EXECUTE FUNCTION public.reject_property_correction_request_unsafe_update();
CREATE TRIGGER property_correction_requests_no_delete
 BEFORE DELETE ON public.property_correction_requests
 FOR EACH ROW EXECUTE FUNCTION public.reject_property_correction_request_rewrite();
CREATE TRIGGER property_correction_requests_no_truncate
 BEFORE TRUNCATE ON public.property_correction_requests
 FOR EACH STATEMENT EXECUTE FUNCTION public.reject_property_correction_request_rewrite();

CREATE FUNCTION public.request_property_correction(
  t uuid, p uuid, new_label text, new_jurisdiction text, note_reason text)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, requested_label text, requested_jurisdiction text,
  request_reason text, status text, requested_by text, requested_at timestamptz,
  decided_by text, decided_at timestamptz, decision_reason text, applied_correction_id uuid)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 new_id uuid;
BEGIN
 new_label := btrim(new_label);
 new_jurisdiction := btrim(new_jurisdiction);
 note_reason := btrim(note_reason);
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR new_label IS NULL OR new_jurisdiction IS NULL OR note_reason IS NULL
  OR length(new_label) NOT BETWEEN 1 AND 200
  OR length(new_jurisdiction) NOT BETWEEN 1 AND 100
  OR length(note_reason) NOT BETWEEN 1 AND 500
  OR note_reason ~ '[[:cntrl:]]' THEN
  RAISE EXCEPTION 'Invalid correction request' USING ERRCODE = '22023';
 END IF;
 -- Both request operations take this lock before taking a property row lock.
 PERFORM pg_advisory_xact_lock(hashtextextended(t::text || '/correction-request/' || p::text, 0));
 IF NOT public.actor_can_edit_property(t, p) THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 IF EXISTS (
  SELECT 1 FROM public.property_correction_requests r
  WHERE r.tenant_id = t AND r.property_id = p AND r.status = 'requested') THEN
  RAISE EXCEPTION 'Open correction request exists' USING ERRCODE = '22023';
 END IF;
 INSERT INTO public.property_correction_requests (
  tenant_id, property_id, requested_label, requested_jurisdiction, request_reason, requested_by)
 VALUES (t, p, new_label, new_jurisdiction, note_reason, actor)
 RETURNING public.property_correction_requests.id INTO new_id;
 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type)
 VALUES (t, p, actor, 'correction.requested');
 RETURN QUERY SELECT r.id, r.tenant_id, r.property_id, r.requested_label, r.requested_jurisdiction,
  r.request_reason, r.status, r.requested_by, r.requested_at,
  r.decided_by, r.decided_at, r.decision_reason, r.applied_correction_id
  FROM public.property_correction_requests r WHERE r.id = new_id;
END $$;
REVOKE ALL ON FUNCTION public.request_property_correction(uuid, uuid, text, text, text) FROM PUBLIC;

CREATE FUNCTION public.decide_property_correction(
  t uuid, p uuid, request_id uuid, decision text, note_reason text)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, requested_label text, requested_jurisdiction text,
  request_reason text, status text, requested_by text, requested_at timestamptz,
  decided_by text, decided_at timestamptz, decision_reason text, applied_correction_id uuid)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 req record;
 creator text;
 current_label text;
 current_jurisdiction text;
 correction uuid;
BEGIN
 note_reason := btrim(note_reason);
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR request_id IS NULL
  OR decision IS NULL OR decision NOT IN ('approve', 'reject')
  OR note_reason IS NULL OR length(note_reason) NOT BETWEEN 1 AND 500
  OR note_reason ~ '[[:cntrl:]]' THEN
  RAISE EXCEPTION 'Invalid correction decision' USING ERRCODE = '22023';
 END IF;
 PERFORM 1 FROM public.tenant_memberships
  WHERE tenant_id = t AND subject_id = actor AND role IN ('owner', 'editor') FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended(t::text || '/correction-request/' || p::text, 0));
 SELECT * INTO req
  FROM public.property_correction_requests r
  WHERE r.tenant_id = t AND r.property_id = p AND r.id = request_id
  FOR UPDATE;
 IF NOT FOUND OR req.status <> 'requested' THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 -- Use the same property write lock as direct property corrections.
 PERFORM pg_advisory_xact_lock(hashtextextended(t::text || '/write/' || p::text, 0));
 SELECT created_by, label, jurisdiction INTO creator, current_label, current_jurisdiction
  FROM public.properties WHERE tenant_id = t AND id = p FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 IF creator IS DISTINCT FROM actor THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;

 IF decision = 'reject' THEN
  UPDATE public.property_correction_requests
   SET status = 'rejected',
       decided_by = actor,
       decided_at = clock_timestamp(),
       decision_reason = note_reason
   WHERE tenant_id = t AND id = request_id;
  INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type)
  VALUES (t, p, actor, 'correction.rejected');
 ELSE
  IF current_label = req.requested_label AND current_jurisdiction = req.requested_jurisdiction THEN
   RAISE EXCEPTION 'Invalid correction decision' USING ERRCODE = '22023';
  END IF;
  UPDATE public.properties
   SET label = req.requested_label, jurisdiction = req.requested_jurisdiction
   WHERE tenant_id = t AND id = p;
  INSERT INTO public.property_corrections (
   tenant_id, property_id, actor_subject, previous_label, previous_jurisdiction, label, jurisdiction)
  VALUES (
   t, p, actor, current_label, current_jurisdiction, req.requested_label, req.requested_jurisdiction)
  RETURNING id INTO correction;
  INSERT INTO public.property_audit_events (
   tenant_id, property_id, actor_subject, event_type, correction_id)
  VALUES (t, p, actor, 'property.corrected', correction);
  UPDATE public.property_correction_requests
   SET status = 'approved',
       decided_by = actor,
       decided_at = clock_timestamp(),
       decision_reason = note_reason,
       applied_correction_id = correction
   WHERE tenant_id = t AND id = request_id;
  INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type)
  VALUES (t, p, actor, 'correction.approved');
 END IF;

 RETURN QUERY SELECT r.id, r.tenant_id, r.property_id, r.requested_label, r.requested_jurisdiction,
  r.request_reason, r.status, r.requested_by, r.requested_at,
  r.decided_by, r.decided_at, r.decision_reason, r.applied_correction_id
  FROM public.property_correction_requests r WHERE r.id = request_id;
END $$;
REVOKE ALL ON FUNCTION public.decide_property_correction(uuid, uuid, uuid, text, text) FROM PUBLIC;

DO $$
BEGIN
 IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'oydp_app') THEN
  REVOKE ALL ON TABLE public.property_correction_requests FROM oydp_app;
  GRANT SELECT ON TABLE public.property_correction_requests TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.record_property_identifier(uuid, uuid, text, text, text) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.request_property_correction(uuid, uuid, text, text, text) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.decide_property_correction(uuid, uuid, uuid, text, text) TO oydp_app;
  REVOKE ALL ON FUNCTION public.reject_property_correction_request_rewrite() FROM oydp_app;
  REVOKE ALL ON FUNCTION public.reject_property_correction_request_unsafe_update() FROM oydp_app;
 END IF;
END $$;
