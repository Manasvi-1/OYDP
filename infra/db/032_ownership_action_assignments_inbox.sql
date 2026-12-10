-- E05.1: task assignments with due timezone, visible status, completion policy, and scoped inbox.
-- Extends 024 ownership_action_tasks. Still never changes legal ownership or title.

ALTER TABLE public.ownership_action_tasks
 ADD COLUMN due_timezone text
 CHECK (
  due_timezone IS NULL
  OR (length(btrim(due_timezone)) BETWEEN 1 AND 64 AND due_timezone !~ '[[:cntrl:]]')
);

ALTER TABLE public.ownership_action_tasks
 ADD CONSTRAINT ownership_action_due_pair CHECK (
  due_timezone IS NULL OR due_at IS NOT NULL
);

CREATE INDEX ownership_action_tasks_assignee_inbox_idx
 ON public.ownership_action_tasks (tenant_id, assignee_subject, created_at DESC, id DESC)
 WHERE assignee_subject IS NOT NULL;

CREATE INDEX ownership_action_tasks_created_inbox_idx
 ON public.ownership_action_tasks (tenant_id, created_by, created_at DESC, id DESC);

CREATE OR REPLACE FUNCTION public.ownership_action_visible_status(task_status text, task_due timestamptz)
 RETURNS text
 LANGUAGE sql
 STABLE
 SET search_path = pg_catalog, pg_temp
 AS $$
  SELECT CASE
   WHEN task_status = 'completed' THEN 'completed'
   WHEN task_status = 'cancelled' THEN 'cancelled'
   WHEN task_due IS NOT NULL AND task_due < clock_timestamp() THEN 'overdue'
   WHEN task_due IS NOT NULL AND task_due <= clock_timestamp() + interval '48 hours' THEN 'due_soon'
   ELSE 'open'
  END
$$;
REVOKE ALL ON FUNCTION public.ownership_action_visible_status(text, timestamptz) FROM PUBLIC;

CREATE OR REPLACE FUNCTION public.actor_can_read_property(t uuid, p uuid)
 RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE actor text := nullif(current_setting('app.subject_id', true), '');
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL THEN
  RETURN false;
 END IF;
 PERFORM 1 FROM public.tenant_memberships WHERE tenant_id = t AND subject_id = actor FOR SHARE;
 IF NOT FOUND THEN RETURN false; END IF;
 PERFORM 1 FROM public.properties WHERE tenant_id = t AND id = p AND (
  created_by = actor
  OR EXISTS (
   SELECT 1 FROM public.property_read_grants g
   WHERE g.tenant_id = t AND g.property_id = p AND g.subject_id = actor
     AND NOT g.revoked AND g.expires_at > clock_timestamp())
  OR EXISTS (
   SELECT 1 FROM public.property_write_grants g
   WHERE g.tenant_id = t AND g.property_id = p AND g.subject_id = actor
     AND NOT g.revoked AND g.expires_at > clock_timestamp())
 ) FOR SHARE;
 RETURN FOUND;
END $$;
REVOKE ALL ON FUNCTION public.actor_can_read_property(uuid, uuid) FROM PUBLIC;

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
  OR NEW.due_timezone IS DISTINCT FROM OLD.due_timezone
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
  task_assignee text, task_due timestamptz, task_due_tz text)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, title text, body text, status text,
  assignee_subject text, due_at timestamptz, due_timezone text, source_kind text,
  created_by text, created_at timestamptz, completed_at timestamptz, cancelled_at timestamptz,
  completion_note text, completion_document_id uuid,
  ownership_changed boolean, legal_effect text, notice text)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 new_id uuid;
 assignee text := nullif(btrim(COALESCE(task_assignee, '')), '');
 due_tz text := nullif(btrim(COALESCE(task_due_tz, '')), '');
BEGIN
 task_title := btrim(task_title);
 task_body := btrim(task_body);
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL OR p IS NULL
  OR task_title IS NULL OR length(task_title) NOT BETWEEN 1 AND 200 OR task_title ~ '[[:cntrl:]]'
  OR task_body IS NULL OR length(task_body) NOT BETWEEN 1 AND 10000 OR task_body ~ '[[:cntrl:]]'
  OR (assignee IS NOT NULL AND (length(assignee) > 255 OR assignee ~ '[[:cntrl:]]'))
  OR (task_due IS NULL AND due_tz IS NOT NULL)
  OR (due_tz IS NOT NULL AND (length(due_tz) > 64 OR due_tz ~ '[[:cntrl:]]')) THEN
  RAISE EXCEPTION 'Invalid ownership action' USING ERRCODE = '22023';
 END IF;
 IF due_tz IS NOT NULL THEN
  PERFORM 1 FROM pg_catalog.pg_timezone_names WHERE name = due_tz;
  IF NOT FOUND THEN
   RAISE EXCEPTION 'Invalid ownership action' USING ERRCODE = '22023';
  END IF;
 END IF;
 -- Assignment requires property write authority (owner/editor + creator or write grant).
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
  tenant_id, property_id, title, body, assignee_subject, due_at, due_timezone, created_by)
 VALUES (t, p, task_title, task_body, assignee, task_due, due_tz, actor)
 RETURNING public.ownership_action_tasks.id INTO new_id;

 INSERT INTO public.property_audit_events (tenant_id, property_id, actor_subject, event_type)
 VALUES (t, p, actor, 'ownership_action.opened');

 RETURN QUERY SELECT a.id, a.tenant_id, a.property_id, a.title, a.body, a.status,
  a.assignee_subject, a.due_at, a.due_timezone, a.source_kind,
  a.created_by, a.created_at, a.completed_at, a.cancelled_at,
  a.completion_note, a.completion_document_id,
  false, 'none'::text, a.notice
  FROM public.ownership_action_tasks a WHERE a.id = new_id;
END $$;
REVOKE ALL ON FUNCTION public.open_ownership_action_task(uuid, uuid, text, text, text, timestamptz, text) FROM PUBLIC;

CREATE FUNCTION public.complete_ownership_action_task(
  t uuid, p uuid, task uuid, note text, evidence_document uuid)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, title text, body text, status text,
  assignee_subject text, due_at timestamptz, due_timezone text, source_kind text,
  created_by text, created_at timestamptz, completed_at timestamptz, cancelled_at timestamptz,
  completion_note text, completion_document_id uuid,
  ownership_changed boolean, legal_effect text, notice text)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 task_assignee text;
BEGIN
 note := btrim(note);
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR p IS NULL OR task IS NULL
  OR note IS NULL OR length(note) NOT BETWEEN 1 AND 2000 OR note ~ '[[:cntrl:]]' THEN
  RAISE EXCEPTION 'Invalid ownership action' USING ERRCODE = '22023';
 END IF;
 SELECT a.assignee_subject INTO task_assignee
  FROM public.ownership_action_tasks a
  WHERE a.tenant_id = t AND a.property_id = p AND a.id = task AND a.status = 'open'
  FOR UPDATE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 -- Completion: property writers, or the assigned subject who can still read the property.
 IF public.actor_can_edit_property(t, p) THEN
  NULL;
 ELSIF task_assignee IS NOT NULL
   AND task_assignee = actor
   AND public.actor_can_read_property(t, p) THEN
  NULL;
 ELSE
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
  a.assignee_subject, a.due_at, a.due_timezone, a.source_kind,
  a.created_by, a.created_at, a.completed_at, a.cancelled_at,
  a.completion_note, a.completion_document_id,
  false, 'none'::text, a.notice
  FROM public.ownership_action_tasks a WHERE a.id = task;
END $$;
REVOKE ALL ON FUNCTION public.complete_ownership_action_task(uuid, uuid, uuid, text, uuid) FROM PUBLIC;

CREATE FUNCTION public.cancel_ownership_action_task(t uuid, p uuid, task uuid)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, title text, body text, status text,
  assignee_subject text, due_at timestamptz, due_timezone text, source_kind text,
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
 -- Cancel remains writer-only; assignees cannot cancel.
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
  a.assignee_subject, a.due_at, a.due_timezone, a.source_kind,
  a.created_by, a.created_at, a.completed_at, a.cancelled_at,
  a.completion_note, a.completion_document_id,
  false, 'none'::text, a.notice
  FROM public.ownership_action_tasks a WHERE a.id = task;
END $$;
REVOKE ALL ON FUNCTION public.cancel_ownership_action_task(uuid, uuid, uuid) FROM PUBLIC;

DO $$
BEGIN
 IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'oydp_app') THEN
  GRANT SELECT ON TABLE public.ownership_action_tasks TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.ownership_action_visible_status(text, timestamptz) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.open_ownership_action_task(uuid, uuid, text, text, text, timestamptz, text) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.complete_ownership_action_task(uuid, uuid, uuid, text, uuid) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.cancel_ownership_action_task(uuid, uuid, uuid) TO oydp_app;
  REVOKE ALL ON FUNCTION public.actor_can_read_property(uuid, uuid) FROM oydp_app;
  REVOKE ALL ON FUNCTION public.reject_ownership_action_rewrite() FROM oydp_app;
  REVOKE ALL ON FUNCTION public.reject_ownership_action_unsafe_update() FROM oydp_app;
 END IF;
END $$;
