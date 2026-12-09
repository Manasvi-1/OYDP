-- E05.2 Ownership Action Engine: published versioned rules and acknowledged suggestions.
-- Follows 025_collaboration_invitations_evidence_requests.sql.
-- Suggestions are advisory workspace tasks only. Never mandatory legal claims or ownership transfer.

-- ---------------------------------------------------------------------------
-- Rule families and published versions (tenant catalog; BB-06-shaped minimum)
-- ---------------------------------------------------------------------------
CREATE TABLE public.ownership_action_rules (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 rule_key text NOT NULL CHECK (length(btrim(rule_key)) BETWEEN 1 AND 100 AND rule_key !~ '[[:cntrl:]]'),
 created_by text NOT NULL CHECK (length(created_by) BETWEEN 1 AND 255),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE (tenant_id, id),
 UNIQUE (tenant_id, rule_key)
);
CREATE INDEX ownership_action_rules_page_idx
 ON public.ownership_action_rules (tenant_id, created_at DESC, id DESC);
ALTER TABLE public.ownership_action_rules ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ownership_action_rules FORCE ROW LEVEL SECURITY;
CREATE POLICY ownership_action_rule_tenant_read ON public.ownership_action_rules FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND EXISTS (
  SELECT 1 FROM public.tenant_memberships m
  WHERE m.tenant_id = ownership_action_rules.tenant_id
    AND m.subject_id = nullif(current_setting('app.subject_id', true), ''))
);
REVOKE ALL ON public.ownership_action_rules FROM PUBLIC;

CREATE TABLE public.ownership_action_rule_versions (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 rule_id uuid NOT NULL,
 version_number integer NOT NULL CHECK (version_number >= 1),
 status text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'published', 'withdrawn')),
 applicability_jurisdiction text NOT NULL
  CHECK (length(btrim(applicability_jurisdiction)) BETWEEN 1 AND 100
         AND applicability_jurisdiction !~ '[[:cntrl:]]'),
 effective_from timestamptz NOT NULL,
 effective_to timestamptz,
 suggested_title text NOT NULL CHECK (length(btrim(suggested_title)) BETWEEN 1 AND 200
  AND suggested_title !~ '[[:cntrl:]]'),
 suggested_body text NOT NULL CHECK (length(btrim(suggested_body)) BETWEEN 1 AND 10000
  AND suggested_body !~ '[[:cntrl:]]'),
 source_label text NOT NULL CHECK (length(btrim(source_label)) BETWEEN 1 AND 200
  AND source_label !~ '[[:cntrl:]]'),
 source_url text CHECK (source_url IS NULL OR (
  length(btrim(source_url)) BETWEEN 1 AND 2000 AND source_url !~ '[[:cntrl:]]')),
 source_context text NOT NULL CHECK (length(btrim(source_context)) BETWEEN 1 AND 4000
  AND source_context !~ '[[:cntrl:]]'),
 acknowledgment_text text NOT NULL CHECK (length(btrim(acknowledgment_text)) BETWEEN 1 AND 1000
  AND acknowledgment_text !~ '[[:cntrl:]]'),
 mandatory_claim boolean NOT NULL DEFAULT false CHECK (mandatory_claim = false),
 legal_effect text NOT NULL DEFAULT 'none' CHECK (legal_effect = 'none'),
 created_by text NOT NULL CHECK (length(created_by) BETWEEN 1 AND 255),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 published_by text CHECK (published_by IS NULL OR length(published_by) BETWEEN 1 AND 255),
 published_at timestamptz,
 withdrawn_by text CHECK (withdrawn_by IS NULL OR length(withdrawn_by) BETWEEN 1 AND 255),
 withdrawn_at timestamptz,
 withdrawal_reason text CHECK (withdrawal_reason IS NULL OR (
  length(btrim(withdrawal_reason)) BETWEEN 1 AND 500 AND withdrawal_reason !~ '[[:cntrl:]]')),
 notice text NOT NULL DEFAULT
  'Advisory ownership-action rule only. Not a determination that any filing is legally required; not ownership transfer.'
  CHECK (length(notice) BETWEEN 1 AND 500),
 UNIQUE (tenant_id, id),
 UNIQUE (tenant_id, rule_id, version_number),
 FOREIGN KEY (tenant_id, rule_id) REFERENCES public.ownership_action_rules (tenant_id, id),
 CHECK (effective_to IS NULL OR effective_to > effective_from),
 CHECK (
  (status = 'draft' AND published_at IS NULL AND published_by IS NULL
   AND withdrawn_at IS NULL AND withdrawn_by IS NULL AND withdrawal_reason IS NULL)
  OR (status = 'published' AND published_at IS NOT NULL AND published_by IS NOT NULL
   AND withdrawn_at IS NULL AND withdrawn_by IS NULL AND withdrawal_reason IS NULL)
  OR (status = 'withdrawn' AND published_at IS NOT NULL AND published_by IS NOT NULL
   AND withdrawn_at IS NOT NULL AND withdrawn_by IS NOT NULL AND withdrawal_reason IS NOT NULL)
 )
);
CREATE INDEX ownership_action_rule_versions_match_idx
 ON public.ownership_action_rule_versions (
  tenant_id, applicability_jurisdiction, status, effective_from, effective_to, version_number DESC, id DESC);
CREATE INDEX ownership_action_rule_versions_page_idx
 ON public.ownership_action_rule_versions (tenant_id, created_at DESC, id DESC);
ALTER TABLE public.ownership_action_rule_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ownership_action_rule_versions FORCE ROW LEVEL SECURITY;
CREATE POLICY ownership_action_rule_version_tenant_read ON public.ownership_action_rule_versions FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND EXISTS (
  SELECT 1 FROM public.tenant_memberships m
  WHERE m.tenant_id = ownership_action_rule_versions.tenant_id
    AND m.subject_id = nullif(current_setting('app.subject_id', true), ''))
);
REVOKE ALL ON public.ownership_action_rule_versions FROM PUBLIC;

CREATE FUNCTION public.reject_ownership_action_rule_rewrite()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 RAISE EXCEPTION 'Ownership action rules are append-only except publish/withdraw helpers' USING ERRCODE = '42501';
END $$;
REVOKE ALL ON FUNCTION public.reject_ownership_action_rule_rewrite() FROM PUBLIC;

CREATE FUNCTION public.reject_ownership_action_rule_unsafe_update()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 IF NEW.id IS DISTINCT FROM OLD.id
  OR NEW.tenant_id IS DISTINCT FROM OLD.tenant_id
  OR NEW.rule_id IS DISTINCT FROM OLD.rule_id
  OR NEW.version_number IS DISTINCT FROM OLD.version_number
  OR NEW.applicability_jurisdiction IS DISTINCT FROM OLD.applicability_jurisdiction
  OR NEW.effective_from IS DISTINCT FROM OLD.effective_from
  OR NEW.effective_to IS DISTINCT FROM OLD.effective_to
  OR NEW.suggested_title IS DISTINCT FROM OLD.suggested_title
  OR NEW.suggested_body IS DISTINCT FROM OLD.suggested_body
  OR NEW.source_label IS DISTINCT FROM OLD.source_label
  OR NEW.source_url IS DISTINCT FROM OLD.source_url
  OR NEW.source_context IS DISTINCT FROM OLD.source_context
  OR NEW.acknowledgment_text IS DISTINCT FROM OLD.acknowledgment_text
  OR NEW.mandatory_claim IS DISTINCT FROM OLD.mandatory_claim
  OR NEW.legal_effect IS DISTINCT FROM OLD.legal_effect
  OR NEW.created_by IS DISTINCT FROM OLD.created_by
  OR NEW.created_at IS DISTINCT FROM OLD.created_at
  OR NEW.notice IS DISTINCT FROM OLD.notice
  OR NEW.mandatory_claim IS DISTINCT FROM false
  OR NEW.legal_effect IS DISTINCT FROM 'none' THEN
  RAISE EXCEPTION 'Ownership action rules are append-only except publish/withdraw helpers' USING ERRCODE = '42501';
 END IF;
 IF NOT (
  (OLD.status = 'draft' AND NEW.status = 'published'
   AND NEW.published_at IS NOT NULL AND NEW.published_by IS NOT NULL
   AND NEW.withdrawn_at IS NULL AND NEW.withdrawn_by IS NULL AND NEW.withdrawal_reason IS NULL)
  OR (OLD.status = 'published' AND NEW.status = 'withdrawn'
   AND NEW.published_at IS NOT DISTINCT FROM OLD.published_at
   AND NEW.published_by IS NOT DISTINCT FROM OLD.published_by
   AND NEW.withdrawn_at IS NOT NULL AND NEW.withdrawn_by IS NOT NULL AND NEW.withdrawal_reason IS NOT NULL)
 ) THEN
  RAISE EXCEPTION 'Ownership action rules are append-only except publish/withdraw helpers' USING ERRCODE = '42501';
 END IF;
 RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION public.reject_ownership_action_rule_unsafe_update() FROM PUBLIC;

CREATE TRIGGER ownership_action_rules_no_update
 BEFORE UPDATE ON public.ownership_action_rules
 FOR EACH ROW EXECUTE FUNCTION public.reject_ownership_action_rule_rewrite();
CREATE TRIGGER ownership_action_rules_no_delete
 BEFORE DELETE ON public.ownership_action_rules
 FOR EACH ROW EXECUTE FUNCTION public.reject_ownership_action_rule_rewrite();
CREATE TRIGGER ownership_action_rules_no_truncate
 BEFORE TRUNCATE ON public.ownership_action_rules
 FOR EACH STATEMENT EXECUTE FUNCTION public.reject_ownership_action_rule_rewrite();

CREATE TRIGGER ownership_action_rule_versions_guard_update
 BEFORE UPDATE ON public.ownership_action_rule_versions
 FOR EACH ROW EXECUTE FUNCTION public.reject_ownership_action_rule_unsafe_update();
CREATE TRIGGER ownership_action_rule_versions_no_delete
 BEFORE DELETE ON public.ownership_action_rule_versions
 FOR EACH ROW EXECUTE FUNCTION public.reject_ownership_action_rule_rewrite();
CREATE TRIGGER ownership_action_rule_versions_no_truncate
 BEFORE TRUNCATE ON public.ownership_action_rule_versions
 FOR EACH STATEMENT EXECUTE FUNCTION public.reject_ownership_action_rule_rewrite();

-- ---------------------------------------------------------------------------
-- Extend ownership_action_tasks for rule-suggested provenance + acknowledgment
-- ---------------------------------------------------------------------------
ALTER TABLE public.ownership_action_tasks
 DROP CONSTRAINT ownership_action_tasks_source_kind_check;
ALTER TABLE public.ownership_action_tasks
 ADD CONSTRAINT ownership_action_tasks_source_kind_check
 CHECK (source_kind IN ('user_defined', 'rule_suggested'));

ALTER TABLE public.ownership_action_tasks
 ADD COLUMN rule_version_id uuid,
 ADD COLUMN acknowledgment_text text
  CHECK (acknowledgment_text IS NULL OR (
   length(btrim(acknowledgment_text)) BETWEEN 1 AND 1000 AND acknowledgment_text !~ '[[:cntrl:]]')),
 ADD COLUMN acknowledged_at timestamptz,
 ADD COLUMN source_context_snapshot text
  CHECK (source_context_snapshot IS NULL OR (
   length(btrim(source_context_snapshot)) BETWEEN 1 AND 4000 AND source_context_snapshot !~ '[[:cntrl:]]')),
 ADD COLUMN source_label_snapshot text
  CHECK (source_label_snapshot IS NULL OR (
   length(btrim(source_label_snapshot)) BETWEEN 1 AND 200 AND source_label_snapshot !~ '[[:cntrl:]]')),
 ADD COLUMN source_url_snapshot text
  CHECK (source_url_snapshot IS NULL OR (
   length(btrim(source_url_snapshot)) BETWEEN 1 AND 2000 AND source_url_snapshot !~ '[[:cntrl:]]'));

ALTER TABLE public.ownership_action_tasks
 ADD CONSTRAINT ownership_action_tasks_rule_version_fk
  FOREIGN KEY (tenant_id, rule_version_id)
  REFERENCES public.ownership_action_rule_versions (tenant_id, id);

ALTER TABLE public.ownership_action_tasks
 ADD CONSTRAINT ownership_action_tasks_suggestion_shape CHECK (
  (source_kind = 'user_defined'
   AND rule_version_id IS NULL
   AND acknowledgment_text IS NULL
   AND acknowledged_at IS NULL
   AND source_context_snapshot IS NULL
   AND source_label_snapshot IS NULL
   AND source_url_snapshot IS NULL)
  OR (source_kind = 'rule_suggested'
   AND rule_version_id IS NOT NULL
   AND acknowledgment_text IS NOT NULL
   AND acknowledged_at IS NOT NULL
   AND source_context_snapshot IS NOT NULL
   AND source_label_snapshot IS NOT NULL)
 );

CREATE UNIQUE INDEX ownership_action_tasks_one_open_suggestion
 ON public.ownership_action_tasks (tenant_id, property_id, rule_version_id)
 WHERE status = 'open' AND source_kind = 'rule_suggested' AND rule_version_id IS NOT NULL;

CREATE OR REPLACE FUNCTION public.reject_ownership_action_unsafe_update()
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
  OR NEW.rule_version_id IS DISTINCT FROM OLD.rule_version_id
  OR NEW.acknowledgment_text IS DISTINCT FROM OLD.acknowledgment_text
  OR NEW.acknowledged_at IS DISTINCT FROM OLD.acknowledged_at
  OR NEW.source_context_snapshot IS DISTINCT FROM OLD.source_context_snapshot
  OR NEW.source_label_snapshot IS DISTINCT FROM OLD.source_label_snapshot
  OR NEW.source_url_snapshot IS DISTINCT FROM OLD.source_url_snapshot
  OR NEW.ownership_changed IS DISTINCT FROM false
  OR NEW.legal_effect IS DISTINCT FROM 'none' THEN
  RAISE EXCEPTION 'Ownership action tasks are append-only except status transitions via helpers' USING ERRCODE = '42501';
 END IF;
 RETURN NEW;
END $$;

DROP FUNCTION IF EXISTS public.open_ownership_action_task(uuid, uuid, text, text, text, timestamptz);
DROP FUNCTION IF EXISTS public.complete_ownership_action_task(uuid, uuid, uuid, text, uuid);
DROP FUNCTION IF EXISTS public.cancel_ownership_action_task(uuid, uuid, uuid);

CREATE FUNCTION public.open_ownership_action_task(
  t uuid, p uuid, task_title text, task_body text,
  task_assignee text, task_due timestamptz)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, title text, body text, status text,
  assignee_subject text, due_at timestamptz, source_kind text,
  created_by text, created_at timestamptz, completed_at timestamptz, cancelled_at timestamptz,
  completion_note text, completion_document_id uuid,
  ownership_changed boolean, legal_effect text, notice text,
  rule_version_id uuid, acknowledgment_text text, acknowledged_at timestamptz,
  source_context_snapshot text, source_label_snapshot text, source_url_snapshot text)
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
  tenant_id, property_id, title, body, assignee_subject, due_at, created_by, source_kind)
 VALUES (t, p, task_title, task_body, assignee, task_due, actor, 'user_defined')
 RETURNING public.ownership_action_tasks.id INTO new_id;

 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type)
 VALUES (t, p, actor, 'ownership_action.opened');

 RETURN QUERY SELECT a.id, a.tenant_id, a.property_id, a.title, a.body, a.status,
  a.assignee_subject, a.due_at, a.source_kind,
  a.created_by, a.created_at, a.completed_at, a.cancelled_at,
  a.completion_note, a.completion_document_id,
  false, 'none'::text, a.notice,
  a.rule_version_id, a.acknowledgment_text, a.acknowledged_at,
  a.source_context_snapshot, a.source_label_snapshot, a.source_url_snapshot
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
  ownership_changed boolean, legal_effect text, notice text,
  rule_version_id uuid, acknowledgment_text text, acknowledged_at timestamptz,
  source_context_snapshot text, source_label_snapshot text, source_url_snapshot text)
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
  false, 'none'::text, a.notice,
  a.rule_version_id, a.acknowledgment_text, a.acknowledged_at,
  a.source_context_snapshot, a.source_label_snapshot, a.source_url_snapshot
  FROM public.ownership_action_tasks a WHERE a.id = task;
END $$;
REVOKE ALL ON FUNCTION public.complete_ownership_action_task(uuid, uuid, uuid, text, uuid) FROM PUBLIC;

CREATE FUNCTION public.cancel_ownership_action_task(t uuid, p uuid, task uuid)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, title text, body text, status text,
  assignee_subject text, due_at timestamptz, source_kind text,
  created_by text, created_at timestamptz, completed_at timestamptz, cancelled_at timestamptz,
  completion_note text, completion_document_id uuid,
  ownership_changed boolean, legal_effect text, notice text,
  rule_version_id uuid, acknowledgment_text text, acknowledged_at timestamptz,
  source_context_snapshot text, source_label_snapshot text, source_url_snapshot text)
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
  false, 'none'::text, a.notice,
  a.rule_version_id, a.acknowledgment_text, a.acknowledged_at,
  a.source_context_snapshot, a.source_label_snapshot, a.source_url_snapshot
  FROM public.ownership_action_tasks a WHERE a.id = task;
END $$;
REVOKE ALL ON FUNCTION public.cancel_ownership_action_task(uuid, uuid, uuid) FROM PUBLIC;

-- ---------------------------------------------------------------------------
-- Rule publish helpers and suggestion acceptance
-- ---------------------------------------------------------------------------
CREATE FUNCTION public.create_ownership_action_rule_version(
  t uuid, rule_key_in text, jurisdiction_in text,
  effective_from_in timestamptz, effective_to_in timestamptz,
  title_in text, body_in text,
  source_label_in text, source_url_in text, source_context_in text,
  acknowledgment_text_in text)
 RETURNS TABLE (
  id uuid, tenant_id uuid, rule_id uuid, rule_key text, version_number integer, status text,
  applicability_jurisdiction text, effective_from timestamptz, effective_to timestamptz,
  suggested_title text, suggested_body text,
  source_label text, source_url text, source_context text, acknowledgment_text text,
  mandatory_claim boolean, legal_effect text,
  created_by text, created_at timestamptz,
  published_by text, published_at timestamptz,
  withdrawn_by text, withdrawn_at timestamptz, withdrawal_reason text, notice text)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 family_id uuid;
 next_version integer;
 new_id uuid;
 key_text text := btrim(rule_key_in);
 juris text := btrim(jurisdiction_in);
 title_text text := btrim(title_in);
 body_text text := btrim(body_in);
 label_text text := btrim(source_label_in);
 url_text text := nullif(btrim(COALESCE(source_url_in, '')), '');
 context_text text := btrim(source_context_in);
 ack_text text := btrim(acknowledgment_text_in);
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR key_text IS NULL OR length(key_text) NOT BETWEEN 1 AND 100 OR key_text ~ '[[:cntrl:]]'
  OR juris IS NULL OR length(juris) NOT BETWEEN 1 AND 100 OR juris ~ '[[:cntrl:]]'
  OR effective_from_in IS NULL
  OR (effective_to_in IS NOT NULL AND effective_to_in <= effective_from_in)
  OR title_text IS NULL OR length(title_text) NOT BETWEEN 1 AND 200 OR title_text ~ '[[:cntrl:]]'
  OR body_text IS NULL OR length(body_text) NOT BETWEEN 1 AND 10000 OR body_text ~ '[[:cntrl:]]'
  OR label_text IS NULL OR length(label_text) NOT BETWEEN 1 AND 200 OR label_text ~ '[[:cntrl:]]'
  OR (url_text IS NOT NULL AND (length(url_text) > 2000 OR url_text ~ '[[:cntrl:]]'))
  OR context_text IS NULL OR length(context_text) NOT BETWEEN 1 AND 4000 OR context_text ~ '[[:cntrl:]]'
  OR ack_text IS NULL OR length(ack_text) NOT BETWEEN 1 AND 1000 OR ack_text ~ '[[:cntrl:]]' THEN
  RAISE EXCEPTION 'Invalid ownership action rule' USING ERRCODE = '22023';
 END IF;
 PERFORM 1 FROM public.tenant_memberships
  WHERE tenant_id = t AND subject_id = actor AND role IN ('owner','editor') FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;

 PERFORM pg_advisory_xact_lock(hashtextextended(t::text || '/ownership-action-rule/' || key_text, 0));

 SELECT r.id INTO family_id
  FROM public.ownership_action_rules r
  WHERE r.tenant_id = t AND r.rule_key = key_text
  FOR UPDATE;
 IF family_id IS NULL THEN
  INSERT INTO public.ownership_action_rules (tenant_id, rule_key, created_by)
  VALUES (t, key_text, actor)
  RETURNING public.ownership_action_rules.id INTO family_id;
 END IF;

 SELECT COALESCE(MAX(v.version_number), 0) + 1 INTO next_version
  FROM public.ownership_action_rule_versions v
  WHERE v.tenant_id = t AND v.rule_id = family_id;

 INSERT INTO public.ownership_action_rule_versions (
  tenant_id, rule_id, version_number, status,
  applicability_jurisdiction, effective_from, effective_to,
  suggested_title, suggested_body,
  source_label, source_url, source_context, acknowledgment_text, created_by)
 VALUES (
  t, family_id, next_version, 'draft',
  juris, effective_from_in, effective_to_in,
  title_text, body_text,
  label_text, url_text, context_text, ack_text, actor)
 RETURNING public.ownership_action_rule_versions.id INTO new_id;

 RETURN QUERY
  SELECT v.id, v.tenant_id, v.rule_id, r.rule_key, v.version_number, v.status,
   v.applicability_jurisdiction, v.effective_from, v.effective_to,
   v.suggested_title, v.suggested_body,
   v.source_label, v.source_url, v.source_context, v.acknowledgment_text,
   false, 'none'::text,
   v.created_by, v.created_at,
   v.published_by, v.published_at,
   v.withdrawn_by, v.withdrawn_at, v.withdrawal_reason, v.notice
  FROM public.ownership_action_rule_versions v
  JOIN public.ownership_action_rules r ON r.tenant_id = v.tenant_id AND r.id = v.rule_id
  WHERE v.id = new_id;
END $$;
REVOKE ALL ON FUNCTION public.create_ownership_action_rule_version(
 uuid, text, text, timestamptz, timestamptz, text, text, text, text, text, text) FROM PUBLIC;

CREATE FUNCTION public.publish_ownership_action_rule_version(t uuid, version_id uuid)
 RETURNS TABLE (
  id uuid, tenant_id uuid, rule_id uuid, rule_key text, version_number integer, status text,
  applicability_jurisdiction text, effective_from timestamptz, effective_to timestamptz,
  suggested_title text, suggested_body text,
  source_label text, source_url text, source_context text, acknowledgment_text text,
  mandatory_claim boolean, legal_effect text,
  created_by text, created_at timestamptz,
  published_by text, published_at timestamptz,
  withdrawn_by text, withdrawn_at timestamptz, withdrawal_reason text, notice text)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid
  OR actor IS NULL OR version_id IS NULL THEN
  RAISE EXCEPTION 'Invalid ownership action rule' USING ERRCODE = '22023';
 END IF;
 PERFORM 1 FROM public.tenant_memberships
  WHERE tenant_id = t AND subject_id = actor AND role IN ('owner','editor') FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 PERFORM 1 FROM public.ownership_action_rule_versions v
  WHERE v.tenant_id = t AND v.id = version_id AND v.status = 'draft'
  FOR UPDATE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;

 UPDATE public.ownership_action_rule_versions
  SET status = 'published',
      published_by = actor,
      published_at = clock_timestamp()
  WHERE tenant_id = t AND id = version_id AND status = 'draft';

 RETURN QUERY
  SELECT v.id, v.tenant_id, v.rule_id, r.rule_key, v.version_number, v.status,
   v.applicability_jurisdiction, v.effective_from, v.effective_to,
   v.suggested_title, v.suggested_body,
   v.source_label, v.source_url, v.source_context, v.acknowledgment_text,
   false, 'none'::text,
   v.created_by, v.created_at,
   v.published_by, v.published_at,
   v.withdrawn_by, v.withdrawn_at, v.withdrawal_reason, v.notice
  FROM public.ownership_action_rule_versions v
  JOIN public.ownership_action_rules r ON r.tenant_id = v.tenant_id AND r.id = v.rule_id
  WHERE v.id = version_id;
END $$;
REVOKE ALL ON FUNCTION public.publish_ownership_action_rule_version(uuid, uuid) FROM PUBLIC;

CREATE FUNCTION public.withdraw_ownership_action_rule_version(t uuid, version_id uuid, reason text)
 RETURNS TABLE (
  id uuid, tenant_id uuid, rule_id uuid, rule_key text, version_number integer, status text,
  applicability_jurisdiction text, effective_from timestamptz, effective_to timestamptz,
  suggested_title text, suggested_body text,
  source_label text, source_url text, source_context text, acknowledgment_text text,
  mandatory_claim boolean, legal_effect text,
  created_by text, created_at timestamptz,
  published_by text, published_at timestamptz,
  withdrawn_by text, withdrawn_at timestamptz, withdrawal_reason text, notice text)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
BEGIN
 reason := btrim(reason);
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid
  OR actor IS NULL OR version_id IS NULL
  OR reason IS NULL OR length(reason) NOT BETWEEN 1 AND 500 OR reason ~ '[[:cntrl:]]' THEN
  RAISE EXCEPTION 'Invalid ownership action rule' USING ERRCODE = '22023';
 END IF;
 PERFORM 1 FROM public.tenant_memberships
  WHERE tenant_id = t AND subject_id = actor AND role IN ('owner','editor') FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 PERFORM 1 FROM public.ownership_action_rule_versions v
  WHERE v.tenant_id = t AND v.id = version_id AND v.status = 'published'
  FOR UPDATE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;

 UPDATE public.ownership_action_rule_versions
  SET status = 'withdrawn',
      withdrawn_by = actor,
      withdrawn_at = clock_timestamp(),
      withdrawal_reason = reason
  WHERE tenant_id = t AND id = version_id AND status = 'published';

 RETURN QUERY
  SELECT v.id, v.tenant_id, v.rule_id, r.rule_key, v.version_number, v.status,
   v.applicability_jurisdiction, v.effective_from, v.effective_to,
   v.suggested_title, v.suggested_body,
   v.source_label, v.source_url, v.source_context, v.acknowledgment_text,
   false, 'none'::text,
   v.created_by, v.created_at,
   v.published_by, v.published_at,
   v.withdrawn_by, v.withdrawn_at, v.withdrawal_reason, v.notice
  FROM public.ownership_action_rule_versions v
  JOIN public.ownership_action_rules r ON r.tenant_id = v.tenant_id AND r.id = v.rule_id
  WHERE v.id = version_id;
END $$;
REVOKE ALL ON FUNCTION public.withdraw_ownership_action_rule_version(uuid, uuid, text) FROM PUBLIC;

CREATE FUNCTION public.list_applicable_ownership_action_suggestions(t uuid, p uuid)
 RETURNS TABLE (
  id uuid, tenant_id uuid, rule_id uuid, rule_key text, version_number integer, status text,
  applicability_jurisdiction text, effective_from timestamptz, effective_to timestamptz,
  suggested_title text, suggested_body text,
  source_label text, source_url text, source_context text, acknowledgment_text text,
  mandatory_claim boolean, legal_effect text,
  created_by text, created_at timestamptz,
  published_by text, published_at timestamptz,
  withdrawn_by text, withdrawn_at timestamptz, withdrawal_reason text, notice text,
  already_open boolean)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 prop_jurisdiction text;
 now_ts timestamptz := clock_timestamp();
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid
  OR actor IS NULL OR p IS NULL THEN
  RAISE EXCEPTION 'Invalid ownership action rule' USING ERRCODE = '22023';
 END IF;
 PERFORM 1 FROM public.tenant_memberships
  WHERE tenant_id = t AND subject_id = actor FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 SELECT prop.jurisdiction INTO prop_jurisdiction
  FROM public.properties prop
  WHERE prop.tenant_id = t AND prop.id = p
    AND (
     prop.created_by = actor
     OR EXISTS (
      SELECT 1 FROM public.property_read_grants g
      WHERE g.tenant_id = t AND g.property_id = p AND g.subject_id = actor
        AND NOT g.revoked AND g.expires_at > clock_timestamp())
     OR EXISTS (
      SELECT 1 FROM public.property_write_grants g
      WHERE g.tenant_id = t AND g.property_id = p AND g.subject_id = actor
        AND NOT g.revoked AND g.expires_at > clock_timestamp())
    )
  FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;

 RETURN QUERY
  SELECT v.id, v.tenant_id, v.rule_id, r.rule_key, v.version_number, v.status,
   v.applicability_jurisdiction, v.effective_from, v.effective_to,
   v.suggested_title, v.suggested_body,
   v.source_label, v.source_url, v.source_context, v.acknowledgment_text,
   false, 'none'::text,
   v.created_by, v.created_at,
   v.published_by, v.published_at,
   v.withdrawn_by, v.withdrawn_at, v.withdrawal_reason, v.notice,
   EXISTS (
    SELECT 1 FROM public.ownership_action_tasks a
    WHERE a.tenant_id = t AND a.property_id = p AND a.rule_version_id = v.id
      AND a.status = 'open' AND a.source_kind = 'rule_suggested'
   ) AS already_open
  FROM public.ownership_action_rule_versions v
  JOIN public.ownership_action_rules r ON r.tenant_id = v.tenant_id AND r.id = v.rule_id
  WHERE v.tenant_id = t
    AND v.status = 'published'
    AND v.applicability_jurisdiction = prop_jurisdiction
    AND v.effective_from <= now_ts
    AND (v.effective_to IS NULL OR v.effective_to > now_ts)
  ORDER BY v.published_at DESC, v.version_number DESC, v.id DESC
  LIMIT 100;
END $$;
REVOKE ALL ON FUNCTION public.list_applicable_ownership_action_suggestions(uuid, uuid) FROM PUBLIC;

CREATE FUNCTION public.accept_ownership_action_suggestion(
  t uuid, p uuid, version_id uuid, ack_text text,
  task_assignee text, task_due timestamptz)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, title text, body text, status text,
  assignee_subject text, due_at timestamptz, source_kind text,
  created_by text, created_at timestamptz, completed_at timestamptz, cancelled_at timestamptz,
  completion_note text, completion_document_id uuid,
  ownership_changed boolean, legal_effect text, notice text,
  rule_version_id uuid, acknowledgment_text text, acknowledged_at timestamptz,
  source_context_snapshot text, source_label_snapshot text, source_url_snapshot text)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 assignee text := nullif(btrim(COALESCE(task_assignee, '')), '');
 provided_ack text := btrim(ack_text);
 prop_jurisdiction text;
 rule_row public.ownership_action_rule_versions%ROWTYPE;
 new_id uuid;
 now_ts timestamptz := clock_timestamp();
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR p IS NULL OR version_id IS NULL
  OR provided_ack IS NULL OR length(provided_ack) NOT BETWEEN 1 AND 1000 OR provided_ack ~ '[[:cntrl:]]'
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

 SELECT prop.jurisdiction INTO prop_jurisdiction
  FROM public.properties prop
  WHERE prop.tenant_id = t AND prop.id = p
  FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;

 SELECT * INTO rule_row
  FROM public.ownership_action_rule_versions v
  WHERE v.tenant_id = t AND v.id = version_id
  FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 IF rule_row.status IS DISTINCT FROM 'published'
  OR rule_row.applicability_jurisdiction IS DISTINCT FROM prop_jurisdiction
  OR rule_row.effective_from > now_ts
  OR (rule_row.effective_to IS NOT NULL AND rule_row.effective_to <= now_ts) THEN
  RAISE EXCEPTION 'Ownership action rule not applicable' USING ERRCODE = '22023';
 END IF;
 IF provided_ack IS DISTINCT FROM rule_row.acknowledgment_text THEN
  RAISE EXCEPTION 'Acknowledgment required' USING ERRCODE = '22023';
 END IF;

 PERFORM 1 FROM public.ownership_action_tasks a
  WHERE a.tenant_id = t AND a.property_id = p AND a.rule_version_id = version_id
    AND a.status = 'open' AND a.source_kind = 'rule_suggested'
  FOR SHARE;
 IF FOUND THEN
  RAISE EXCEPTION 'Ownership action suggestion already open' USING ERRCODE = '22023';
 END IF;

 INSERT INTO public.ownership_action_tasks (
  tenant_id, property_id, title, body, assignee_subject, due_at, created_by,
  source_kind, rule_version_id, acknowledgment_text, acknowledged_at,
  source_context_snapshot, source_label_snapshot, source_url_snapshot)
 VALUES (
  t, p, rule_row.suggested_title, rule_row.suggested_body, assignee, task_due, actor,
  'rule_suggested', version_id, provided_ack, now_ts,
  rule_row.source_context, rule_row.source_label, rule_row.source_url)
 RETURNING public.ownership_action_tasks.id INTO new_id;

 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type)
 VALUES (t, p, actor, 'ownership_action.opened');

 RETURN QUERY SELECT a.id, a.tenant_id, a.property_id, a.title, a.body, a.status,
  a.assignee_subject, a.due_at, a.source_kind,
  a.created_by, a.created_at, a.completed_at, a.cancelled_at,
  a.completion_note, a.completion_document_id,
  false, 'none'::text, a.notice,
  a.rule_version_id, a.acknowledgment_text, a.acknowledged_at,
  a.source_context_snapshot, a.source_label_snapshot, a.source_url_snapshot
  FROM public.ownership_action_tasks a WHERE a.id = new_id;
END $$;
REVOKE ALL ON FUNCTION public.accept_ownership_action_suggestion(uuid, uuid, uuid, text, text, timestamptz) FROM PUBLIC;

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
  REVOKE ALL ON TABLE public.ownership_action_rules FROM oydp_app;
  REVOKE ALL ON TABLE public.ownership_action_rule_versions FROM oydp_app;
  GRANT SELECT ON TABLE public.ownership_action_rules TO oydp_app;
  GRANT SELECT ON TABLE public.ownership_action_rule_versions TO oydp_app;
  GRANT SELECT ON TABLE public.ownership_action_tasks TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.create_ownership_action_rule_version(
   uuid, text, text, timestamptz, timestamptz, text, text, text, text, text, text) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.publish_ownership_action_rule_version(uuid, uuid) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.withdraw_ownership_action_rule_version(uuid, uuid, text) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.list_applicable_ownership_action_suggestions(uuid, uuid) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.accept_ownership_action_suggestion(uuid, uuid, uuid, text, text, timestamptz) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.open_ownership_action_task(uuid, uuid, text, text, text, timestamptz) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.complete_ownership_action_task(uuid, uuid, uuid, text, uuid) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.cancel_ownership_action_task(uuid, uuid, uuid) TO oydp_app;
  REVOKE ALL ON FUNCTION public.reject_ownership_action_rule_rewrite() FROM oydp_app;
  REVOKE ALL ON FUNCTION public.reject_ownership_action_rule_unsafe_update() FROM oydp_app;
 END IF;
END $$;
