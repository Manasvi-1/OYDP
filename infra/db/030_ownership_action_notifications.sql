-- E05.3: opted-in ownership-action notifications.
-- Channel preferences, enqueue/dedupe, delivery state, quiet periods, retry,
-- and cancellation on opt-out / task cancel / assignee or membership revocation.
-- Message previews never include task title, body, property label, or evidence.
-- Follows 029_academy_course_completion.sql.
-- Workspace completion still records task state only (no ownership/title effect).

-- ---------------------------------------------------------------------------
-- Supported coverage helper (Bengaluru Urban/Rural, other KA districts, Hyderabad)
-- ---------------------------------------------------------------------------
CREATE FUNCTION public.ownership_action_region_supported(jurisdiction text)
 RETURNS boolean
 LANGUAGE sql
 IMMUTABLE
 SET search_path = pg_catalog, pg_temp AS $$
  SELECT CASE
    WHEN jurisdiction IS NULL THEN false
    -- Karnataka District Portal: https://karnataka.s3waas.gov.in/
    WHEN lower(btrim(jurisdiction)) IN (
      'bagalkote', 'ballari', 'belagavi', 'bengaluru rural', 'bengaluru urban', 'bidar',
      'chamarajanagara', 'chikkaballapura', 'chikkamagaluru', 'chitradurga', 'dakshina kannada',
      'davanagere', 'dharwad', 'gadag', 'hassan', 'haveri', 'kalaburagi', 'kodagu', 'kolar',
      'koppal', 'mandya', 'mysuru', 'raichur', 'ramanagara', 'bengaluru south', 'shivamogga',
      'tumakuru', 'udupi', 'uttara kannada', 'vijayanagara', 'vijayapura', 'yadgir',
      'bagalkot', 'bangalore rural', 'bangalore urban', 'davangere', 'hubballi', 'kalaburgi',
      'kolara', 'mangaluru', 'mangalore', 'mysore', 'vijayanagar', 'hyderabad', 'ka', 'karnataka'
    ) THEN true
    WHEN btrim(jurisdiction) ~* '^(bengaluru|bangalore|karnataka|ka)([[:space:]].*)?$' THEN true
    WHEN btrim(jurisdiction) ~* 'hyderabad' THEN true
    ELSE false
  END;
$$;
REVOKE ALL ON FUNCTION public.ownership_action_region_supported(text) FROM PUBLIC;

-- ---------------------------------------------------------------------------
-- Channel preferences (explicit opt-in; quiet periods in preference timezone)
-- ---------------------------------------------------------------------------
CREATE TABLE public.notification_channel_preferences (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 subject_id text NOT NULL CHECK (length(subject_id) BETWEEN 1 AND 255 AND btrim(subject_id) = subject_id),
 channel text NOT NULL CHECK (channel IN ('email', 'in_app')),
 opted_in boolean NOT NULL DEFAULT false,
 quiet_start_minute smallint CHECK (quiet_start_minute IS NULL OR quiet_start_minute BETWEEN 0 AND 1439),
 quiet_end_minute smallint CHECK (quiet_end_minute IS NULL OR quiet_end_minute BETWEEN 0 AND 1439),
 timezone text NOT NULL DEFAULT 'Asia/Kolkata'
  CHECK (timezone IN ('UTC', 'Asia/Kolkata')),
 updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE (tenant_id, subject_id, channel),
 CHECK (
  (quiet_start_minute IS NULL AND quiet_end_minute IS NULL)
  OR (quiet_start_minute IS NOT NULL AND quiet_end_minute IS NOT NULL
      AND quiet_start_minute IS DISTINCT FROM quiet_end_minute)
 )
);
CREATE INDEX notification_channel_preferences_subject_idx
 ON public.notification_channel_preferences (tenant_id, subject_id);
ALTER TABLE public.notification_channel_preferences ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.notification_channel_preferences FORCE ROW LEVEL SECURITY;
CREATE POLICY notification_channel_preferences_self_read
 ON public.notification_channel_preferences FOR SELECT USING (
  tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
  AND subject_id = nullif(current_setting('app.subject_id', true), '')
  AND EXISTS (
   SELECT 1 FROM public.tenant_memberships m
   WHERE m.tenant_id = notification_channel_preferences.tenant_id
     AND m.subject_id = notification_channel_preferences.subject_id)
 );
REVOKE ALL ON public.notification_channel_preferences FROM PUBLIC;

CREATE FUNCTION public.reject_notification_preference_rewrite()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 RAISE EXCEPTION 'Notification preferences are mutable only through helpers' USING ERRCODE = '42501';
END $$;
REVOKE ALL ON FUNCTION public.reject_notification_preference_rewrite() FROM PUBLIC;
CREATE TRIGGER notification_channel_preferences_no_delete
 BEFORE DELETE ON public.notification_channel_preferences
 FOR EACH ROW EXECUTE FUNCTION public.reject_notification_preference_rewrite();
CREATE TRIGGER notification_channel_preferences_no_truncate
 BEFORE TRUNCATE ON public.notification_channel_preferences
 FOR EACH STATEMENT EXECUTE FUNCTION public.reject_notification_preference_rewrite();

-- ---------------------------------------------------------------------------
-- Reminder rules (withdrawn/stale rules cancel undelivered notifications)
-- ---------------------------------------------------------------------------
CREATE TABLE public.ownership_action_reminder_rules (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 property_id uuid NOT NULL,
 task_id uuid NOT NULL,
 rule_kind text NOT NULL CHECK (rule_kind IN ('assignment', 'due_reminder')),
 channel text NOT NULL CHECK (channel IN ('email', 'in_app')),
 recipient_subject text NOT NULL CHECK (length(recipient_subject) BETWEEN 1 AND 255),
 status text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'withdrawn', 'stale')),
 effective_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 withdrawn_at timestamptz,
 stale_at timestamptz,
 UNIQUE (tenant_id, id),
 UNIQUE (tenant_id, task_id, rule_kind, channel, recipient_subject),
 FOREIGN KEY (tenant_id, property_id, task_id)
  REFERENCES public.ownership_action_tasks (tenant_id, property_id, id),
 CHECK (
  (status = 'active' AND withdrawn_at IS NULL AND stale_at IS NULL)
  OR (status = 'withdrawn' AND withdrawn_at IS NOT NULL AND stale_at IS NULL)
  OR (status = 'stale' AND stale_at IS NOT NULL AND withdrawn_at IS NULL)
 )
);
CREATE INDEX ownership_action_reminder_rules_task_idx
 ON public.ownership_action_reminder_rules (tenant_id, task_id, status);
ALTER TABLE public.ownership_action_reminder_rules ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ownership_action_reminder_rules FORCE ROW LEVEL SECURITY;
CREATE POLICY ownership_action_reminder_rules_read ON public.ownership_action_reminder_rules FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND (
  recipient_subject = nullif(current_setting('app.subject_id', true), '')
  OR EXISTS (
   SELECT 1 FROM public.properties p
   WHERE p.tenant_id = ownership_action_reminder_rules.tenant_id
     AND p.id = ownership_action_reminder_rules.property_id)
 )
);
REVOKE ALL ON public.ownership_action_reminder_rules FROM PUBLIC;

CREATE FUNCTION public.reject_reminder_rule_rewrite()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 RAISE EXCEPTION 'Reminder rules are append-only except status transitions via helpers' USING ERRCODE = '42501';
END $$;
REVOKE ALL ON FUNCTION public.reject_reminder_rule_rewrite() FROM PUBLIC;

CREATE FUNCTION public.reject_reminder_rule_unsafe_update()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 IF NEW.id IS DISTINCT FROM OLD.id
  OR NEW.tenant_id IS DISTINCT FROM OLD.tenant_id
  OR NEW.property_id IS DISTINCT FROM OLD.property_id
  OR NEW.task_id IS DISTINCT FROM OLD.task_id
  OR NEW.rule_kind IS DISTINCT FROM OLD.rule_kind
  OR NEW.channel IS DISTINCT FROM OLD.channel
  OR NEW.recipient_subject IS DISTINCT FROM OLD.recipient_subject
  OR NEW.effective_at IS DISTINCT FROM OLD.effective_at THEN
  RAISE EXCEPTION 'Reminder rules are append-only except status transitions via helpers' USING ERRCODE = '42501';
 END IF;
 RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION public.reject_reminder_rule_unsafe_update() FROM PUBLIC;

CREATE TRIGGER ownership_action_reminder_rules_guard_update
 BEFORE UPDATE ON public.ownership_action_reminder_rules
 FOR EACH ROW EXECUTE FUNCTION public.reject_reminder_rule_unsafe_update();
CREATE TRIGGER ownership_action_reminder_rules_no_delete
 BEFORE DELETE ON public.ownership_action_reminder_rules
 FOR EACH ROW EXECUTE FUNCTION public.reject_reminder_rule_rewrite();
CREATE TRIGGER ownership_action_reminder_rules_no_truncate
 BEFORE TRUNCATE ON public.ownership_action_reminder_rules
 FOR EACH STATEMENT EXECUTE FUNCTION public.reject_reminder_rule_rewrite();

-- ---------------------------------------------------------------------------
-- Notification outbox (deduped delivery state)
-- ---------------------------------------------------------------------------
CREATE TABLE public.ownership_action_notifications (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 property_id uuid NOT NULL,
 task_id uuid NOT NULL,
 rule_id uuid NOT NULL,
 recipient_subject text NOT NULL CHECK (length(recipient_subject) BETWEEN 1 AND 255),
 channel text NOT NULL CHECK (channel IN ('email', 'in_app')),
 event_kind text NOT NULL CHECK (event_kind IN ('assignment', 'due_reminder')),
 dedupe_key text NOT NULL CHECK (length(dedupe_key) BETWEEN 1 AND 350),
 preview_text text NOT NULL CHECK (
  length(preview_text) BETWEEN 1 AND 120
  AND preview_text IN (
   'OYDP workspace task assignment reminder',
   'OYDP workspace task due reminder'
  )
 ),
 status text NOT NULL DEFAULT 'pending'
  CHECK (status IN ('pending', 'deferred', 'delivered', 'failed', 'cancelled')),
 scheduled_for timestamptz NOT NULL,
 attempt_count integer NOT NULL DEFAULT 0 CHECK (attempt_count >= 0 AND attempt_count <= 20),
 max_attempts integer NOT NULL DEFAULT 5 CHECK (max_attempts BETWEEN 1 AND 20),
 last_attempt_at timestamptz,
 delivered_at timestamptz,
 cancelled_at timestamptz,
 cancel_reason text CHECK (
  cancel_reason IS NULL OR cancel_reason IN (
   'opt_out', 'task_cancelled', 'task_completed', 'assignee_revoked',
   'membership_revoked', 'stale_rule', 'withdrawn_rule', 'duplicate', 'region_unsupported'
  )
 ),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE (tenant_id, id),
 UNIQUE (tenant_id, dedupe_key),
 FOREIGN KEY (tenant_id, property_id, task_id)
  REFERENCES public.ownership_action_tasks (tenant_id, property_id, id),
 FOREIGN KEY (tenant_id, rule_id)
  REFERENCES public.ownership_action_reminder_rules (tenant_id, id),
 CHECK (
  (status IN ('pending', 'deferred') AND delivered_at IS NULL AND cancelled_at IS NULL AND cancel_reason IS NULL)
  OR (status = 'delivered' AND delivered_at IS NOT NULL AND cancelled_at IS NULL AND cancel_reason IS NULL)
  OR (status = 'failed' AND delivered_at IS NULL AND cancelled_at IS NULL AND cancel_reason IS NULL)
  OR (status = 'cancelled' AND cancelled_at IS NOT NULL AND delivered_at IS NULL AND cancel_reason IS NOT NULL)
 )
);
CREATE INDEX ownership_action_notifications_pending_idx
 ON public.ownership_action_notifications (scheduled_for, id)
 WHERE status IN ('pending', 'deferred');
CREATE INDEX ownership_action_notifications_recipient_idx
 ON public.ownership_action_notifications (tenant_id, recipient_subject, created_at DESC, id DESC);
ALTER TABLE public.ownership_action_notifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ownership_action_notifications FORCE ROW LEVEL SECURITY;
CREATE POLICY ownership_action_notifications_self_read ON public.ownership_action_notifications FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND recipient_subject = nullif(current_setting('app.subject_id', true), '')
);
REVOKE ALL ON public.ownership_action_notifications FROM PUBLIC;

CREATE FUNCTION public.reject_notification_rewrite()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 RAISE EXCEPTION 'Ownership action notifications are mutable only through helpers' USING ERRCODE = '42501';
END $$;
REVOKE ALL ON FUNCTION public.reject_notification_rewrite() FROM PUBLIC;

CREATE FUNCTION public.reject_notification_unsafe_update()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 IF NEW.id IS DISTINCT FROM OLD.id
  OR NEW.tenant_id IS DISTINCT FROM OLD.tenant_id
  OR NEW.property_id IS DISTINCT FROM OLD.property_id
  OR NEW.task_id IS DISTINCT FROM OLD.task_id
  OR NEW.rule_id IS DISTINCT FROM OLD.rule_id
  OR NEW.recipient_subject IS DISTINCT FROM OLD.recipient_subject
  OR NEW.channel IS DISTINCT FROM OLD.channel
  OR NEW.event_kind IS DISTINCT FROM OLD.event_kind
  OR NEW.dedupe_key IS DISTINCT FROM OLD.dedupe_key
  OR NEW.preview_text IS DISTINCT FROM OLD.preview_text
  OR NEW.max_attempts IS DISTINCT FROM OLD.max_attempts
  OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
  RAISE EXCEPTION 'Ownership action notifications are mutable only through helpers' USING ERRCODE = '42501';
 END IF;
 RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION public.reject_notification_unsafe_update() FROM PUBLIC;

CREATE TRIGGER ownership_action_notifications_guard_update
 BEFORE UPDATE ON public.ownership_action_notifications
 FOR EACH ROW EXECUTE FUNCTION public.reject_notification_unsafe_update();
CREATE TRIGGER ownership_action_notifications_no_delete
 BEFORE DELETE ON public.ownership_action_notifications
 FOR EACH ROW EXECUTE FUNCTION public.reject_notification_rewrite();
CREATE TRIGGER ownership_action_notifications_no_truncate
 BEFORE TRUNCATE ON public.ownership_action_notifications
 FOR EACH STATEMENT EXECUTE FUNCTION public.reject_notification_rewrite();

-- ---------------------------------------------------------------------------
-- Preference upsert + opt-out cancellation
-- ---------------------------------------------------------------------------
CREATE FUNCTION public.upsert_notification_channel_preference(
  t uuid, pref_channel text, pref_opted_in boolean,
  quiet_start smallint, quiet_end smallint, pref_timezone text)
 RETURNS TABLE (
  id uuid, tenant_id uuid, subject_id text, channel text, opted_in boolean,
  quiet_start_minute smallint, quiet_end_minute smallint, timezone text, updated_at timestamptz)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 tz text := COALESCE(nullif(btrim(pref_timezone), ''), 'Asia/Kolkata');
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid
  OR actor IS NULL
  OR pref_channel IS NULL OR pref_channel NOT IN ('email', 'in_app')
  OR pref_opted_in IS NULL
  OR tz NOT IN ('UTC', 'Asia/Kolkata')
  OR (quiet_start IS NULL) <> (quiet_end IS NULL)
  OR (quiet_start IS NOT NULL AND (quiet_start NOT BETWEEN 0 AND 1439 OR quiet_end NOT BETWEEN 0 AND 1439
      OR quiet_start = quiet_end)) THEN
  RAISE EXCEPTION 'Invalid notification preference' USING ERRCODE = '22023';
 END IF;
 PERFORM 1 FROM public.tenant_memberships
  WHERE tenant_id = t AND subject_id = actor FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;

 INSERT INTO public.notification_channel_preferences AS p (
  tenant_id, subject_id, channel, opted_in, quiet_start_minute, quiet_end_minute, timezone, updated_at)
 VALUES (t, actor, pref_channel, pref_opted_in, quiet_start, quiet_end, tz, clock_timestamp())
 ON CONFLICT (tenant_id, subject_id, channel) DO UPDATE
  SET opted_in = EXCLUDED.opted_in,
      quiet_start_minute = EXCLUDED.quiet_start_minute,
      quiet_end_minute = EXCLUDED.quiet_end_minute,
      timezone = EXCLUDED.timezone,
      updated_at = clock_timestamp();

 IF NOT pref_opted_in THEN
  UPDATE public.ownership_action_notifications n
   SET status = 'cancelled',
       cancelled_at = clock_timestamp(),
       cancel_reason = 'opt_out'
   WHERE n.tenant_id = t
     AND n.recipient_subject = actor
     AND n.channel = pref_channel
     AND n.status IN ('pending', 'deferred');
 END IF;

 RETURN QUERY
  SELECT p.id, p.tenant_id, p.subject_id, p.channel, p.opted_in,
         p.quiet_start_minute, p.quiet_end_minute, p.timezone, p.updated_at
    FROM public.notification_channel_preferences p
   WHERE p.tenant_id = t AND p.subject_id = actor AND p.channel = pref_channel;
END $$;
REVOKE ALL ON FUNCTION public.upsert_notification_channel_preference(uuid, text, boolean, smallint, smallint, text) FROM PUBLIC;

-- ---------------------------------------------------------------------------
-- Cancel helpers
-- ---------------------------------------------------------------------------
CREATE FUNCTION public._cancel_ownership_action_notifications(
  t uuid, task uuid, reason text, recipient text DEFAULT NULL, channel_filter text DEFAULT NULL)
 RETURNS integer
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
 updated integer := 0;
BEGIN
 IF reason IS NULL OR reason NOT IN (
   'opt_out', 'task_cancelled', 'task_completed', 'assignee_revoked',
   'membership_revoked', 'stale_rule', 'withdrawn_rule', 'duplicate', 'region_unsupported'
 ) THEN
  RAISE EXCEPTION 'Invalid notification preference' USING ERRCODE = '22023';
 END IF;
 UPDATE public.ownership_action_notifications n
  SET status = 'cancelled',
      cancelled_at = clock_timestamp(),
      cancel_reason = reason
  WHERE n.tenant_id = t
    AND (task IS NULL OR n.task_id = task)
    AND (recipient IS NULL OR n.recipient_subject = recipient)
    AND (channel_filter IS NULL OR n.channel = channel_filter)
    AND n.status IN ('pending', 'deferred');
 GET DIAGNOSTICS updated = ROW_COUNT;

 IF reason IN ('task_cancelled', 'task_completed', 'stale_rule', 'assignee_revoked') AND task IS NOT NULL THEN
  UPDATE public.ownership_action_reminder_rules r
   SET status = 'stale', stale_at = clock_timestamp()
   WHERE r.tenant_id = t AND r.task_id = task AND r.status = 'active'
     AND (recipient IS NULL OR r.recipient_subject = recipient)
     AND (channel_filter IS NULL OR r.channel = channel_filter);
 ELSIF reason = 'withdrawn_rule' AND task IS NOT NULL THEN
  UPDATE public.ownership_action_reminder_rules r
   SET status = 'withdrawn', withdrawn_at = clock_timestamp()
   WHERE r.tenant_id = t AND r.task_id = task AND r.status = 'active'
     AND (recipient IS NULL OR r.recipient_subject = recipient)
     AND (channel_filter IS NULL OR r.channel = channel_filter);
 END IF;
 RETURN updated;
END $$;
REVOKE ALL ON FUNCTION public._cancel_ownership_action_notifications(uuid, uuid, text, text, text) FROM PUBLIC;

CREATE FUNCTION public.withdraw_ownership_action_reminder_rule(t uuid, rule uuid)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, task_id uuid, rule_kind text,
  channel text, recipient_subject text, status text, effective_at timestamptz,
  withdrawn_at timestamptz, stale_at timestamptz)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 task uuid;
 prop uuid;
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid
  OR actor IS NULL OR rule IS NULL THEN
  RAISE EXCEPTION 'Invalid notification preference' USING ERRCODE = '22023';
 END IF;
 SELECT r.task_id, r.property_id INTO task, prop
  FROM public.ownership_action_reminder_rules r
  WHERE r.tenant_id = t AND r.id = rule AND r.status = 'active'
  FOR UPDATE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 IF NOT public.actor_can_edit_property(t, prop) THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 UPDATE public.ownership_action_reminder_rules
  SET status = 'withdrawn', withdrawn_at = clock_timestamp()
  WHERE tenant_id = t AND id = rule AND status = 'active';
 UPDATE public.ownership_action_notifications n
  SET status = 'cancelled',
      cancelled_at = clock_timestamp(),
      cancel_reason = 'withdrawn_rule'
  WHERE n.tenant_id = t AND n.rule_id = rule AND n.status IN ('pending', 'deferred');
 RETURN QUERY SELECT r.id, r.tenant_id, r.property_id, r.task_id, r.rule_kind,
  r.channel, r.recipient_subject, r.status, r.effective_at, r.withdrawn_at, r.stale_at
  FROM public.ownership_action_reminder_rules r WHERE r.id = rule;
END $$;
REVOKE ALL ON FUNCTION public.withdraw_ownership_action_reminder_rule(uuid, uuid) FROM PUBLIC;

-- ---------------------------------------------------------------------------
-- Enqueue (region + opt-in gated; deduped; privacy-safe preview)
-- ---------------------------------------------------------------------------
CREATE FUNCTION public.enqueue_ownership_action_notifications(t uuid, p uuid, task uuid)
 RETURNS integer
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 task_status text;
 assignee text;
 due timestamptz;
 jurisdiction text;
 pref RECORD;
 rule_id uuid;
 event_kind text;
 preview text;
 scheduled timestamptz;
 dedupe text;
 inserted integer := 0;
 rowcount integer := 0;
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid
  OR actor IS NULL OR p IS NULL OR task IS NULL THEN
  RAISE EXCEPTION 'Invalid ownership action' USING ERRCODE = '22023';
 END IF;
 IF NOT public.actor_can_edit_property(t, p) THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;

 SELECT a.status, a.assignee_subject, a.due_at
   INTO task_status, assignee, due
   FROM public.ownership_action_tasks a
  WHERE a.tenant_id = t AND a.property_id = p AND a.id = task
  FOR UPDATE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 SELECT prop.jurisdiction INTO jurisdiction
   FROM public.properties prop
  WHERE prop.tenant_id = t AND prop.id = p;
 IF task_status IS DISTINCT FROM 'open' OR assignee IS NULL THEN
  RETURN 0;
 END IF;
 IF NOT public.ownership_action_region_supported(jurisdiction) THEN
  RETURN 0;
 END IF;

 FOR pref IN
  SELECT c.channel, c.quiet_start_minute, c.quiet_end_minute, c.timezone
    FROM public.notification_channel_preferences c
   WHERE c.tenant_id = t AND c.subject_id = assignee AND c.opted_in = true
 LOOP
  FOREACH event_kind IN ARRAY ARRAY['assignment', 'due_reminder'] LOOP
   IF event_kind = 'due_reminder' AND due IS NULL THEN
    CONTINUE;
   END IF;
   preview := CASE event_kind
    WHEN 'assignment' THEN 'OYDP workspace task assignment reminder'
    ELSE 'OYDP workspace task due reminder'
   END;
   scheduled := CASE event_kind
    WHEN 'assignment' THEN clock_timestamp()
    ELSE due
   END;
   dedupe := task::text || ':' || event_kind || ':' || pref.channel || ':' || assignee;

   INSERT INTO public.ownership_action_reminder_rules (
    tenant_id, property_id, task_id, rule_kind, channel, recipient_subject)
   VALUES (t, p, task, event_kind, pref.channel, assignee)
   ON CONFLICT (tenant_id, task_id, rule_kind, channel, recipient_subject) DO NOTHING;

   SELECT r.id INTO rule_id
     FROM public.ownership_action_reminder_rules r
    WHERE r.tenant_id = t AND r.task_id = task AND r.rule_kind = event_kind
      AND r.channel = pref.channel AND r.recipient_subject = assignee
      AND r.status = 'active';
   IF rule_id IS NULL THEN
    CONTINUE;
   END IF;

   INSERT INTO public.ownership_action_notifications (
    tenant_id, property_id, task_id, rule_id, recipient_subject, channel,
    event_kind, dedupe_key, preview_text, status, scheduled_for)
   VALUES (
    t, p, task, rule_id, assignee, pref.channel, event_kind, dedupe, preview,
    'pending', scheduled)
   ON CONFLICT (tenant_id, dedupe_key) DO NOTHING;
   GET DIAGNOSTICS rowcount = ROW_COUNT;
   inserted := inserted + rowcount;
  END LOOP;
 END LOOP;
 RETURN inserted;
END $$;
REVOKE ALL ON FUNCTION public.enqueue_ownership_action_notifications(uuid, uuid, uuid) FROM PUBLIC;

-- ---------------------------------------------------------------------------
-- Quiet-period deferral helper
-- ---------------------------------------------------------------------------
CREATE FUNCTION public._notification_after_quiet_period(
  when_ts timestamptz, tz text, quiet_start smallint, quiet_end smallint)
 RETURNS timestamptz
 LANGUAGE plpgsql
 STABLE
 SET search_path = pg_catalog, pg_temp AS $$
DECLARE
 local_ts timestamp;
 local_minute integer;
 day_start timestamptz;
BEGIN
 IF quiet_start IS NULL OR quiet_end IS NULL THEN
  RETURN when_ts;
 END IF;
 local_ts := timezone(tz, when_ts);
 local_minute := (EXTRACT(HOUR FROM local_ts)::integer * 60) + EXTRACT(MINUTE FROM local_ts)::integer;
 day_start := date_trunc('day', when_ts AT TIME ZONE tz) AT TIME ZONE tz;
 IF quiet_start < quiet_end THEN
  IF local_minute >= quiet_start AND local_minute < quiet_end THEN
   RETURN day_start + make_interval(mins => quiet_end);
  END IF;
 ELSE
  -- Overnight quiet window (e.g. 22:00–06:00).
  IF local_minute >= quiet_start OR local_minute < quiet_end THEN
   IF local_minute >= quiet_start THEN
    RETURN day_start + interval '1 day' + make_interval(mins => quiet_end);
   END IF;
   RETURN day_start + make_interval(mins => quiet_end);
  END IF;
 END IF;
 RETURN when_ts;
END $$;
REVOKE ALL ON FUNCTION public._notification_after_quiet_period(timestamptz, text, smallint, smallint) FROM PUBLIC;

-- ---------------------------------------------------------------------------
-- Process / deliver one notification (eligibility + quiet + retry)
-- ---------------------------------------------------------------------------
CREATE FUNCTION public.process_ownership_action_notification(t uuid, note uuid)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, task_id uuid, rule_id uuid,
  recipient_subject text, channel text, event_kind text, dedupe_key text,
  preview_text text, status text, scheduled_for timestamptz, attempt_count integer,
  max_attempts integer, last_attempt_at timestamptz, delivered_at timestamptz,
  cancelled_at timestamptz, cancel_reason text, created_at timestamptz)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 n public.ownership_action_notifications%ROWTYPE;
 task_status text;
 assignee text;
 rule_status text;
 opted boolean;
 quiet_start smallint;
 quiet_end smallint;
 tz text;
 next_at timestamptz;
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid
  OR actor IS NULL OR note IS NULL THEN
  RAISE EXCEPTION 'Invalid notification preference' USING ERRCODE = '22023';
 END IF;

 SELECT * INTO n FROM public.ownership_action_notifications
  WHERE tenant_id = t AND id = note FOR UPDATE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 IF n.recipient_subject IS DISTINCT FROM actor
  AND NOT public.actor_can_edit_property(t, n.property_id) THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 IF n.status NOT IN ('pending', 'deferred') THEN
  RETURN QUERY SELECT n.id, n.tenant_id, n.property_id, n.task_id, n.rule_id,
   n.recipient_subject, n.channel, n.event_kind, n.dedupe_key, n.preview_text,
   n.status, n.scheduled_for, n.attempt_count, n.max_attempts, n.last_attempt_at,
   n.delivered_at, n.cancelled_at, n.cancel_reason, n.created_at;
  RETURN;
 END IF;
 IF n.scheduled_for > clock_timestamp() THEN
  RETURN QUERY SELECT n.id, n.tenant_id, n.property_id, n.task_id, n.rule_id,
   n.recipient_subject, n.channel, n.event_kind, n.dedupe_key, n.preview_text,
   n.status, n.scheduled_for, n.attempt_count, n.max_attempts, n.last_attempt_at,
   n.delivered_at, n.cancelled_at, n.cancel_reason, n.created_at;
  RETURN;
 END IF;

 SELECT a.status, a.assignee_subject INTO task_status, assignee
   FROM public.ownership_action_tasks a
  WHERE a.tenant_id = t AND a.id = n.task_id;
 IF task_status = 'cancelled' THEN
  PERFORM public._cancel_ownership_action_notifications(t, n.task_id, 'task_cancelled', NULL, NULL);
 ELSIF task_status = 'completed' THEN
  PERFORM public._cancel_ownership_action_notifications(t, n.task_id, 'task_completed', NULL, NULL);
 ELSIF assignee IS DISTINCT FROM n.recipient_subject THEN
  PERFORM public._cancel_ownership_action_notifications(
    t, n.task_id, 'assignee_revoked', n.recipient_subject, n.channel);
 ELSIF NOT EXISTS (
   SELECT 1 FROM public.tenant_memberships m
    WHERE m.tenant_id = t AND m.subject_id = n.recipient_subject) THEN
  PERFORM public._cancel_ownership_action_notifications(
    t, NULL, 'membership_revoked', n.recipient_subject, NULL);
 ELSE
  SELECT r.status INTO rule_status FROM public.ownership_action_reminder_rules r
   WHERE r.tenant_id = t AND r.id = n.rule_id;
  IF rule_status = 'withdrawn' THEN
   UPDATE public.ownership_action_notifications
    SET status = 'cancelled', cancelled_at = clock_timestamp(), cancel_reason = 'withdrawn_rule'
    WHERE id = n.id AND status IN ('pending', 'deferred', 'failed');
  ELSIF rule_status IS DISTINCT FROM 'active' THEN
   UPDATE public.ownership_action_notifications
    SET status = 'cancelled', cancelled_at = clock_timestamp(), cancel_reason = 'stale_rule'
    WHERE id = n.id AND status IN ('pending', 'deferred', 'failed');
  ELSE
   SELECT c.opted_in, c.quiet_start_minute, c.quiet_end_minute, c.timezone
     INTO opted, quiet_start, quiet_end, tz
     FROM public.notification_channel_preferences c
    WHERE c.tenant_id = t AND c.subject_id = n.recipient_subject AND c.channel = n.channel;
   IF opted IS DISTINCT FROM true THEN
    UPDATE public.ownership_action_notifications
     SET status = 'cancelled', cancelled_at = clock_timestamp(), cancel_reason = 'opt_out'
     WHERE id = n.id AND status IN ('pending', 'deferred', 'failed');
   ELSE
    next_at := public._notification_after_quiet_period(
      clock_timestamp(), COALESCE(tz, 'Asia/Kolkata'), quiet_start, quiet_end);
    IF next_at > clock_timestamp() THEN
     UPDATE public.ownership_action_notifications
      SET status = 'deferred',
          scheduled_for = next_at
      WHERE id = n.id;
    ELSIF n.channel = 'email' THEN
     -- External delivery stays pending until the transport acknowledges it.
     UPDATE public.ownership_action_notifications SET status = 'pending' WHERE id = n.id;
    ELSE
     -- The persistent in-app inbox is the delivery destination for this channel.
     UPDATE public.ownership_action_notifications
      SET status = 'delivered',
          delivered_at = clock_timestamp(),
          attempt_count = attempt_count + 1,
          last_attempt_at = clock_timestamp()
      WHERE id = n.id AND status IN ('pending', 'deferred', 'failed');
    END IF;
   END IF;
  END IF;
 END IF;

 RETURN QUERY SELECT x.id, x.tenant_id, x.property_id, x.task_id, x.rule_id,
  x.recipient_subject, x.channel, x.event_kind, x.dedupe_key, x.preview_text,
  x.status, x.scheduled_for, x.attempt_count, x.max_attempts, x.last_attempt_at,
  x.delivered_at, x.cancelled_at, x.cancel_reason, x.created_at
  FROM public.ownership_action_notifications x WHERE x.id = note;
END $$;
REVOKE ALL ON FUNCTION public.process_ownership_action_notification(uuid, uuid) FROM PUBLIC;

CREATE FUNCTION public.retry_failed_ownership_action_notification(t uuid, note uuid)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, task_id uuid, rule_id uuid,
  recipient_subject text, channel text, event_kind text, dedupe_key text,
  preview_text text, status text, scheduled_for timestamptz, attempt_count integer,
  max_attempts integer, last_attempt_at timestamptz, delivered_at timestamptz,
  cancelled_at timestamptz, cancel_reason text, created_at timestamptz)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 n public.ownership_action_notifications%ROWTYPE;
 backoff interval;
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid
  OR actor IS NULL OR note IS NULL THEN
  RAISE EXCEPTION 'Invalid notification preference' USING ERRCODE = '22023';
 END IF;
 SELECT * INTO n FROM public.ownership_action_notifications
  WHERE tenant_id = t AND id = note FOR UPDATE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 IF n.recipient_subject IS DISTINCT FROM actor
  AND NOT public.actor_can_edit_property(t, n.property_id) THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 IF n.status <> 'failed' OR n.last_attempt_at IS NULL OR n.attempt_count >= n.max_attempts THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 backoff := make_interval(mins => (2 ^ LEAST(n.attempt_count - 1, 4))::integer);
 UPDATE public.ownership_action_notifications
  SET status = 'pending',
      scheduled_for = GREATEST(n.scheduled_for, n.last_attempt_at + backoff)
  WHERE id = n.id;
 RETURN QUERY SELECT x.id, x.tenant_id, x.property_id, x.task_id, x.rule_id,
  x.recipient_subject, x.channel, x.event_kind, x.dedupe_key, x.preview_text,
  x.status, x.scheduled_for, x.attempt_count, x.max_attempts, x.last_attempt_at,
  x.delivered_at, x.cancelled_at, x.cancel_reason, x.created_at
  FROM public.ownership_action_notifications x WHERE x.id = note;
END $$;
REVOKE ALL ON FUNCTION public.retry_failed_ownership_action_notification(uuid, uuid) FROM PUBLIC;

CREATE FUNCTION public.process_due_ownership_action_notifications(t uuid, batch_limit integer DEFAULT 50)
 RETURNS integer
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 note_id uuid;
 processed integer := 0;
 lim integer := COALESCE(batch_limit, 50);
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL THEN
  RAISE EXCEPTION 'Invalid notification preference' USING ERRCODE = '22023';
 END IF;
 IF lim < 1 OR lim > 500 THEN
  RAISE EXCEPTION 'Invalid notification preference' USING ERRCODE = '22023';
 END IF;
 PERFORM 1 FROM public.tenant_memberships
  WHERE tenant_id = t AND subject_id = actor FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;

 FOR note_id IN
  SELECT n.id FROM public.ownership_action_notifications n
   WHERE n.tenant_id = t
     AND n.status IN ('pending', 'deferred')
     AND n.scheduled_for <= clock_timestamp()
     AND (n.recipient_subject = actor OR public.actor_can_edit_property(t, n.property_id))
   ORDER BY n.scheduled_for, n.id
   LIMIT lim
   FOR UPDATE SKIP LOCKED
 LOOP
  PERFORM public.process_ownership_action_notification(t, note_id);
  processed := processed + 1;
 END LOOP;
 RETURN processed;
END $$;
REVOKE ALL ON FUNCTION public.process_due_ownership_action_notifications(uuid, integer) FROM PUBLIC;

-- ---------------------------------------------------------------------------
-- Task status transitions cancel undelivered notifications
-- ---------------------------------------------------------------------------
CREATE FUNCTION public._ownership_action_status_cancel_notifications()
 RETURNS trigger
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 IF NEW.status IS DISTINCT FROM OLD.status THEN
  IF NEW.status = 'cancelled' THEN
   PERFORM public._cancel_ownership_action_notifications(
     NEW.tenant_id, NEW.id, 'task_cancelled', NULL, NULL);
  ELSIF NEW.status = 'completed' THEN
   PERFORM public._cancel_ownership_action_notifications(
     NEW.tenant_id, NEW.id, 'task_completed', NULL, NULL);
  END IF;
 END IF;
 RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION public._ownership_action_status_cancel_notifications() FROM PUBLIC;

CREATE TRIGGER ownership_action_tasks_cancel_notifications
 AFTER UPDATE OF status ON public.ownership_action_tasks
 FOR EACH ROW EXECUTE FUNCTION public._ownership_action_status_cancel_notifications();

-- ---------------------------------------------------------------------------
-- Membership revoke also cancels pending notifications for the subject
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.revoke_tenant_membership(t uuid, target text)
RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
  actor text := nullif(current_setting('app.subject_id', true), '');
  target_role text;
  owner_count integer;
  nbf bigint;
BEGIN
  IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid
     OR actor IS NULL OR target IS NULL
     OR length(target) NOT BETWEEN 1 AND 255 OR btrim(target) = '' OR btrim(target) <> target
     OR target = actor THEN
    RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
  END IF;
  PERFORM pg_advisory_xact_lock(hashtextextended('oydp-membership/' || t::text, 0));
  PERFORM 1 FROM public.tenant_memberships
    WHERE tenant_id = t AND subject_id = actor AND role = 'owner' FOR SHARE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
  END IF;
  SELECT role INTO target_role FROM public.tenant_memberships
    WHERE tenant_id = t AND subject_id = target FOR UPDATE;
  IF target_role IS NULL THEN
    RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
  END IF;
  IF target_role = 'owner' THEN
    SELECT count(*)::integer INTO owner_count FROM public.tenant_memberships
      WHERE tenant_id = t AND role = 'owner';
    IF owner_count <= 1 THEN
      RAISE EXCEPTION 'Cannot revoke the last tenant owner' USING ERRCODE = 'P0001';
    END IF;
  END IF;
  DELETE FROM public.tenant_memberships WHERE tenant_id = t AND subject_id = target;
  PERFORM public._cancel_ownership_action_notifications(t, NULL, 'membership_revoked', target, NULL);
  nbf := public._record_membership_session_invalidation(t, target, actor, 'membership_revoked');
  RETURN nbf;
END $$;
REVOKE ALL ON FUNCTION public.revoke_tenant_membership(uuid, text) FROM PUBLIC;

-- ---------------------------------------------------------------------------
-- Grants
-- ---------------------------------------------------------------------------
DO $$
BEGIN
 IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'oydp_app') THEN
  GRANT SELECT ON TABLE public.notification_channel_preferences TO oydp_app;
  GRANT SELECT ON TABLE public.ownership_action_reminder_rules TO oydp_app;
  GRANT SELECT (
   id, tenant_id, property_id, task_id, rule_id, recipient_subject, channel, event_kind,
   dedupe_key, preview_text, status, scheduled_for, attempt_count, max_attempts,
   last_attempt_at, delivered_at, cancelled_at, cancel_reason, created_at
  ) ON TABLE public.ownership_action_notifications TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.ownership_action_region_supported(text) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.upsert_notification_channel_preference(uuid, text, boolean, smallint, smallint, text) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.enqueue_ownership_action_notifications(uuid, uuid, uuid) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.withdraw_ownership_action_reminder_rule(uuid, uuid) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.process_ownership_action_notification(uuid, uuid) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.retry_failed_ownership_action_notification(uuid, uuid) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.process_due_ownership_action_notifications(uuid, integer) TO oydp_app;
  REVOKE ALL ON FUNCTION public._cancel_ownership_action_notifications(uuid, uuid, text, text, text) FROM oydp_app;
  REVOKE ALL ON FUNCTION public._notification_after_quiet_period(timestamptz, text, smallint, smallint) FROM oydp_app;
  REVOKE ALL ON FUNCTION public._ownership_action_status_cancel_notifications() FROM oydp_app;
  REVOKE ALL ON FUNCTION public.reject_notification_preference_rewrite() FROM oydp_app;
  REVOKE ALL ON FUNCTION public.reject_reminder_rule_rewrite() FROM oydp_app;
  REVOKE ALL ON FUNCTION public.reject_reminder_rule_unsafe_update() FROM oydp_app;
  REVOKE ALL ON FUNCTION public.reject_notification_rewrite() FROM oydp_app;
  REVOKE ALL ON FUNCTION public.reject_notification_unsafe_update() FROM oydp_app;
 END IF;
END $$;
