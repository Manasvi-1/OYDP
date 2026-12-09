-- E06.3 OYDP Real Estate Academy — progress, assessment, and course-completion certificates.
-- Progress is subject-scoped inside a tenant against a curriculum version and locale.
-- Certificates describe course completion only — never accreditation or governmental authority.
-- Synthetic exercises must not read or create properties (enforced in API content layer).
-- Follows 027_transaction_legal_workspace.sql.

CREATE TABLE public.academy_lesson_progress (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 subject_id text NOT NULL CHECK (length(subject_id) BETWEEN 1 AND 255 AND subject_id !~ '[[:cntrl:]]'),
 track_id text NOT NULL CHECK (length(btrim(track_id)) BETWEEN 1 AND 64 AND track_id !~ '[[:cntrl:]]'),
 lesson_id text NOT NULL CHECK (length(btrim(lesson_id)) BETWEEN 1 AND 64 AND lesson_id !~ '[[:cntrl:]]'),
 curriculum_version text NOT NULL CHECK (length(btrim(curriculum_version)) BETWEEN 1 AND 64 AND curriculum_version !~ '[[:cntrl:]]'),
 completed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE (tenant_id, id),
 UNIQUE (tenant_id, subject_id, track_id, lesson_id, curriculum_version)
);
CREATE INDEX academy_lesson_progress_page_idx
 ON public.academy_lesson_progress (tenant_id, subject_id, track_id, completed_at DESC, id DESC);
ALTER TABLE public.academy_lesson_progress ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.academy_lesson_progress FORCE ROW LEVEL SECURITY;
CREATE POLICY academy_lesson_progress_self_read ON public.academy_lesson_progress FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND subject_id = nullif(current_setting('app.subject_id', true), '')
 AND EXISTS (
  SELECT 1 FROM public.tenant_memberships m
  WHERE m.tenant_id = academy_lesson_progress.tenant_id
    AND m.subject_id = academy_lesson_progress.subject_id)
);
REVOKE ALL ON public.academy_lesson_progress FROM PUBLIC;

CREATE TABLE public.academy_exercise_attempts (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 subject_id text NOT NULL CHECK (length(subject_id) BETWEEN 1 AND 255 AND subject_id !~ '[[:cntrl:]]'),
 track_id text NOT NULL CHECK (length(btrim(track_id)) BETWEEN 1 AND 64 AND track_id !~ '[[:cntrl:]]'),
 curriculum_version text NOT NULL CHECK (length(btrim(curriculum_version)) BETWEEN 1 AND 64 AND curriculum_version !~ '[[:cntrl:]]'),
 fixture_id text NOT NULL CHECK (length(btrim(fixture_id)) BETWEEN 1 AND 128 AND fixture_id !~ '[[:cntrl:]]'),
 submitted_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 passed boolean NOT NULL,
 matched_phrase_count integer NOT NULL CHECK (matched_phrase_count >= 0),
 required_phrase_count integer NOT NULL CHECK (required_phrase_count >= 1),
 UNIQUE (tenant_id, id)
);
CREATE INDEX academy_exercise_attempts_page_idx
 ON public.academy_exercise_attempts (tenant_id, subject_id, track_id, submitted_at DESC, id DESC);
ALTER TABLE public.academy_exercise_attempts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.academy_exercise_attempts FORCE ROW LEVEL SECURITY;
CREATE POLICY academy_exercise_attempts_self_read ON public.academy_exercise_attempts FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND subject_id = nullif(current_setting('app.subject_id', true), '')
 AND EXISTS (
  SELECT 1 FROM public.tenant_memberships m
  WHERE m.tenant_id = academy_exercise_attempts.tenant_id
    AND m.subject_id = academy_exercise_attempts.subject_id)
);
REVOKE ALL ON public.academy_exercise_attempts FROM PUBLIC;

CREATE TABLE public.academy_quiz_attempts (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 subject_id text NOT NULL CHECK (length(subject_id) BETWEEN 1 AND 255 AND subject_id !~ '[[:cntrl:]]'),
 track_id text NOT NULL CHECK (length(btrim(track_id)) BETWEEN 1 AND 64 AND track_id !~ '[[:cntrl:]]'),
 curriculum_version text NOT NULL CHECK (length(btrim(curriculum_version)) BETWEEN 1 AND 64 AND curriculum_version !~ '[[:cntrl:]]'),
 submitted_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 score integer NOT NULL CHECK (score >= 0),
 pass_mark integer NOT NULL CHECK (pass_mark >= 1),
 passed boolean NOT NULL,
 choice_ids text[] NOT NULL CHECK (cardinality(choice_ids) >= 1),
 CHECK (passed = (score >= pass_mark)),
 UNIQUE (tenant_id, id)
);
CREATE INDEX academy_quiz_attempts_page_idx
 ON public.academy_quiz_attempts (tenant_id, subject_id, track_id, submitted_at DESC, id DESC);
ALTER TABLE public.academy_quiz_attempts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.academy_quiz_attempts FORCE ROW LEVEL SECURITY;
CREATE POLICY academy_quiz_attempts_self_read ON public.academy_quiz_attempts FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND subject_id = nullif(current_setting('app.subject_id', true), '')
 AND EXISTS (
  SELECT 1 FROM public.tenant_memberships m
  WHERE m.tenant_id = academy_quiz_attempts.tenant_id
    AND m.subject_id = academy_quiz_attempts.subject_id)
);
REVOKE ALL ON public.academy_quiz_attempts FROM PUBLIC;

CREATE TABLE public.academy_completions (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 subject_id text NOT NULL CHECK (length(subject_id) BETWEEN 1 AND 255 AND subject_id !~ '[[:cntrl:]]'),
 track_id text NOT NULL CHECK (length(btrim(track_id)) BETWEEN 1 AND 64 AND track_id !~ '[[:cntrl:]]'),
 curriculum_version text NOT NULL CHECK (length(btrim(curriculum_version)) BETWEEN 1 AND 64 AND curriculum_version !~ '[[:cntrl:]]'),
 quiz_attempt_id uuid NOT NULL,
 completed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 accredited boolean NOT NULL DEFAULT false CHECK (accredited = false),
 notice text NOT NULL DEFAULT
  'OYDP Academy completion record. Not a government, university, or professional licence.'
  CHECK (notice = 'OYDP Academy completion record. Not a government, university, or professional licence.'),
 UNIQUE (tenant_id, id),
 UNIQUE (tenant_id, subject_id, track_id, curriculum_version),
 UNIQUE (tenant_id, quiz_attempt_id),
 FOREIGN KEY (tenant_id, quiz_attempt_id) REFERENCES public.academy_quiz_attempts (tenant_id, id)
);
CREATE INDEX academy_completions_page_idx
 ON public.academy_completions (tenant_id, subject_id, track_id, completed_at DESC, id DESC);
ALTER TABLE public.academy_completions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.academy_completions FORCE ROW LEVEL SECURITY;
CREATE POLICY academy_completions_self_read ON public.academy_completions FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND subject_id = nullif(current_setting('app.subject_id', true), '')
 AND EXISTS (
  SELECT 1 FROM public.tenant_memberships m
  WHERE m.tenant_id = academy_completions.tenant_id
    AND m.subject_id = academy_completions.subject_id)
);
REVOKE ALL ON public.academy_completions FROM PUBLIC;

CREATE FUNCTION public.reject_academy_rewrite()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 RAISE EXCEPTION 'Academy progress records are append-only' USING ERRCODE = '42501';
END $$;
REVOKE ALL ON FUNCTION public.reject_academy_rewrite() FROM PUBLIC;

CREATE TRIGGER academy_lesson_progress_no_update
 BEFORE UPDATE ON public.academy_lesson_progress
 FOR EACH ROW EXECUTE FUNCTION public.reject_academy_rewrite();
CREATE TRIGGER academy_lesson_progress_no_delete
 BEFORE DELETE ON public.academy_lesson_progress
 FOR EACH ROW EXECUTE FUNCTION public.reject_academy_rewrite();
CREATE TRIGGER academy_lesson_progress_no_truncate
 BEFORE TRUNCATE ON public.academy_lesson_progress
 FOR EACH STATEMENT EXECUTE FUNCTION public.reject_academy_rewrite();

CREATE TRIGGER academy_exercise_attempts_no_update
 BEFORE UPDATE ON public.academy_exercise_attempts
 FOR EACH ROW EXECUTE FUNCTION public.reject_academy_rewrite();
CREATE TRIGGER academy_exercise_attempts_no_delete
 BEFORE DELETE ON public.academy_exercise_attempts
 FOR EACH ROW EXECUTE FUNCTION public.reject_academy_rewrite();
CREATE TRIGGER academy_exercise_attempts_no_truncate
 BEFORE TRUNCATE ON public.academy_exercise_attempts
 FOR EACH STATEMENT EXECUTE FUNCTION public.reject_academy_rewrite();

CREATE TRIGGER academy_quiz_attempts_no_update
 BEFORE UPDATE ON public.academy_quiz_attempts
 FOR EACH ROW EXECUTE FUNCTION public.reject_academy_rewrite();
CREATE TRIGGER academy_quiz_attempts_no_delete
 BEFORE DELETE ON public.academy_quiz_attempts
 FOR EACH ROW EXECUTE FUNCTION public.reject_academy_rewrite();
CREATE TRIGGER academy_quiz_attempts_no_truncate
 BEFORE TRUNCATE ON public.academy_quiz_attempts
 FOR EACH STATEMENT EXECUTE FUNCTION public.reject_academy_rewrite();

CREATE TRIGGER academy_completions_no_update
 BEFORE UPDATE ON public.academy_completions
 FOR EACH ROW EXECUTE FUNCTION public.reject_academy_rewrite();
CREATE TRIGGER academy_completions_no_delete
 BEFORE DELETE ON public.academy_completions
 FOR EACH ROW EXECUTE FUNCTION public.reject_academy_rewrite();
CREATE TRIGGER academy_completions_no_truncate
 BEFORE TRUNCATE ON public.academy_completions
 FOR EACH STATEMENT EXECUTE FUNCTION public.reject_academy_rewrite();

CREATE FUNCTION public.complete_academy_lesson(
  t uuid, p_track_id text, p_lesson_id text, p_curriculum_version text)
 RETURNS TABLE (
  id uuid, tenant_id uuid, subject_id text, track_id text, lesson_id text,
  curriculum_version text, completed_at timestamptz)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 new_id uuid;
BEGIN
 p_track_id := btrim(p_track_id);
 p_lesson_id := btrim(p_lesson_id);
 p_curriculum_version := btrim(p_curriculum_version);
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR p_track_id IS NULL OR length(p_track_id) NOT BETWEEN 1 AND 64 OR p_track_id ~ '[[:cntrl:]]'
  OR p_lesson_id IS NULL OR length(p_lesson_id) NOT BETWEEN 1 AND 64 OR p_lesson_id ~ '[[:cntrl:]]'
  OR p_curriculum_version IS NULL OR length(p_curriculum_version) NOT BETWEEN 1 AND 64
  OR p_curriculum_version ~ '[[:cntrl:]]' THEN
  RAISE EXCEPTION 'Invalid academy lesson' USING ERRCODE = '22023';
 END IF;
 PERFORM 1 FROM public.tenant_memberships
  WHERE tenant_id = t AND subject_id = actor FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;

 INSERT INTO public.academy_lesson_progress (
  tenant_id, subject_id, track_id, lesson_id, curriculum_version)
 VALUES (t, actor, p_track_id, p_lesson_id, p_curriculum_version)
 ON CONFLICT (tenant_id, subject_id, track_id, lesson_id, curriculum_version) DO NOTHING;

 SELECT p.id INTO new_id FROM public.academy_lesson_progress p
  WHERE p.tenant_id = t AND p.subject_id = actor AND p.track_id = p_track_id
    AND p.lesson_id = p_lesson_id AND p.curriculum_version = p_curriculum_version;
 IF new_id IS NULL THEN
  RAISE EXCEPTION 'Invalid academy lesson' USING ERRCODE = '22023';
 END IF;

 RETURN QUERY SELECT p.id, p.tenant_id, p.subject_id, p.track_id, p.lesson_id,
  p.curriculum_version, p.completed_at
  FROM public.academy_lesson_progress p WHERE p.id = new_id;
END $$;
REVOKE ALL ON FUNCTION public.complete_academy_lesson(uuid, text, text, text) FROM PUBLIC;

CREATE FUNCTION public.record_academy_exercise_attempt(
  t uuid, p_track_id text, p_curriculum_version text, p_fixture_id text,
  p_passed boolean, p_matched integer, p_required integer)
 RETURNS TABLE (
  id uuid, tenant_id uuid, subject_id text, track_id text, curriculum_version text,
  fixture_id text, submitted_at timestamptz, passed boolean,
  matched_phrase_count integer, required_phrase_count integer)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 new_id uuid;
BEGIN
 p_track_id := btrim(p_track_id);
 p_curriculum_version := btrim(p_curriculum_version);
 p_fixture_id := btrim(p_fixture_id);
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR p_track_id IS NULL OR length(p_track_id) NOT BETWEEN 1 AND 64 OR p_track_id ~ '[[:cntrl:]]'
  OR p_curriculum_version IS NULL OR length(p_curriculum_version) NOT BETWEEN 1 AND 64
  OR p_curriculum_version ~ '[[:cntrl:]]'
  OR p_fixture_id IS NULL OR length(p_fixture_id) NOT BETWEEN 1 AND 128 OR p_fixture_id ~ '[[:cntrl:]]'
  OR p_passed IS NULL OR p_matched IS NULL OR p_matched < 0
  OR p_required IS NULL OR p_required < 1 THEN
  RAISE EXCEPTION 'Invalid academy exercise' USING ERRCODE = '22023';
 END IF;
 PERFORM 1 FROM public.tenant_memberships
  WHERE tenant_id = t AND subject_id = actor FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;

 INSERT INTO public.academy_exercise_attempts (
  tenant_id, subject_id, track_id, curriculum_version, fixture_id,
  passed, matched_phrase_count, required_phrase_count)
 VALUES (t, actor, p_track_id, p_curriculum_version, p_fixture_id,
  p_passed, p_matched, p_required)
 RETURNING public.academy_exercise_attempts.id INTO new_id;

 RETURN QUERY SELECT a.id, a.tenant_id, a.subject_id, a.track_id, a.curriculum_version,
  a.fixture_id, a.submitted_at, a.passed, a.matched_phrase_count, a.required_phrase_count
  FROM public.academy_exercise_attempts a WHERE a.id = new_id;
END $$;
REVOKE ALL ON FUNCTION public.record_academy_exercise_attempt(uuid, text, text, text, boolean, integer, integer) FROM PUBLIC;

CREATE FUNCTION public.record_academy_quiz_attempt(
  t uuid, p_track_id text, p_curriculum_version text,
  p_score integer, p_pass_mark integer, p_choice_ids text[], p_max_attempts integer)
 RETURNS TABLE (
  id uuid, tenant_id uuid, subject_id text, track_id text, curriculum_version text,
  submitted_at timestamptz, score integer, pass_mark integer, passed boolean, choice_ids text[])
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 new_id uuid;
 computed_passed boolean;
 prior_count integer;
BEGIN
 p_track_id := btrim(p_track_id);
 p_curriculum_version := btrim(p_curriculum_version);
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR p_track_id IS NULL OR length(p_track_id) NOT BETWEEN 1 AND 64 OR p_track_id ~ '[[:cntrl:]]'
  OR p_curriculum_version IS NULL OR length(p_curriculum_version) NOT BETWEEN 1 AND 64
  OR p_curriculum_version ~ '[[:cntrl:]]'
  OR p_score IS NULL OR p_score < 0 OR p_pass_mark IS NULL OR p_pass_mark < 1
  OR p_choice_ids IS NULL OR cardinality(p_choice_ids) < 1
  OR p_max_attempts IS NULL OR p_max_attempts < 1 THEN
  RAISE EXCEPTION 'Invalid academy quiz' USING ERRCODE = '22023';
 END IF;
 PERFORM 1 FROM public.tenant_memberships
  WHERE tenant_id = t AND subject_id = actor FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;

 -- Serialize the count and insert for this learner and curriculum.
 PERFORM pg_advisory_xact_lock(hashtextextended(
  jsonb_build_array('academy_quiz', t, actor, p_track_id, p_curriculum_version)::text, 0));
 SELECT count(*)::integer INTO prior_count
  FROM public.academy_quiz_attempts a
  WHERE a.tenant_id = t AND a.subject_id = actor AND a.track_id = p_track_id
    AND a.curriculum_version = p_curriculum_version;
 IF prior_count >= p_max_attempts THEN
  RAISE EXCEPTION 'Academy quiz attempts exhausted' USING ERRCODE = 'P0001';
 END IF;

 computed_passed := p_score >= p_pass_mark;

 INSERT INTO public.academy_quiz_attempts (
  tenant_id, subject_id, track_id, curriculum_version, score, pass_mark, passed, choice_ids)
 VALUES (t, actor, p_track_id, p_curriculum_version, p_score, p_pass_mark, computed_passed, p_choice_ids)
 RETURNING public.academy_quiz_attempts.id INTO new_id;

 RETURN QUERY SELECT a.id, a.tenant_id, a.subject_id, a.track_id, a.curriculum_version,
  a.submitted_at, a.score, a.pass_mark, a.passed, a.choice_ids
  FROM public.academy_quiz_attempts a WHERE a.id = new_id;
END $$;
REVOKE ALL ON FUNCTION public.record_academy_quiz_attempt(uuid, text, text, integer, integer, text[], integer) FROM PUBLIC;

CREATE FUNCTION public.issue_academy_completion(
  t uuid, p_track_id text, p_curriculum_version text, p_required_lessons text[], p_pass_mark integer)
 RETURNS TABLE (
  id uuid, tenant_id uuid, subject_id text, track_id text, curriculum_version text,
  quiz_attempt_id uuid, completed_at timestamptz, accredited boolean, notice text)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 new_id uuid;
 attempt_id uuid;
 completed_count integer;
 required_count integer;
 exercise_ok boolean;
BEGIN
 p_track_id := btrim(p_track_id);
 p_curriculum_version := btrim(p_curriculum_version);
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR p_track_id IS NULL OR length(p_track_id) NOT BETWEEN 1 AND 64 OR p_track_id ~ '[[:cntrl:]]'
  OR p_curriculum_version IS NULL OR length(p_curriculum_version) NOT BETWEEN 1 AND 64
  OR p_curriculum_version ~ '[[:cntrl:]]'
  OR p_required_lessons IS NULL OR cardinality(p_required_lessons) < 1
  OR p_pass_mark IS NULL OR p_pass_mark < 1 THEN
  RAISE EXCEPTION 'Invalid academy completion' USING ERRCODE = '22023';
 END IF;
 PERFORM 1 FROM public.tenant_memberships
  WHERE tenant_id = t AND subject_id = actor FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;

 required_count := cardinality(p_required_lessons);
 SELECT count(*)::integer INTO completed_count
  FROM public.academy_lesson_progress p
  WHERE p.tenant_id = t AND p.subject_id = actor AND p.track_id = p_track_id
    AND p.curriculum_version = p_curriculum_version
    AND p.lesson_id = ANY (p_required_lessons);
 IF completed_count IS DISTINCT FROM required_count THEN
  RAISE EXCEPTION 'Academy track incomplete' USING ERRCODE = 'P0001';
 END IF;

 SELECT EXISTS (
  SELECT 1 FROM public.academy_exercise_attempts e
  WHERE e.tenant_id = t AND e.subject_id = actor AND e.track_id = p_track_id
    AND e.curriculum_version = p_curriculum_version
    AND e.passed IS TRUE
 ) INTO exercise_ok;
 IF NOT exercise_ok THEN
  RAISE EXCEPTION 'Academy track incomplete' USING ERRCODE = 'P0001';
 END IF;

 SELECT a.id INTO attempt_id
  FROM public.academy_quiz_attempts a
  WHERE a.tenant_id = t AND a.subject_id = actor AND a.track_id = p_track_id
    AND a.curriculum_version = p_curriculum_version
    AND a.passed IS TRUE
    AND a.pass_mark = p_pass_mark
  ORDER BY a.submitted_at DESC, a.id DESC
  LIMIT 1;
 IF attempt_id IS NULL THEN
  RAISE EXCEPTION 'Academy track incomplete' USING ERRCODE = 'P0001';
 END IF;

 IF EXISTS (
  SELECT 1 FROM public.academy_completions c
  WHERE c.tenant_id = t AND c.subject_id = actor AND c.track_id = p_track_id
    AND c.curriculum_version = p_curriculum_version) THEN
  RAISE EXCEPTION 'Academy completion already issued' USING ERRCODE = 'P0001';
 END IF;

 INSERT INTO public.academy_completions (
  tenant_id, subject_id, track_id, curriculum_version, quiz_attempt_id)
 VALUES (t, actor, p_track_id, p_curriculum_version, attempt_id)
 RETURNING public.academy_completions.id INTO new_id;

 RETURN QUERY SELECT c.id, c.tenant_id, c.subject_id, c.track_id, c.curriculum_version,
  c.quiz_attempt_id, c.completed_at, false, c.notice
  FROM public.academy_completions c WHERE c.id = new_id;
END $$;
REVOKE ALL ON FUNCTION public.issue_academy_completion(uuid, text, text, text[], integer) FROM PUBLIC;

-- ---------------------------------------------------------------------------
-- Course-completion certificates (E06.3)
-- ---------------------------------------------------------------------------
CREATE TABLE public.academy_certificates (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 subject_id text NOT NULL CHECK (length(subject_id) BETWEEN 1 AND 255 AND subject_id !~ '[[:cntrl:]]'),
 track_id text NOT NULL CHECK (length(btrim(track_id)) BETWEEN 1 AND 64 AND track_id !~ '[[:cntrl:]]'),
 curriculum_version text NOT NULL CHECK (length(btrim(curriculum_version)) BETWEEN 1 AND 64 AND curriculum_version !~ '[[:cntrl:]]'),
 locale text NOT NULL CHECK (locale ~ '^[a-z]{2}-[A-Z]{2}$'),
 completion_id uuid NOT NULL,
 certificate_code text NOT NULL CHECK (length(certificate_code) BETWEEN 32 AND 64 AND certificate_code !~ '[[:cntrl:]]'),
 integrity_mac bytea NOT NULL CHECK (octet_length(integrity_mac) = 32),
 status text NOT NULL DEFAULT 'active' CHECK (status IN ('active','superseded','revoked')),
 issued_at timestamptz NOT NULL,
 superseded_at timestamptz,
 superseded_by uuid,
 reissue_reason text CHECK (reissue_reason IS NULL OR length(btrim(reissue_reason)) BETWEEN 1 AND 500),
 accreditation_claimed boolean NOT NULL DEFAULT false CHECK (accreditation_claimed = false),
 professional_license_implied boolean NOT NULL DEFAULT false CHECK (professional_license_implied = false),
 notice text NOT NULL DEFAULT
  'OYDP course-completion certificate only. Not professional accreditation, governmental authority, or a license.'
  CHECK (notice = 'OYDP course-completion certificate only. Not professional accreditation, governmental authority, or a license.'),
 UNIQUE (tenant_id, id),
 UNIQUE (certificate_code),
 UNIQUE (tenant_id, completion_id, id),
 FOREIGN KEY (tenant_id, completion_id) REFERENCES public.academy_completions (tenant_id, id),
 CHECK (
  (status = 'active' AND superseded_at IS NULL AND superseded_by IS NULL AND reissue_reason IS NULL)
  OR (status = 'superseded' AND superseded_at IS NOT NULL AND superseded_by IS NOT NULL AND reissue_reason IS NOT NULL)
  OR (status = 'revoked' AND superseded_at IS NOT NULL)
 )
);
CREATE UNIQUE INDEX academy_certificates_one_active_idx
 ON public.academy_certificates (tenant_id, completion_id) WHERE status = 'active';
CREATE INDEX academy_certificates_subject_idx
 ON public.academy_certificates (tenant_id, subject_id, issued_at DESC, id DESC);
ALTER TABLE public.academy_certificates ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.academy_certificates FORCE ROW LEVEL SECURITY;
CREATE POLICY academy_certificates_self_read ON public.academy_certificates FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND subject_id = nullif(current_setting('app.subject_id', true), '')
 AND EXISTS (
  SELECT 1 FROM public.tenant_memberships m
  WHERE m.tenant_id = academy_certificates.tenant_id
    AND m.subject_id = academy_certificates.subject_id)
);
REVOKE ALL ON public.academy_certificates FROM PUBLIC;

CREATE FUNCTION public.reject_academy_certificate_unsafe_update()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 IF NEW.id IS DISTINCT FROM OLD.id
    OR NEW.tenant_id IS DISTINCT FROM OLD.tenant_id
    OR NEW.subject_id IS DISTINCT FROM OLD.subject_id
    OR NEW.track_id IS DISTINCT FROM OLD.track_id
    OR NEW.curriculum_version IS DISTINCT FROM OLD.curriculum_version
    OR NEW.locale IS DISTINCT FROM OLD.locale
    OR NEW.completion_id IS DISTINCT FROM OLD.completion_id
    OR NEW.certificate_code IS DISTINCT FROM OLD.certificate_code
    OR NEW.integrity_mac IS DISTINCT FROM OLD.integrity_mac
    OR NEW.issued_at IS DISTINCT FROM OLD.issued_at
    OR NEW.accreditation_claimed IS DISTINCT FROM OLD.accreditation_claimed
    OR NEW.professional_license_implied IS DISTINCT FROM OLD.professional_license_implied
    OR NEW.notice IS DISTINCT FROM OLD.notice THEN
  RAISE EXCEPTION 'Academy certificates are transition-only' USING ERRCODE = '42501';
 END IF;
 IF NOT (
      (OLD.status = 'active' AND NEW.status = 'superseded')
   OR (OLD.status = 'active' AND NEW.status = 'revoked')
 ) THEN
  RAISE EXCEPTION 'Academy certificates are transition-only' USING ERRCODE = '42501';
 END IF;
 RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION public.reject_academy_certificate_unsafe_update() FROM PUBLIC;

CREATE TRIGGER academy_certificates_safe_update
 BEFORE UPDATE ON public.academy_certificates
 FOR EACH ROW EXECUTE FUNCTION public.reject_academy_certificate_unsafe_update();
CREATE TRIGGER academy_certificates_no_delete
 BEFORE DELETE ON public.academy_certificates
 FOR EACH ROW EXECUTE FUNCTION public.reject_academy_rewrite();
CREATE TRIGGER academy_certificates_no_truncate
 BEFORE TRUNCATE ON public.academy_certificates
 FOR EACH STATEMENT EXECUTE FUNCTION public.reject_academy_rewrite();

CREATE FUNCTION public.issue_academy_certificate(
  t uuid, p_track_id text, p_curriculum_version text, p_locale text,
  p_code text, p_mac bytea, p_issued timestamptz)
 RETURNS TABLE (
  id uuid, tenant_id uuid, subject_id text, track_id text, curriculum_version text,
  locale text, completion_id uuid, certificate_code text, status text, issued_at timestamptz,
  accreditation_claimed boolean, professional_license_implied boolean, notice text)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 completion uuid;
 new_id uuid;
 notice_text text := 'OYDP course-completion certificate only. Not professional accreditation, governmental authority, or a license.';
BEGIN
 p_track_id := btrim(p_track_id);
 p_curriculum_version := btrim(p_curriculum_version);
 p_locale := btrim(p_locale);
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR p_track_id IS NULL OR length(p_track_id) NOT BETWEEN 1 AND 64 OR p_track_id ~ '[[:cntrl:]]'
  OR p_curriculum_version IS NULL OR length(p_curriculum_version) NOT BETWEEN 1 AND 64
  OR p_curriculum_version ~ '[[:cntrl:]]'
  OR p_locale IS NULL OR p_locale !~ '^[a-z]{2}-[A-Z]{2}$'
  OR p_code IS NULL OR length(p_code) NOT BETWEEN 32 AND 64 OR p_code ~ '[[:cntrl:]]'
  OR p_mac IS NULL OR octet_length(p_mac) <> 32 OR p_issued IS NULL THEN
  RAISE EXCEPTION 'Invalid academy certificate' USING ERRCODE = '22023';
 END IF;
 PERFORM 1 FROM public.tenant_memberships
  WHERE tenant_id = t AND subject_id = actor FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 SELECT c.id INTO completion FROM public.academy_completions c
  WHERE c.tenant_id = t AND c.subject_id = actor AND c.track_id = p_track_id
    AND c.curriculum_version = p_curriculum_version
  FOR UPDATE;
 IF completion IS NULL THEN
  RAISE EXCEPTION 'Academy prerequisites incomplete' USING ERRCODE = 'P0001';
 END IF;
 IF EXISTS (
  SELECT 1 FROM public.academy_certificates x
  WHERE x.tenant_id = t AND x.completion_id = completion AND x.status = 'active'
 ) THEN
  RAISE EXCEPTION 'Academy certificate already active' USING ERRCODE = 'P0001';
 END IF;
 INSERT INTO public.academy_certificates (
  tenant_id, subject_id, track_id, curriculum_version, locale, completion_id,
  certificate_code, integrity_mac, issued_at, notice)
 VALUES (
  t, actor, p_track_id, p_curriculum_version, p_locale, completion,
  p_code, p_mac, p_issued, notice_text)
 RETURNING public.academy_certificates.id INTO new_id;
 RETURN QUERY SELECT c.id, c.tenant_id, c.subject_id, c.track_id, c.curriculum_version,
  c.locale, c.completion_id, c.certificate_code, c.status, c.issued_at,
  false, false, c.notice
  FROM public.academy_certificates c WHERE c.id = new_id;
END $$;
REVOKE ALL ON FUNCTION public.issue_academy_certificate(uuid, text, text, text, text, bytea, timestamptz) FROM PUBLIC;

CREATE FUNCTION public.reissue_academy_certificate(
  t uuid, p_certificate_id uuid, p_code text, p_mac bytea, p_reason text, p_issued timestamptz)
 RETURNS TABLE (
  id uuid, tenant_id uuid, subject_id text, track_id text, curriculum_version text,
  locale text, completion_id uuid, certificate_code text, status text, issued_at timestamptz,
  accreditation_claimed boolean, professional_license_implied boolean, notice text)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 old public.academy_certificates%ROWTYPE;
 new_id uuid := gen_random_uuid();
 notice_text text := 'OYDP course-completion certificate only. Not professional accreditation, governmental authority, or a license.';
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL
  OR p_certificate_id IS NULL
  OR p_code IS NULL OR length(p_code) NOT BETWEEN 32 AND 64 OR p_code ~ '[[:cntrl:]]'
  OR p_mac IS NULL OR octet_length(p_mac) <> 32 OR p_issued IS NULL
  OR p_reason IS NULL OR length(btrim(p_reason)) < 1 OR length(p_reason) > 500 THEN
  RAISE EXCEPTION 'Invalid academy certificate' USING ERRCODE = '22023';
 END IF;
 PERFORM 1 FROM public.tenant_memberships
  WHERE tenant_id = t AND subject_id = actor FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 -- Acquire the same completion lock as initial issuance before reading active status.
 PERFORM 1 FROM public.academy_completions completion
  JOIN public.academy_certificates certificate
    ON certificate.tenant_id = completion.tenant_id AND certificate.completion_id = completion.id
  WHERE certificate.tenant_id = t AND certificate.id = p_certificate_id
    AND certificate.subject_id = actor
  FOR UPDATE OF completion;
 SELECT * INTO old FROM public.academy_certificates c
  WHERE c.tenant_id = t AND c.id = p_certificate_id AND c.status = 'active';
 IF NOT FOUND OR old.subject_id IS DISTINCT FROM actor THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 UPDATE public.academy_certificates
  SET status = 'superseded', superseded_at = clock_timestamp(),
      superseded_by = new_id, reissue_reason = btrim(p_reason)
  WHERE tenant_id = t AND id = p_certificate_id AND status = 'active';
 INSERT INTO public.academy_certificates (
  id, tenant_id, subject_id, track_id, curriculum_version, locale, completion_id,
  certificate_code, integrity_mac, issued_at, notice)
 VALUES (
  new_id, t, actor, old.track_id, old.curriculum_version, old.locale, old.completion_id,
  p_code, p_mac, p_issued, notice_text);
 RETURN QUERY SELECT c.id, c.tenant_id, c.subject_id, c.track_id, c.curriculum_version,
  c.locale, c.completion_id, c.certificate_code, c.status, c.issued_at,
  false, false, c.notice
  FROM public.academy_certificates c WHERE c.id = new_id;
END $$;
REVOKE ALL ON FUNCTION public.reissue_academy_certificate(uuid, uuid, text, bytea, text, timestamptz) FROM PUBLIC;

CREATE FUNCTION public.verify_academy_certificate(p_code text)
 RETURNS TABLE (
  certificate_code text, track_id text, curriculum_version text, locale text,
  status text, issued_at timestamptz, integrity_mac bytea, subject_id text,
  accreditation_claimed boolean, professional_license_implied boolean, notice text)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
 matched integer := 0;
BEGIN
 IF p_code IS NULL OR length(p_code) NOT BETWEEN 32 AND 64 OR p_code ~ '[[:cntrl:]]' THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 SELECT count(*)::integer INTO matched FROM public.academy_certificates c WHERE c.certificate_code = p_code;
 IF matched <> 1 THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 RETURN QUERY
  SELECT c.certificate_code, c.track_id, c.curriculum_version, c.locale,
         c.status, c.issued_at, c.integrity_mac, c.subject_id,
         c.accreditation_claimed, c.professional_license_implied, c.notice
    FROM public.academy_certificates c
   WHERE c.certificate_code = p_code;
END $$;
REVOKE ALL ON FUNCTION public.verify_academy_certificate(text) FROM PUBLIC;

DO $$
BEGIN
 IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'oydp_app') THEN
  REVOKE ALL ON TABLE public.academy_lesson_progress FROM oydp_app;
  REVOKE ALL ON TABLE public.academy_exercise_attempts FROM oydp_app;
  REVOKE ALL ON TABLE public.academy_quiz_attempts FROM oydp_app;
  REVOKE ALL ON TABLE public.academy_completions FROM oydp_app;
  REVOKE ALL ON TABLE public.academy_certificates FROM oydp_app;
  GRANT SELECT ON TABLE public.academy_lesson_progress TO oydp_app;
  GRANT SELECT ON TABLE public.academy_exercise_attempts TO oydp_app;
  GRANT SELECT ON TABLE public.academy_quiz_attempts TO oydp_app;
  GRANT SELECT ON TABLE public.academy_completions TO oydp_app;
  GRANT SELECT ON TABLE public.academy_certificates TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.complete_academy_lesson(uuid, text, text, text) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.record_academy_exercise_attempt(uuid, text, text, text, boolean, integer, integer) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.record_academy_quiz_attempt(uuid, text, text, integer, integer, text[], integer) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.issue_academy_completion(uuid, text, text, text[], integer) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.issue_academy_certificate(uuid, text, text, text, text, bytea, timestamptz) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.reissue_academy_certificate(uuid, uuid, text, bytea, text, timestamptz) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.verify_academy_certificate(text) TO oydp_app;
  REVOKE ALL ON FUNCTION public.reject_academy_rewrite() FROM oydp_app;
  REVOKE ALL ON FUNCTION public.reject_academy_certificate_unsafe_update() FROM oydp_app;
 END IF;
END $$;
