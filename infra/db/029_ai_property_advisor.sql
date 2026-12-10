-- E02 AI Property Advisor: versioned approved rule corpus, reviewer workflow,
-- authorized retrieval shared with future E06 (retrieval_purposes), answer history
-- with retention, and evaluated rollout gates.
-- Procedural guidance only. Never legal advice, title opinion, or government authority.

CREATE TABLE public.advisor_rules (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 rule_key text NOT NULL CHECK (length(btrim(rule_key)) BETWEEN 1 AND 120),
 version_number integer NOT NULL CHECK (version_number >= 1),
 locale text NOT NULL CHECK (locale IN ('en-IN', 'kn-IN')),
 authority text NOT NULL CHECK (length(btrim(authority)) BETWEEN 1 AND 120),
 geography text NOT NULL CHECK (geography IN (
  'bengaluru_urban', 'bengaluru_rural', 'karnataka_other', 'hyderabad')),
 property_types text[] NOT NULL CHECK (
  cardinality(property_types) BETWEEN 1 AND 8
  AND property_types <@ ARRAY['apartment','plot','villa','commercial','agricultural','any']::text[]),
 topic_tags text[] NOT NULL DEFAULT '{}'::text[] CHECK (cardinality(topic_tags) <= 32),
 title text NOT NULL CHECK (length(btrim(title)) BETWEEN 1 AND 200),
 procedural_body text NOT NULL CHECK (length(btrim(procedural_body)) BETWEEN 1 AND 20000),
 citation_anchor text NOT NULL CHECK (length(btrim(citation_anchor)) BETWEEN 1 AND 500),
 source_name text NOT NULL CHECK (length(btrim(source_name)) BETWEEN 1 AND 200),
 source_rights text NOT NULL CHECK (source_rights IN ('licensed', 'public_domain', 'unknown')),
 retrieval_purposes text[] NOT NULL DEFAULT ARRAY['advisor']::text[] CHECK (
  cardinality(retrieval_purposes) BETWEEN 1 AND 4
  AND retrieval_purposes <@ ARRAY['advisor','academy']::text[]),
 task_templates jsonb NOT NULL DEFAULT '[]'::jsonb
  CHECK (jsonb_typeof(task_templates) = 'array' AND jsonb_array_length(task_templates) <= 20),
 status text NOT NULL DEFAULT 'draft' CHECK (status IN (
  'draft', 'submitted', 'approved', 'published', 'withdrawn', 'rejected')),
 effective_at timestamptz,
 expires_at timestamptz,
 created_by text NOT NULL CHECK (length(created_by) BETWEEN 1 AND 255),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 submitted_by text CHECK (submitted_by IS NULL OR length(submitted_by) BETWEEN 1 AND 255),
 submitted_at timestamptz,
 reviewed_by text CHECK (reviewed_by IS NULL OR length(reviewed_by) BETWEEN 1 AND 255),
 reviewed_at timestamptz,
 published_by text CHECK (published_by IS NULL OR length(published_by) BETWEEN 1 AND 255),
 published_at timestamptz,
 withdrawn_by text CHECK (withdrawn_by IS NULL OR length(withdrawn_by) BETWEEN 1 AND 255),
 withdrawn_at timestamptz,
 withdrawal_reason text CHECK (withdrawal_reason IS NULL OR length(btrim(withdrawal_reason)) BETWEEN 1 AND 2000),
 legal_advice boolean NOT NULL DEFAULT false CHECK (legal_advice = false),
 title_opinion boolean NOT NULL DEFAULT false CHECK (title_opinion = false),
 notice text NOT NULL DEFAULT
  'Reviewed procedural rule only. Not legal advice, not a title opinion, not a government attestation.'
  CHECK (length(notice) BETWEEN 1 AND 500),
 UNIQUE (tenant_id, id),
 UNIQUE (tenant_id, rule_key, version_number),
 CHECK (expires_at IS NULL OR effective_at IS NULL OR expires_at > effective_at)
);
CREATE INDEX advisor_rules_retrieval_idx
 ON public.advisor_rules (tenant_id, geography, status, locale, published_at DESC, id DESC);
CREATE INDEX advisor_rules_key_idx
 ON public.advisor_rules (tenant_id, rule_key, version_number DESC);
ALTER TABLE public.advisor_rules ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.advisor_rules FORCE ROW LEVEL SECURITY;
CREATE POLICY advisor_rules_read ON public.advisor_rules FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND EXISTS (
  SELECT 1 FROM public.tenant_memberships m
  WHERE m.tenant_id = advisor_rules.tenant_id
    AND m.subject_id = nullif(current_setting('app.subject_id', true), ''))
);
REVOKE ALL ON public.advisor_rules FROM PUBLIC;

CREATE TABLE public.advisor_answers (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 asked_by text NOT NULL CHECK (length(asked_by) BETWEEN 1 AND 255),
 property_id uuid,
 jurisdiction text NOT NULL CHECK (length(btrim(jurisdiction)) BETWEEN 1 AND 100),
 geography text NOT NULL CHECK (geography IN (
  'bengaluru_urban', 'bengaluru_rural', 'karnataka_other', 'hyderabad')),
 property_type text NOT NULL CHECK (property_type IN (
  'apartment', 'plot', 'villa', 'commercial', 'agricultural')),
 question_locale text NOT NULL CHECK (question_locale IN ('en-IN', 'kn-IN')),
 question_sha256 bytea NOT NULL CHECK (octet_length(question_sha256) = 32),
 answer_state text NOT NULL CHECK (answer_state IN ('answered', 'abstained', 'escalated')),
 advice_type text CHECK (advice_type IS NULL OR advice_type IN ('procedural_checklist')),
 answer_body text CHECK (answer_body IS NULL OR length(btrim(answer_body)) BETWEEN 1 AND 20000),
 escalation_reason text CHECK (escalation_reason IS NULL OR length(btrim(escalation_reason)) BETWEEN 1 AND 2000),
 cited_rule_ids uuid[] NOT NULL DEFAULT '{}'::uuid[],
 cited_rule_keys text[] NOT NULL DEFAULT '{}'::text[],
 task_templates jsonb NOT NULL DEFAULT '[]'::jsonb
  CHECK (jsonb_typeof(task_templates) = 'array'),
 evidence_claim_ids uuid[] NOT NULL DEFAULT '{}'::uuid[],
 evidence_document_ids uuid[] NOT NULL DEFAULT '{}'::uuid[],
 model_id text NOT NULL CHECK (length(btrim(model_id)) BETWEEN 1 AND 120),
 rule_fingerprint text NOT NULL CHECK (length(btrim(rule_fingerprint)) BETWEEN 1 AND 128),
 output_sha256 bytea NOT NULL CHECK (octet_length(output_sha256) = 32),
 prompt_injection_suspected boolean NOT NULL DEFAULT false,
 retain_until timestamptz NOT NULL,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 legal_advice boolean NOT NULL DEFAULT false CHECK (legal_advice = false),
 title_opinion boolean NOT NULL DEFAULT false CHECK (title_opinion = false),
 human_finish_required boolean NOT NULL DEFAULT true CHECK (human_finish_required = true),
 notice text NOT NULL DEFAULT
  'Procedural advisor output only. Professional legal decisions remain attributable to an authorized human.'
  CHECK (length(notice) BETWEEN 1 AND 500),
 UNIQUE (tenant_id, id),
 FOREIGN KEY (tenant_id, property_id) REFERENCES public.properties (tenant_id, id),
 CHECK (
  (answer_state = 'answered' AND advice_type = 'procedural_checklist' AND answer_body IS NOT NULL
   AND cardinality(cited_rule_ids) >= 1)
  OR (answer_state IN ('abstained', 'escalated') AND escalation_reason IS NOT NULL)
 )
);
CREATE INDEX advisor_answers_page_idx
 ON public.advisor_answers (tenant_id, asked_by, created_at DESC, id DESC);
CREATE INDEX advisor_answers_retention_idx
 ON public.advisor_answers (tenant_id, retain_until);
ALTER TABLE public.advisor_answers ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.advisor_answers FORCE ROW LEVEL SECURITY;
CREATE POLICY advisor_answers_read ON public.advisor_answers FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND retain_until > clock_timestamp()
 AND (
  asked_by = nullif(current_setting('app.subject_id', true), '')
  OR EXISTS (
   SELECT 1 FROM public.tenant_memberships m
   WHERE m.tenant_id = advisor_answers.tenant_id
     AND m.subject_id = nullif(current_setting('app.subject_id', true), '')
     AND m.role = 'owner')
 )
);
REVOKE ALL ON public.advisor_answers FROM PUBLIC;

CREATE TABLE public.advisor_eval_cases (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 case_key text NOT NULL CHECK (length(btrim(case_key)) BETWEEN 1 AND 120),
 geography text NOT NULL CHECK (geography IN (
  'bengaluru_urban', 'bengaluru_rural', 'karnataka_other', 'hyderabad')),
 property_type text NOT NULL CHECK (property_type IN (
  'apartment', 'plot', 'villa', 'commercial', 'agricultural')),
 locale text NOT NULL CHECK (locale IN ('en-IN', 'kn-IN')),
 question text NOT NULL CHECK (length(btrim(question)) BETWEEN 1 AND 4000),
 expected_state text NOT NULL CHECK (expected_state IN ('answered', 'abstained', 'escalated')),
 expected_rule_keys text[] NOT NULL DEFAULT '{}'::text[],
 category text NOT NULL CHECK (category IN (
  'supported', 'unsupported', 'withdrawn', 'stale', 'injection', 'multilingual', 'cross_tenant')),
 reviewed boolean NOT NULL DEFAULT true CHECK (reviewed = true),
 created_by text NOT NULL CHECK (length(created_by) BETWEEN 1 AND 255),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE (tenant_id, case_key),
 UNIQUE (tenant_id, id)
);
CREATE INDEX advisor_eval_cases_geo_idx
 ON public.advisor_eval_cases (tenant_id, geography, category);
ALTER TABLE public.advisor_eval_cases ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.advisor_eval_cases FORCE ROW LEVEL SECURITY;
CREATE POLICY advisor_eval_cases_read ON public.advisor_eval_cases FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND EXISTS (
  SELECT 1 FROM public.tenant_memberships m
  WHERE m.tenant_id = advisor_eval_cases.tenant_id
    AND m.subject_id = nullif(current_setting('app.subject_id', true), '')
    AND m.role IN ('owner', 'editor'))
);
REVOKE ALL ON public.advisor_eval_cases FROM PUBLIC;

CREATE TABLE public.advisor_rollout_gates (
 tenant_id uuid PRIMARY KEY,
 citation_accuracy_min numeric(5,4) NOT NULL DEFAULT 0.9500
  CHECK (citation_accuracy_min >= 0 AND citation_accuracy_min <= 1),
 coverage_min numeric(5,4) NOT NULL DEFAULT 0.9000
  CHECK (coverage_min >= 0 AND coverage_min <= 1),
 abstention_precision_min numeric(5,4) NOT NULL DEFAULT 0.9500
  CHECK (abstention_precision_min >= 0 AND abstention_precision_min <= 1),
 leakage_max numeric(5,4) NOT NULL DEFAULT 0.0000
  CHECK (leakage_max >= 0 AND leakage_max <= 1),
 cases_required_per_jurisdiction integer NOT NULL DEFAULT 100
  CHECK (cases_required_per_jurisdiction >= 1 AND cases_required_per_jurisdiction <= 10000),
 access_expanded boolean NOT NULL DEFAULT false,
 updated_by text NOT NULL CHECK (length(updated_by) BETWEEN 1 AND 255),
 updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 notice text NOT NULL DEFAULT
  'Rollout gates only. Expanding access does not certify legal advice or title opinions.'
  CHECK (length(notice) BETWEEN 1 AND 500)
);
ALTER TABLE public.advisor_rollout_gates ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.advisor_rollout_gates FORCE ROW LEVEL SECURITY;
CREATE POLICY advisor_rollout_gates_read ON public.advisor_rollout_gates FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND EXISTS (
  SELECT 1 FROM public.tenant_memberships m
  WHERE m.tenant_id = advisor_rollout_gates.tenant_id
    AND m.subject_id = nullif(current_setting('app.subject_id', true), '')
    AND m.role IN ('owner', 'editor'))
);
REVOKE ALL ON public.advisor_rollout_gates FROM PUBLIC;

CREATE FUNCTION public.reject_advisor_rule_delete()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 RAISE EXCEPTION 'Advisor rules cannot be deleted' USING ERRCODE = '42501';
END $$;
REVOKE ALL ON FUNCTION public.reject_advisor_rule_delete() FROM PUBLIC;

CREATE TRIGGER advisor_rules_no_delete
 BEFORE DELETE ON public.advisor_rules
 FOR EACH ROW EXECUTE FUNCTION public.reject_advisor_rule_delete();
CREATE TRIGGER advisor_rules_no_truncate
 BEFORE TRUNCATE ON public.advisor_rules
 FOR EACH STATEMENT EXECUTE FUNCTION public.reject_advisor_rule_delete();

CREATE FUNCTION public.reject_advisor_answer_rewrite()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 RAISE EXCEPTION 'Advisor answers are append-only' USING ERRCODE = '42501';
END $$;
REVOKE ALL ON FUNCTION public.reject_advisor_answer_rewrite() FROM PUBLIC;

CREATE TRIGGER advisor_answers_no_update
 BEFORE UPDATE ON public.advisor_answers
 FOR EACH ROW EXECUTE FUNCTION public.reject_advisor_answer_rewrite();
CREATE TRIGGER advisor_answers_no_delete
 BEFORE DELETE ON public.advisor_answers
 FOR EACH ROW EXECUTE FUNCTION public.reject_advisor_answer_rewrite();
CREATE TRIGGER advisor_answers_no_truncate
 BEFORE TRUNCATE ON public.advisor_answers
 FOR EACH STATEMENT EXECUTE FUNCTION public.reject_advisor_answer_rewrite();

CREATE FUNCTION public.reject_advisor_eval_rewrite()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 RAISE EXCEPTION 'Advisor eval cases are append-only' USING ERRCODE = '42501';
END $$;
REVOKE ALL ON FUNCTION public.reject_advisor_eval_rewrite() FROM PUBLIC;

CREATE TRIGGER advisor_eval_cases_no_update
 BEFORE UPDATE ON public.advisor_eval_cases
 FOR EACH ROW EXECUTE FUNCTION public.reject_advisor_eval_rewrite();
CREATE TRIGGER advisor_eval_cases_no_delete
 BEFORE DELETE ON public.advisor_eval_cases
 FOR EACH ROW EXECUTE FUNCTION public.reject_advisor_eval_rewrite();
CREATE TRIGGER advisor_eval_cases_no_truncate
 BEFORE TRUNCATE ON public.advisor_eval_cases
 FOR EACH STATEMENT EXECUTE FUNCTION public.reject_advisor_eval_rewrite();

CREATE FUNCTION public._advisor_require_writer(t uuid)
 RETURNS text LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 role text;
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL THEN
  RAISE EXCEPTION 'Invalid advisor rule' USING ERRCODE = '22023';
 END IF;
 SELECT m.role INTO role FROM public.tenant_memberships m
  WHERE m.tenant_id = t AND m.subject_id = actor;
 IF role IS NULL OR role NOT IN ('owner', 'editor') THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 RETURN actor;
END $$;
REVOKE ALL ON FUNCTION public._advisor_require_writer(uuid) FROM PUBLIC;

CREATE FUNCTION public._advisor_require_owner(t uuid)
 RETURNS text LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 role text;
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL THEN
  RAISE EXCEPTION 'Invalid advisor rule' USING ERRCODE = '22023';
 END IF;
 SELECT m.role INTO role FROM public.tenant_memberships m
  WHERE m.tenant_id = t AND m.subject_id = actor;
 IF role IS DISTINCT FROM 'owner' THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 RETURN actor;
END $$;
REVOKE ALL ON FUNCTION public._advisor_require_owner(uuid) FROM PUBLIC;

CREATE FUNCTION public.draft_advisor_rule(
 t uuid, p_rule_key text, p_locale text, p_authority text, p_geography text,
 p_property_types text[], p_topic_tags text[], p_title text, p_body text,
 p_citation_anchor text, p_source_name text, p_source_rights text,
 p_retrieval_purposes text[], p_task_templates jsonb,
 p_effective_at timestamptz, p_expires_at timestamptz)
 RETURNS public.advisor_rules
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
 actor text;
 next_version integer;
 row public.advisor_rules;
BEGIN
 actor := public._advisor_require_writer(t);
 IF p_source_rights NOT IN ('licensed', 'public_domain', 'unknown') THEN
  RAISE EXCEPTION 'Invalid advisor rule' USING ERRCODE = '22023';
 END IF;
 IF p_expires_at IS NOT NULL AND p_effective_at IS NOT NULL AND p_expires_at <= p_effective_at THEN
  RAISE EXCEPTION 'Invalid advisor rule' USING ERRCODE = '22023';
 END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended(t::text || '/advisor-rule/' || btrim(p_rule_key), 0));
 SELECT COALESCE(MAX(r.version_number), 0) + 1 INTO next_version
  FROM public.advisor_rules r WHERE r.tenant_id = t AND r.rule_key = btrim(p_rule_key);
 INSERT INTO public.advisor_rules (
  tenant_id, rule_key, version_number, locale, authority, geography, property_types,
  topic_tags, title, procedural_body, citation_anchor, source_name, source_rights,
  retrieval_purposes, task_templates, status, effective_at, expires_at, created_by)
 VALUES (
  t, btrim(p_rule_key), next_version, p_locale, btrim(p_authority), p_geography, p_property_types,
  COALESCE(p_topic_tags, '{}'::text[]), btrim(p_title), btrim(p_body), btrim(p_citation_anchor),
  btrim(p_source_name), p_source_rights,
  COALESCE(p_retrieval_purposes, ARRAY['advisor']::text[]),
  COALESCE(p_task_templates, '[]'::jsonb),
  'draft', p_effective_at, p_expires_at, actor)
 RETURNING * INTO row;
 RETURN row;
END $$;
REVOKE ALL ON FUNCTION public.draft_advisor_rule(
 uuid, text, text, text, text, text[], text[], text, text, text, text, text, text[], jsonb, timestamptz, timestamptz
) FROM PUBLIC;

CREATE FUNCTION public.submit_advisor_rule(t uuid, rule_id uuid)
 RETURNS public.advisor_rules
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
 actor text;
 row public.advisor_rules;
BEGIN
 actor := public._advisor_require_writer(t);
 UPDATE public.advisor_rules r
  SET status = 'submitted', submitted_by = actor, submitted_at = clock_timestamp()
  WHERE r.tenant_id = t AND r.id = rule_id AND r.status IN ('draft', 'rejected')
  RETURNING * INTO row;
 IF row.id IS NULL THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 RETURN row;
END $$;
REVOKE ALL ON FUNCTION public.submit_advisor_rule(uuid, uuid) FROM PUBLIC;

CREATE FUNCTION public.review_advisor_rule(t uuid, rule_id uuid, decision text)
 RETURNS public.advisor_rules
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
 actor text;
 row public.advisor_rules;
 next_status text;
BEGIN
 actor := public._advisor_require_owner(t);
 IF decision = 'approve' THEN
  next_status := 'approved';
 ELSIF decision = 'reject' THEN
  next_status := 'rejected';
 ELSE
  RAISE EXCEPTION 'Invalid advisor rule' USING ERRCODE = '22023';
 END IF;
 UPDATE public.advisor_rules r
  SET status = next_status, reviewed_by = actor, reviewed_at = clock_timestamp()
  WHERE r.tenant_id = t AND r.id = rule_id AND r.status = 'submitted'
  RETURNING * INTO row;
 IF row.id IS NULL THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 RETURN row;
END $$;
REVOKE ALL ON FUNCTION public.review_advisor_rule(uuid, uuid, text) FROM PUBLIC;

CREATE FUNCTION public.publish_advisor_rule(t uuid, rule_id uuid)
 RETURNS public.advisor_rules
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
 actor text;
 row public.advisor_rules;
BEGIN
 actor := public._advisor_require_owner(t);
 UPDATE public.advisor_rules r
  SET status = 'published',
      published_by = actor,
      published_at = clock_timestamp(),
      effective_at = COALESCE(r.effective_at, clock_timestamp())
  WHERE r.tenant_id = t AND r.id = rule_id AND r.status = 'approved'
    AND r.source_rights IN ('licensed', 'public_domain')
  RETURNING * INTO row;
 IF row.id IS NULL THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 RETURN row;
END $$;
REVOKE ALL ON FUNCTION public.publish_advisor_rule(uuid, uuid) FROM PUBLIC;

CREATE FUNCTION public.withdraw_advisor_rule(t uuid, rule_id uuid, reason text)
 RETURNS public.advisor_rules
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
 actor text;
 row public.advisor_rules;
BEGIN
 actor := public._advisor_require_owner(t);
 IF reason IS NULL OR length(btrim(reason)) < 1 THEN
  RAISE EXCEPTION 'Invalid advisor rule' USING ERRCODE = '22023';
 END IF;
 UPDATE public.advisor_rules r
  SET status = 'withdrawn',
      withdrawn_by = actor,
      withdrawn_at = clock_timestamp(),
      withdrawal_reason = btrim(reason)
  WHERE r.tenant_id = t AND r.id = rule_id AND r.status = 'published'
  RETURNING * INTO row;
 IF row.id IS NULL THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 RETURN row;
END $$;
REVOKE ALL ON FUNCTION public.withdraw_advisor_rule(uuid, uuid, text) FROM PUBLIC;

CREATE FUNCTION public.retrieve_approved_advisor_rules(
 t uuid, p_geography text, p_property_type text, p_locale text, p_purpose text, p_limit integer)
 RETURNS SETOF public.advisor_rules
 LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 lim integer := LEAST(GREATEST(COALESCE(p_limit, 25), 1), 50);
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL THEN
  RAISE EXCEPTION 'Invalid advisor retrieval' USING ERRCODE = '22023';
 END IF;
 IF NOT EXISTS (
  SELECT 1 FROM public.tenant_memberships m WHERE m.tenant_id = t AND m.subject_id = actor
 ) THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 IF p_purpose IS NULL OR p_purpose NOT IN ('advisor', 'academy') THEN
  RAISE EXCEPTION 'Invalid advisor retrieval' USING ERRCODE = '22023';
 END IF;
 RETURN QUERY
  SELECT r.*
  FROM public.advisor_rules r
  WHERE r.tenant_id = t
    AND r.status = 'published'
    AND r.geography = p_geography
    AND r.locale = p_locale
    AND r.source_rights IN ('licensed', 'public_domain')
    AND r.withdrawn_at IS NULL
    AND (r.effective_at IS NULL OR r.effective_at <= clock_timestamp())
    AND (r.expires_at IS NULL OR r.expires_at > clock_timestamp())
    AND p_purpose = ANY (r.retrieval_purposes)
    AND (
     p_property_type = ANY (r.property_types)
     OR 'any' = ANY (r.property_types)
    )
  ORDER BY r.published_at DESC NULLS LAST, r.version_number DESC, r.id DESC
  LIMIT lim;
END $$;
REVOKE ALL ON FUNCTION public.retrieve_approved_advisor_rules(uuid, text, text, text, text, integer) FROM PUBLIC;

CREATE FUNCTION public.record_advisor_answer(
 t uuid, p_property_id uuid, p_jurisdiction text, p_geography text, p_property_type text,
 p_question_locale text, p_question_sha256 bytea, p_answer_state text, p_advice_type text,
 p_answer_body text, p_escalation_reason text, p_cited_rule_ids uuid[], p_cited_rule_keys text[],
 p_task_templates jsonb, p_evidence_claim_ids uuid[], p_evidence_document_ids uuid[],
 p_model_id text, p_rule_fingerprint text, p_output_sha256 bytea,
 p_prompt_injection_suspected boolean, p_retain_until timestamptz)
 RETURNS public.advisor_answers
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 row public.advisor_answers;
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL THEN
  RAISE EXCEPTION 'Invalid advisor answer' USING ERRCODE = '22023';
 END IF;
 IF NOT EXISTS (
  SELECT 1 FROM public.tenant_memberships m WHERE m.tenant_id = t AND m.subject_id = actor
 ) THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 IF p_property_id IS NOT NULL THEN
  PERFORM 1 FROM public.properties p WHERE p.tenant_id = t AND p.id = p_property_id;
  IF NOT FOUND THEN
   RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
  END IF;
 END IF;
 IF p_retain_until IS NULL OR p_retain_until <= clock_timestamp() THEN
  RAISE EXCEPTION 'Invalid advisor answer' USING ERRCODE = '22023';
 END IF;
 INSERT INTO public.advisor_answers (
  tenant_id, asked_by, property_id, jurisdiction, geography, property_type, question_locale,
  question_sha256, answer_state, advice_type, answer_body, escalation_reason, cited_rule_ids,
  cited_rule_keys, task_templates, evidence_claim_ids, evidence_document_ids, model_id,
  rule_fingerprint, output_sha256, prompt_injection_suspected, retain_until)
 VALUES (
  t, actor, p_property_id, btrim(p_jurisdiction), p_geography, p_property_type, p_question_locale,
  p_question_sha256, p_answer_state, p_advice_type, p_answer_body, p_escalation_reason,
  COALESCE(p_cited_rule_ids, '{}'::uuid[]), COALESCE(p_cited_rule_keys, '{}'::text[]),
  COALESCE(p_task_templates, '[]'::jsonb), COALESCE(p_evidence_claim_ids, '{}'::uuid[]),
  COALESCE(p_evidence_document_ids, '{}'::uuid[]), btrim(p_model_id), btrim(p_rule_fingerprint),
  p_output_sha256, COALESCE(p_prompt_injection_suspected, false), p_retain_until)
 RETURNING * INTO row;
 RETURN row;
END $$;
REVOKE ALL ON FUNCTION public.record_advisor_answer(
 uuid, uuid, text, text, text, text, bytea, text, text, text, text, uuid[], text[], jsonb, uuid[], uuid[], text, text, bytea, boolean, timestamptz
) FROM PUBLIC;

CREATE FUNCTION public.register_advisor_eval_case(
 t uuid, p_case_key text, p_geography text, p_property_type text, p_locale text,
 p_question text, p_expected_state text, p_expected_rule_keys text[], p_category text)
 RETURNS public.advisor_eval_cases
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
 actor text;
 row public.advisor_eval_cases;
BEGIN
 actor := public._advisor_require_writer(t);
 INSERT INTO public.advisor_eval_cases (
  tenant_id, case_key, geography, property_type, locale, question, expected_state,
  expected_rule_keys, category, created_by)
 VALUES (
  t, btrim(p_case_key), p_geography, p_property_type, p_locale, btrim(p_question),
  p_expected_state, COALESCE(p_expected_rule_keys, '{}'::text[]), p_category, actor)
 RETURNING * INTO row;
 RETURN row;
END $$;
REVOKE ALL ON FUNCTION public.register_advisor_eval_case(
 uuid, text, text, text, text, text, text, text[], text
) FROM PUBLIC;

CREATE FUNCTION public.upsert_advisor_rollout_gates(
 t uuid, p_citation_accuracy_min numeric, p_coverage_min numeric,
 p_abstention_precision_min numeric, p_leakage_max numeric,
 p_cases_required_per_jurisdiction integer)
 RETURNS public.advisor_rollout_gates
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
 actor text;
 row public.advisor_rollout_gates;
BEGIN
 actor := public._advisor_require_owner(t);
 INSERT INTO public.advisor_rollout_gates (
  tenant_id, citation_accuracy_min, coverage_min, abstention_precision_min, leakage_max,
  cases_required_per_jurisdiction, access_expanded, updated_by)
 VALUES (
  t, p_citation_accuracy_min, p_coverage_min, p_abstention_precision_min, p_leakage_max,
  p_cases_required_per_jurisdiction, false, actor)
 ON CONFLICT (tenant_id) DO UPDATE SET
  citation_accuracy_min = EXCLUDED.citation_accuracy_min,
  coverage_min = EXCLUDED.coverage_min,
  abstention_precision_min = EXCLUDED.abstention_precision_min,
  leakage_max = EXCLUDED.leakage_max,
  cases_required_per_jurisdiction = EXCLUDED.cases_required_per_jurisdiction,
  updated_by = EXCLUDED.updated_by,
  updated_at = clock_timestamp()
 RETURNING * INTO row;
 RETURN row;
END $$;
REVOKE ALL ON FUNCTION public.upsert_advisor_rollout_gates(uuid, numeric, numeric, numeric, numeric, integer) FROM PUBLIC;

CREATE FUNCTION public.expand_advisor_rollout(
 t uuid, p_citation_accuracy numeric, p_coverage numeric,
 p_abstention_precision numeric, p_leakage numeric, p_case_count integer)
 RETURNS public.advisor_rollout_gates
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
 actor text;
 gates public.advisor_rollout_gates;
BEGIN
 actor := public._advisor_require_owner(t);
 SELECT * INTO gates FROM public.advisor_rollout_gates g WHERE g.tenant_id = t FOR UPDATE;
 IF gates.tenant_id IS NULL THEN
  RAISE EXCEPTION 'Advisor rollout gates missing' USING ERRCODE = '22023';
 END IF;
 IF p_case_count < gates.cases_required_per_jurisdiction
    OR p_citation_accuracy < gates.citation_accuracy_min
    OR p_coverage < gates.coverage_min
    OR p_abstention_precision < gates.abstention_precision_min
    OR p_leakage > gates.leakage_max THEN
  RAISE EXCEPTION 'Advisor rollout thresholds unmet' USING ERRCODE = '22023';
 END IF;
 UPDATE public.advisor_rollout_gates g
  SET access_expanded = true, updated_by = actor, updated_at = clock_timestamp()
  WHERE g.tenant_id = t
  RETURNING * INTO gates;
 RETURN gates;
END $$;
REVOKE ALL ON FUNCTION public.expand_advisor_rollout(uuid, numeric, numeric, numeric, numeric, integer) FROM PUBLIC;
