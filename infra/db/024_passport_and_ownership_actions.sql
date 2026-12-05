-- E04 Living Property Passport (versioned consented evidence snapshots) and
-- E05 Ownership Action Engine (workspace tasks that never change ownership).
-- Follows 023_property_dedup_candidates.sql.
-- NOT a title certificate. NOT independent legal ownership. NOT auto-executing title changes.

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
  'ownership_action.opened','ownership_action.completed','ownership_action.cancelled'));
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
      'ownership_action.opened','ownership_action.completed','ownership_action.cancelled')
     AND target_subject IS NULL AND access_expires_at IS NULL AND claim_id IS NULL AND correction_id IS NULL
     AND document_id IS NULL AND identifier_id IS NULL AND review_id IS NULL AND consent_id IS NULL));

-- ---------------------------------------------------------------------------
-- E04: append-only passport versions (consented evidence snapshot refs)
-- ---------------------------------------------------------------------------
CREATE TABLE public.property_passport_versions (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 property_id uuid NOT NULL,
 version_number integer NOT NULL CHECK (version_number >= 1),
 created_by text NOT NULL CHECK (length(created_by) BETWEEN 1 AND 255),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 consent_id uuid NOT NULL,
 property_label text NOT NULL CHECK (length(btrim(property_label)) BETWEEN 1 AND 200),
 property_jurisdiction text NOT NULL CHECK (length(btrim(property_jurisdiction)) BETWEEN 1 AND 100),
 claim_ids uuid[] NOT NULL DEFAULT '{}'::uuid[],
 identifier_ids uuid[] NOT NULL DEFAULT '{}'::uuid[],
 review_ids uuid[] NOT NULL DEFAULT '{}'::uuid[],
 document_ids uuid[] NOT NULL DEFAULT '{}'::uuid[],
 source_ids uuid[] NOT NULL DEFAULT '{}'::uuid[],
 legal_ownership_asserted boolean NOT NULL DEFAULT false CHECK (legal_ownership_asserted = false),
 title_verified boolean NOT NULL DEFAULT false CHECK (title_verified = false),
 notice text NOT NULL DEFAULT
  'Living property passport version only. OYDP-held evidence snapshot; not a title certificate; not independent legal ownership.'
  CHECK (length(notice) BETWEEN 1 AND 500),
 UNIQUE (tenant_id, property_id, version_number),
 UNIQUE (tenant_id, id),
 FOREIGN KEY (tenant_id, property_id) REFERENCES public.properties (tenant_id, id),
 FOREIGN KEY (consent_id) REFERENCES public.property_consents (id)
);
CREATE INDEX property_passport_versions_page_idx
 ON public.property_passport_versions (tenant_id, property_id, version_number DESC, id DESC);
ALTER TABLE public.property_passport_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.property_passport_versions FORCE ROW LEVEL SECURITY;
CREATE POLICY property_passport_version_read ON public.property_passport_versions FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND EXISTS (
  SELECT 1 FROM public.properties p
  WHERE p.tenant_id = property_passport_versions.tenant_id
    AND p.id = property_passport_versions.property_id)
);
REVOKE ALL ON public.property_passport_versions FROM PUBLIC;

CREATE FUNCTION public.reject_property_passport_rewrite()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 RAISE EXCEPTION 'Property passport versions are append-only' USING ERRCODE = '42501';
END $$;
REVOKE ALL ON FUNCTION public.reject_property_passport_rewrite() FROM PUBLIC;

CREATE TRIGGER property_passport_versions_no_update
 BEFORE UPDATE ON public.property_passport_versions
 FOR EACH ROW EXECUTE FUNCTION public.reject_property_passport_rewrite();
CREATE TRIGGER property_passport_versions_no_delete
 BEFORE DELETE ON public.property_passport_versions
 FOR EACH ROW EXECUTE FUNCTION public.reject_property_passport_rewrite();
CREATE TRIGGER property_passport_versions_no_truncate
 BEFORE TRUNCATE ON public.property_passport_versions
 FOR EACH STATEMENT EXECUTE FUNCTION public.reject_property_passport_rewrite();

CREATE FUNCTION public.record_property_passport_version(t uuid, p uuid)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, version_number integer,
  created_by text, created_at timestamptz, consent_id uuid,
  property_label text, property_jurisdiction text,
  claim_ids uuid[], identifier_ids uuid[], review_ids uuid[],
  document_ids uuid[], source_ids uuid[],
  legal_ownership_asserted boolean, title_verified boolean, notice text)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 consent uuid;
 next_version integer;
 new_id uuid;
 snap_label text;
 snap_jurisdiction text;
 snap_claims uuid[];
 snap_identifiers uuid[];
 snap_reviews uuid[];
 snap_documents uuid[];
 snap_sources uuid[];
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL OR p IS NULL THEN
  RAISE EXCEPTION 'Invalid passport version' USING ERRCODE = '22023';
 END IF;
 PERFORM 1 FROM public.tenant_memberships
  WHERE tenant_id = t AND subject_id = actor AND role IN ('owner','editor') FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 SELECT prop.label, prop.jurisdiction INTO snap_label, snap_jurisdiction
  FROM public.properties prop
  WHERE prop.tenant_id = t AND prop.id = p AND prop.created_by = actor
  FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended(t::text || '/passport/' || p::text, 0));
 SELECT c.id INTO consent FROM public.property_consents c
  WHERE c.tenant_id = t AND c.property_id = p AND c.purpose = 'passport_export' AND c.revoked_at IS NULL
  FOR SHARE;
 IF consent IS NULL THEN
  RAISE EXCEPTION 'Export consent required' USING ERRCODE = '22023';
 END IF;

 SELECT COALESCE(array_agg(c.id ORDER BY c.recorded_at DESC, c.id DESC), '{}'::uuid[])
  INTO snap_claims
  FROM (
   SELECT pc.id, pc.recorded_at FROM public.property_claims pc
   WHERE pc.tenant_id = t AND pc.property_id = p
   ORDER BY pc.recorded_at DESC, pc.id DESC LIMIT 100
  ) c;
 SELECT COALESCE(array_agg(i.id ORDER BY i.recorded_at DESC, i.id DESC), '{}'::uuid[])
  INTO snap_identifiers
  FROM (
   SELECT pi.id, pi.recorded_at FROM public.property_identifiers pi
   WHERE pi.tenant_id = t AND pi.property_id = p
   ORDER BY pi.recorded_at DESC, pi.id DESC LIMIT 100
  ) i;
 SELECT COALESCE(array_agg(r.id ORDER BY r.recorded_at DESC, r.id DESC), '{}'::uuid[])
  INTO snap_reviews
  FROM (
   SELECT pr.id, pr.recorded_at FROM public.professional_reviews pr
   WHERE pr.tenant_id = t AND pr.property_id = p
   ORDER BY pr.recorded_at DESC, pr.id DESC LIMIT 100
  ) r;
 SELECT COALESCE(array_agg(d.id ORDER BY d.created_at DESC, d.id DESC), '{}'::uuid[])
  INTO snap_documents
  FROM (
   SELECT pd.id, pd.created_at FROM public.property_documents pd
   WHERE pd.tenant_id = t AND pd.property_id = p
   ORDER BY pd.created_at DESC, pd.id DESC LIMIT 100
  ) d;
 SELECT COALESCE(array_agg(es.id ORDER BY es.created_at DESC, es.id DESC), '{}'::uuid[])
  INTO snap_sources
  FROM (
   SELECT src.id, src.created_at FROM public.evidence_sources src
   WHERE src.tenant_id = t
     AND (
      EXISTS (
       SELECT 1 FROM public.property_claims pc
       WHERE pc.tenant_id = t AND pc.property_id = p AND pc.source_id = src.id)
      OR EXISTS (
       SELECT 1 FROM public.property_documents pd
       WHERE pd.tenant_id = t AND pd.property_id = p AND pd.source_id = src.id)
      OR EXISTS (
       SELECT 1 FROM public.professional_reviews pr
       WHERE pr.tenant_id = t AND pr.property_id = p AND pr.source_id = src.id)
     )
   ORDER BY src.created_at DESC, src.id DESC
   LIMIT 100
  ) es;

 SELECT COALESCE(MAX(v.version_number), 0) + 1 INTO next_version
  FROM public.property_passport_versions v
  WHERE v.tenant_id = t AND v.property_id = p;

 INSERT INTO public.property_passport_versions (
  tenant_id, property_id, version_number, created_by, consent_id,
  property_label, property_jurisdiction,
  claim_ids, identifier_ids, review_ids, document_ids, source_ids)
 VALUES (
  t, p, next_version, actor, consent,
  snap_label, snap_jurisdiction,
  snap_claims, snap_identifiers, snap_reviews, snap_documents, snap_sources)
 RETURNING public.property_passport_versions.id INTO new_id;

 INSERT INTO public.property_audit_events (
  tenant_id, property_id, actor_subject, event_type, consent_id)
 VALUES (t, p, actor, 'passport.version_recorded', consent);

 RETURN QUERY SELECT v.id, v.tenant_id, v.property_id, v.version_number,
  v.created_by, v.created_at, v.consent_id,
  v.property_label, v.property_jurisdiction,
  v.claim_ids, v.identifier_ids, v.review_ids, v.document_ids, v.source_ids,
  false, false, v.notice
  FROM public.property_passport_versions v WHERE v.id = new_id;
END $$;
REVOKE ALL ON FUNCTION public.record_property_passport_version(uuid, uuid) FROM PUBLIC;

-- ---------------------------------------------------------------------------
-- E05: ownership action tasks (workspace only; never change ownership)
-- ---------------------------------------------------------------------------
CREATE TABLE public.ownership_action_tasks (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 property_id uuid NOT NULL,
 title text NOT NULL CHECK (length(btrim(title)) BETWEEN 1 AND 200),
 body text NOT NULL CHECK (length(btrim(body)) BETWEEN 1 AND 10000),
 status text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'completed', 'cancelled')),
 assignee_subject text CHECK (assignee_subject IS NULL OR length(assignee_subject) BETWEEN 1 AND 255),
 due_at timestamptz,
 source_kind text NOT NULL DEFAULT 'user_defined' CHECK (source_kind = 'user_defined'),
 created_by text NOT NULL CHECK (length(created_by) BETWEEN 1 AND 255),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 completed_at timestamptz,
 cancelled_at timestamptz,
 completion_note text CHECK (completion_note IS NULL OR length(btrim(completion_note)) BETWEEN 1 AND 2000),
 completion_document_id uuid,
 ownership_changed boolean NOT NULL DEFAULT false CHECK (ownership_changed = false),
 legal_effect text NOT NULL DEFAULT 'none' CHECK (legal_effect = 'none'),
 notice text NOT NULL DEFAULT
  'Ownership action task only. Workspace tracking; does not change legal ownership or title.'
  CHECK (length(notice) BETWEEN 1 AND 500),
 UNIQUE (tenant_id, id),
 UNIQUE (tenant_id, property_id, id),
 FOREIGN KEY (tenant_id, property_id) REFERENCES public.properties (tenant_id, id),
 FOREIGN KEY (tenant_id, property_id, completion_document_id)
  REFERENCES public.property_documents (tenant_id, property_id, id),
 CHECK (
  (status = 'open' AND completed_at IS NULL AND cancelled_at IS NULL AND completion_note IS NULL
   AND completion_document_id IS NULL)
  OR (status = 'completed' AND completed_at IS NOT NULL AND cancelled_at IS NULL
   AND completion_note IS NOT NULL)
  OR (status = 'cancelled' AND cancelled_at IS NOT NULL AND completed_at IS NULL
   AND completion_note IS NULL AND completion_document_id IS NULL)
 )
);
CREATE INDEX ownership_action_tasks_page_idx
 ON public.ownership_action_tasks (tenant_id, property_id, created_at DESC, id DESC);
ALTER TABLE public.ownership_action_tasks ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ownership_action_tasks FORCE ROW LEVEL SECURITY;
CREATE POLICY ownership_action_task_read ON public.ownership_action_tasks FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND EXISTS (
  SELECT 1 FROM public.properties p
  WHERE p.tenant_id = ownership_action_tasks.tenant_id
    AND p.id = ownership_action_tasks.property_id)
);
REVOKE ALL ON public.ownership_action_tasks FROM PUBLIC;

CREATE FUNCTION public.reject_ownership_action_rewrite()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 RAISE EXCEPTION 'Ownership action tasks are append-only except status transitions via helpers' USING ERRCODE = '42501';
END $$;
REVOKE ALL ON FUNCTION public.reject_ownership_action_rewrite() FROM PUBLIC;

CREATE FUNCTION public.reject_ownership_action_unsafe_update()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 IF NEW.id IS DISTINCT FROM OLD.id
  OR NEW.tenant_id IS DISTINCT FROM OLD.tenant_id
  OR NEW.property_id IS DISTINCT FROM OLD.property_id
  OR NEW.title IS DISTINCT FROM OLD.title
  OR NEW.body IS DISTINCT FROM OLD.body
  OR NEW.assignee_subject IS DISTINCT FROM OLD.assignee_subject
  OR NEW.due_at IS DISTINCT FROM OLD.due_at
  OR NEW.source_kind IS DISTINCT FROM OLD.source_kind
  OR NEW.created_by IS DISTINCT FROM OLD.created_by
  OR NEW.created_at IS DISTINCT FROM OLD.created_at
  OR NEW.ownership_changed IS DISTINCT FROM OLD.ownership_changed
  OR NEW.legal_effect IS DISTINCT FROM OLD.legal_effect
  OR NEW.notice IS DISTINCT FROM OLD.notice
  OR NEW.ownership_changed IS DISTINCT FROM false
  OR NEW.legal_effect IS DISTINCT FROM 'none' THEN
  RAISE EXCEPTION 'Ownership action tasks are append-only except status transitions via helpers' USING ERRCODE = '42501';
 END IF;
 RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION public.reject_ownership_action_unsafe_update() FROM PUBLIC;

CREATE TRIGGER ownership_action_tasks_guard_update
 BEFORE UPDATE ON public.ownership_action_tasks
 FOR EACH ROW EXECUTE FUNCTION public.reject_ownership_action_unsafe_update();
CREATE TRIGGER ownership_action_tasks_no_delete
 BEFORE DELETE ON public.ownership_action_tasks
 FOR EACH ROW EXECUTE FUNCTION public.reject_ownership_action_rewrite();
CREATE TRIGGER ownership_action_tasks_no_truncate
 BEFORE TRUNCATE ON public.ownership_action_tasks
 FOR EACH STATEMENT EXECUTE FUNCTION public.reject_ownership_action_rewrite();

CREATE FUNCTION public.open_ownership_action_task(
  t uuid, p uuid, task_title text, task_body text,
  task_assignee text, task_due timestamptz)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, title text, body text, status text,
  assignee_subject text, due_at timestamptz, source_kind text,
  created_by text, created_at timestamptz, completed_at timestamptz, cancelled_at timestamptz,
  completion_note text, completion_document_id uuid,
  ownership_changed boolean, legal_effect text, notice text)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 new_id uuid;
 assignee text := nullif(btrim(COALESCE(task_assignee, '')), '');
BEGIN
 task_title := btrim(task_title);
 task_body := btrim(task_body);
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL OR p IS NULL
  OR task_title IS NULL OR length(task_title) NOT BETWEEN 1 AND 200 OR task_title ~ '[[:cntrl:]]'
  OR task_body IS NULL OR length(task_body) NOT BETWEEN 1 AND 10000 OR task_body ~ '[[:cntrl:]]'
  OR (assignee IS NOT NULL AND (length(assignee) > 255 OR assignee ~ '[[:cntrl:]]')) THEN
  RAISE EXCEPTION 'Invalid ownership action' USING ERRCODE = '22023';
 END IF;
 IF NOT public.actor_can_edit_property(t, p) THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 IF assignee IS NOT NULL THEN
  PERFORM 1 FROM public.tenant_memberships
   WHERE tenant_id = t AND subject_id = assignee FOR SHARE;
  IF NOT FOUND THEN
   RAISE EXCEPTION 'Invalid ownership action' USING ERRCODE = '22023';
  END IF;
 END IF;

 INSERT INTO public.ownership_action_tasks (
  tenant_id, property_id, title, body, assignee_subject, due_at, created_by)
 VALUES (t, p, task_title, task_body, assignee, task_due, actor)
 RETURNING public.ownership_action_tasks.id INTO new_id;

 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type)
 VALUES (t, p, actor, 'ownership_action.opened');

 RETURN QUERY SELECT a.id, a.tenant_id, a.property_id, a.title, a.body, a.status,
  a.assignee_subject, a.due_at, a.source_kind,
  a.created_by, a.created_at, a.completed_at, a.cancelled_at,
  a.completion_note, a.completion_document_id,
  false, 'none'::text, a.notice
  FROM public.ownership_action_tasks a WHERE a.id = new_id;
END $$;
REVOKE ALL ON FUNCTION public.open_ownership_action_task(uuid, uuid, text, text, text, timestamptz) FROM PUBLIC;

CREATE FUNCTION public.complete_ownership_action_task(
  t uuid, p uuid, task uuid, note text, evidence_document uuid)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, title text, body text, status text,
  assignee_subject text, due_at timestamptz, source_kind text,
  created_by text, created_at timestamptz, completed_at timestamptz, cancelled_at timestamptz,
  completion_note text, completion_document_id uuid,
  ownership_changed boolean, legal_effect text, notice text)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
BEGIN
 note := btrim(note);
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR p IS NULL OR task IS NULL
  OR note IS NULL OR length(note) NOT BETWEEN 1 AND 2000 OR note ~ '[[:cntrl:]]' THEN
  RAISE EXCEPTION 'Invalid ownership action' USING ERRCODE = '22023';
 END IF;
 IF NOT public.actor_can_edit_property(t, p) THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 PERFORM 1 FROM public.ownership_action_tasks a
  WHERE a.tenant_id = t AND a.property_id = p AND a.id = task AND a.status = 'open'
  FOR UPDATE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 IF evidence_document IS NOT NULL THEN
  PERFORM 1 FROM public.property_documents d
   WHERE d.tenant_id = t AND d.property_id = p AND d.id = evidence_document
   FOR SHARE;
  IF NOT FOUND THEN
   RAISE EXCEPTION 'Invalid ownership action' USING ERRCODE = '22023';
  END IF;
 END IF;

 UPDATE public.ownership_action_tasks
  SET status = 'completed',
      completed_at = clock_timestamp(),
      completion_note = note,
      completion_document_id = evidence_document
  WHERE tenant_id = t AND property_id = p AND id = task AND status = 'open';

 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type)
 VALUES (t, p, actor, 'ownership_action.completed');

 RETURN QUERY SELECT a.id, a.tenant_id, a.property_id, a.title, a.body, a.status,
  a.assignee_subject, a.due_at, a.source_kind,
  a.created_by, a.created_at, a.completed_at, a.cancelled_at,
  a.completion_note, a.completion_document_id,
  false, 'none'::text, a.notice
  FROM public.ownership_action_tasks a WHERE a.id = task;
END $$;
REVOKE ALL ON FUNCTION public.complete_ownership_action_task(uuid, uuid, uuid, text, uuid) FROM PUBLIC;

CREATE FUNCTION public.cancel_ownership_action_task(t uuid, p uuid, task uuid)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, title text, body text, status text,
  assignee_subject text, due_at timestamptz, source_kind text,
  created_by text, created_at timestamptz, completed_at timestamptz, cancelled_at timestamptz,
  completion_note text, completion_document_id uuid,
  ownership_changed boolean, legal_effect text, notice text)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR p IS NULL OR task IS NULL THEN
  RAISE EXCEPTION 'Invalid ownership action' USING ERRCODE = '22023';
 END IF;
 IF NOT public.actor_can_edit_property(t, p) THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 PERFORM 1 FROM public.ownership_action_tasks a
  WHERE a.tenant_id = t AND a.property_id = p AND a.id = task AND a.status = 'open'
  FOR UPDATE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;

 UPDATE public.ownership_action_tasks
  SET status = 'cancelled', cancelled_at = clock_timestamp()
  WHERE tenant_id = t AND property_id = p AND id = task AND status = 'open';

 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type)
 VALUES (t, p, actor, 'ownership_action.cancelled');

 RETURN QUERY SELECT a.id, a.tenant_id, a.property_id, a.title, a.body, a.status,
  a.assignee_subject, a.due_at, a.source_kind,
  a.created_by, a.created_at, a.completed_at, a.cancelled_at,
  a.completion_note, a.completion_document_id,
  false, 'none'::text, a.notice
  FROM public.ownership_action_tasks a WHERE a.id = task;
END $$;
REVOKE ALL ON FUNCTION public.cancel_ownership_action_task(uuid, uuid, uuid) FROM PUBLIC;

-- Explicit refusal: no ownership-transfer helpers in this slice.
DO $$
BEGIN
 IF to_regprocedure('public.transfer_property_ownership(uuid,uuid,text)') IS NOT NULL
  OR to_regprocedure('public.assert_legal_ownership(uuid,uuid)') IS NOT NULL THEN
  RAISE EXCEPTION 'Ownership transfer / legal ownership helpers must not exist in this slice';
 END IF;
END $$;

DO $$
BEGIN
 IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'oydp_app') THEN
  REVOKE ALL ON TABLE public.property_passport_versions FROM oydp_app;
  REVOKE ALL ON TABLE public.ownership_action_tasks FROM oydp_app;
  GRANT SELECT ON TABLE public.property_passport_versions TO oydp_app;
  GRANT SELECT ON TABLE public.ownership_action_tasks TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.record_property_passport_version(uuid, uuid) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.open_ownership_action_task(uuid, uuid, text, text, text, timestamptz) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.complete_ownership_action_task(uuid, uuid, uuid, text, uuid) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.cancel_ownership_action_task(uuid, uuid, uuid) TO oydp_app;
  REVOKE ALL ON FUNCTION public.reject_property_passport_rewrite() FROM oydp_app;
  REVOKE ALL ON FUNCTION public.reject_ownership_action_rewrite() FROM oydp_app;
  REVOKE ALL ON FUNCTION public.reject_ownership_action_unsafe_update() FROM oydp_app;
 END IF;
END $$;
