-- E06.1 OYDP Real Estate Academy: five introductory tracks.
-- Source-based versioned lessons, reviewer + locale, release/withdrawal workflow,
-- synthetic deal exercises, accessible presentation metadata.
-- NOT accredited education. NOT a professional license. NOT governmental affiliation.
-- Follows 027_transaction_legal_workspace.sql.

CREATE TABLE public.academy_tracks (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 slug text NOT NULL CHECK (slug IN ('buyer','seller','owner','developer','investor')),
 audience text NOT NULL CHECK (audience IN ('buyer','seller','owner','developer','investor')),
 title text NOT NULL CHECK (length(btrim(title)) BETWEEN 1 AND 200),
 summary text NOT NULL CHECK (length(btrim(summary)) BETWEEN 1 AND 1000),
 learning_outcomes text[] NOT NULL CHECK (cardinality(learning_outcomes) BETWEEN 1 AND 12),
 locale text NOT NULL DEFAULT 'en-IN' CHECK (locale ~ '^[a-z]{2}-[A-Z]{2}$'),
 version_number integer NOT NULL CHECK (version_number >= 1),
 status text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','in_review','released','withdrawn')),
 reviewer_subject text CHECK (reviewer_subject IS NULL OR length(reviewer_subject) BETWEEN 1 AND 255),
 reviewed_at timestamptz,
 released_at timestamptz,
 withdrawn_at timestamptz,
 withdrawal_reason text CHECK (withdrawal_reason IS NULL OR length(btrim(withdrawal_reason)) BETWEEN 1 AND 500),
 created_by text NOT NULL CHECK (length(created_by) BETWEEN 1 AND 255),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 accessibility_label text NOT NULL CHECK (length(btrim(accessibility_label)) BETWEEN 1 AND 300),
 accreditation_claimed boolean NOT NULL DEFAULT false CHECK (accreditation_claimed = false),
 professional_license_implied boolean NOT NULL DEFAULT false CHECK (professional_license_implied = false),
 governmental_affiliation_claimed boolean NOT NULL DEFAULT false CHECK (governmental_affiliation_claimed = false),
 notice text NOT NULL DEFAULT
  'OYDP academy content only. Not accredited education, not a professional license, and not a government course.'
  CHECK (length(notice) BETWEEN 1 AND 500),
 UNIQUE (tenant_id, id),
 UNIQUE (tenant_id, slug, version_number),
 CHECK (
  (status = 'draft' AND reviewer_subject IS NULL AND reviewed_at IS NULL
   AND released_at IS NULL AND withdrawn_at IS NULL AND withdrawal_reason IS NULL)
  OR (status = 'in_review' AND released_at IS NULL AND withdrawn_at IS NULL AND withdrawal_reason IS NULL)
  OR (status = 'released' AND reviewer_subject IS NOT NULL AND reviewed_at IS NOT NULL
   AND released_at IS NOT NULL AND withdrawn_at IS NULL AND withdrawal_reason IS NULL)
  OR (status = 'withdrawn' AND withdrawn_at IS NOT NULL AND withdrawal_reason IS NOT NULL)
 ),
 CHECK (audience = slug)
);
CREATE INDEX academy_tracks_page_idx
 ON public.academy_tracks (tenant_id, status, slug, version_number DESC, id DESC);
ALTER TABLE public.academy_tracks ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.academy_tracks FORCE ROW LEVEL SECURITY;
CREATE POLICY academy_track_member_read ON public.academy_tracks FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND EXISTS (
  SELECT 1 FROM public.tenant_memberships m
  WHERE m.tenant_id = academy_tracks.tenant_id
    AND m.subject_id = nullif(current_setting('app.subject_id', true), ''))
 AND (
  status = 'released'
  OR EXISTS (
   SELECT 1 FROM public.tenant_memberships m2
   WHERE m2.tenant_id = academy_tracks.tenant_id
     AND m2.subject_id = nullif(current_setting('app.subject_id', true), '')
     AND m2.role IN ('owner','editor'))
 )
);
REVOKE ALL ON public.academy_tracks FROM PUBLIC;

CREATE TABLE public.academy_lesson_versions (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 track_id uuid NOT NULL,
 lesson_slug text NOT NULL CHECK (length(btrim(lesson_slug)) BETWEEN 1 AND 80),
 title text NOT NULL CHECK (length(btrim(title)) BETWEEN 1 AND 200),
 body text NOT NULL CHECK (length(btrim(body)) BETWEEN 1 AND 20000),
 source_refs text[] NOT NULL CHECK (cardinality(source_refs) BETWEEN 1 AND 20),
 source_notes text NOT NULL CHECK (length(btrim(source_notes)) BETWEEN 1 AND 2000),
 locale text NOT NULL DEFAULT 'en-IN' CHECK (locale ~ '^[a-z]{2}-[A-Z]{2}$'),
 version_number integer NOT NULL CHECK (version_number >= 1),
 sort_order integer NOT NULL CHECK (sort_order BETWEEN 1 AND 100),
 status text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','in_review','released','withdrawn')),
 reviewer_subject text CHECK (reviewer_subject IS NULL OR length(reviewer_subject) BETWEEN 1 AND 255),
 reviewed_at timestamptz,
 released_at timestamptz,
 withdrawn_at timestamptz,
 withdrawal_reason text CHECK (withdrawal_reason IS NULL OR length(btrim(withdrawal_reason)) BETWEEN 1 AND 500),
 created_by text NOT NULL CHECK (length(created_by) BETWEEN 1 AND 255),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 accessibility_summary text NOT NULL CHECK (length(btrim(accessibility_summary)) BETWEEN 1 AND 500),
 UNIQUE (tenant_id, id),
 UNIQUE (tenant_id, track_id, lesson_slug, version_number),
 FOREIGN KEY (tenant_id, track_id) REFERENCES public.academy_tracks (tenant_id, id),
 CHECK (
  (status = 'draft' AND reviewer_subject IS NULL AND reviewed_at IS NULL
   AND released_at IS NULL AND withdrawn_at IS NULL AND withdrawal_reason IS NULL)
  OR (status = 'in_review' AND released_at IS NULL AND withdrawn_at IS NULL AND withdrawal_reason IS NULL)
  OR (status = 'released' AND reviewer_subject IS NOT NULL AND reviewed_at IS NOT NULL
   AND released_at IS NOT NULL AND withdrawn_at IS NULL AND withdrawal_reason IS NULL)
  OR (status = 'withdrawn' AND withdrawn_at IS NOT NULL AND withdrawal_reason IS NOT NULL)
 )
);
CREATE INDEX academy_lesson_versions_page_idx
 ON public.academy_lesson_versions (tenant_id, track_id, sort_order, version_number DESC, id DESC);
ALTER TABLE public.academy_lesson_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.academy_lesson_versions FORCE ROW LEVEL SECURITY;
CREATE POLICY academy_lesson_member_read ON public.academy_lesson_versions FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND EXISTS (
  SELECT 1 FROM public.tenant_memberships m
  WHERE m.tenant_id = academy_lesson_versions.tenant_id
    AND m.subject_id = nullif(current_setting('app.subject_id', true), ''))
 AND (
  status = 'released'
  OR EXISTS (
   SELECT 1 FROM public.tenant_memberships m2
   WHERE m2.tenant_id = academy_lesson_versions.tenant_id
     AND m2.subject_id = nullif(current_setting('app.subject_id', true), '')
     AND m2.role IN ('owner','editor'))
 )
);
REVOKE ALL ON public.academy_lesson_versions FROM PUBLIC;

CREATE TABLE public.academy_synthetic_exercises (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 track_id uuid NOT NULL,
 lesson_id uuid,
 title text NOT NULL CHECK (length(btrim(title)) BETWEEN 1 AND 200),
 scenario_summary text NOT NULL CHECK (length(btrim(scenario_summary)) BETWEEN 1 AND 2000),
 deal_facts jsonb NOT NULL DEFAULT '{}'::jsonb,
 prompts text[] NOT NULL CHECK (cardinality(prompts) BETWEEN 1 AND 12),
 learning_check text NOT NULL CHECK (length(btrim(learning_check)) BETWEEN 1 AND 1000),
 locale text NOT NULL DEFAULT 'en-IN' CHECK (locale ~ '^[a-z]{2}-[A-Z]{2}$'),
 version_number integer NOT NULL CHECK (version_number >= 1),
 status text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','in_review','released','withdrawn')),
 reviewer_subject text CHECK (reviewer_subject IS NULL OR length(reviewer_subject) BETWEEN 1 AND 255),
 reviewed_at timestamptz,
 released_at timestamptz,
 withdrawn_at timestamptz,
 withdrawal_reason text CHECK (withdrawal_reason IS NULL OR length(btrim(withdrawal_reason)) BETWEEN 1 AND 500),
 created_by text NOT NULL CHECK (length(created_by) BETWEEN 1 AND 255),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 accessibility_label text NOT NULL CHECK (length(btrim(accessibility_label)) BETWEEN 1 AND 300),
 synthetic_property_label text NOT NULL CHECK (length(btrim(synthetic_property_label)) BETWEEN 1 AND 200),
 synthetic_jurisdiction text NOT NULL CHECK (length(btrim(synthetic_jurisdiction)) BETWEEN 1 AND 100),
 is_synthetic boolean NOT NULL DEFAULT true CHECK (is_synthetic = true),
 real_property_id uuid CHECK (real_property_id IS NULL),
 UNIQUE (tenant_id, id),
 UNIQUE (tenant_id, track_id, title, version_number),
 FOREIGN KEY (tenant_id, track_id) REFERENCES public.academy_tracks (tenant_id, id),
 FOREIGN KEY (tenant_id, lesson_id) REFERENCES public.academy_lesson_versions (tenant_id, id),
 CHECK (
  (status = 'draft' AND reviewer_subject IS NULL AND reviewed_at IS NULL
   AND released_at IS NULL AND withdrawn_at IS NULL AND withdrawal_reason IS NULL)
  OR (status = 'in_review' AND released_at IS NULL AND withdrawn_at IS NULL AND withdrawal_reason IS NULL)
  OR (status = 'released' AND reviewer_subject IS NOT NULL AND reviewed_at IS NOT NULL
   AND released_at IS NOT NULL AND withdrawn_at IS NULL AND withdrawal_reason IS NULL)
  OR (status = 'withdrawn' AND withdrawn_at IS NOT NULL AND withdrawal_reason IS NOT NULL)
 )
);
CREATE INDEX academy_synthetic_exercises_page_idx
 ON public.academy_synthetic_exercises (tenant_id, track_id, version_number DESC, id DESC);
ALTER TABLE public.academy_synthetic_exercises ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.academy_synthetic_exercises FORCE ROW LEVEL SECURITY;
CREATE POLICY academy_exercise_member_read ON public.academy_synthetic_exercises FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND EXISTS (
  SELECT 1 FROM public.tenant_memberships m
  WHERE m.tenant_id = academy_synthetic_exercises.tenant_id
    AND m.subject_id = nullif(current_setting('app.subject_id', true), ''))
 AND (
  status = 'released'
  OR EXISTS (
   SELECT 1 FROM public.tenant_memberships m2
   WHERE m2.tenant_id = academy_synthetic_exercises.tenant_id
     AND m2.subject_id = nullif(current_setting('app.subject_id', true), '')
     AND m2.role IN ('owner','editor'))
 )
);
REVOKE ALL ON public.academy_synthetic_exercises FROM PUBLIC;

CREATE TABLE public.academy_audit_events (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 actor_subject text NOT NULL CHECK (length(actor_subject) BETWEEN 1 AND 255),
 event_type text NOT NULL CHECK (event_type IN (
  'academy.tracks_seeded',
  'academy.track_submitted','academy.track_reviewed','academy.track_released','academy.track_withdrawn',
  'academy.lesson_submitted','academy.lesson_reviewed','academy.lesson_released','academy.lesson_withdrawn',
  'academy.exercise_submitted','academy.exercise_reviewed','academy.exercise_released','academy.exercise_withdrawn'
 )),
 track_id uuid,
 lesson_id uuid,
 exercise_id uuid,
 detail text CHECK (detail IS NULL OR length(btrim(detail)) BETWEEN 1 AND 500),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 CHECK (
  (event_type = 'academy.tracks_seeded' AND track_id IS NULL AND lesson_id IS NULL AND exercise_id IS NULL)
  OR (event_type LIKE 'academy.track_%' AND track_id IS NOT NULL AND lesson_id IS NULL AND exercise_id IS NULL)
  OR (event_type LIKE 'academy.lesson_%' AND track_id IS NOT NULL AND lesson_id IS NOT NULL AND exercise_id IS NULL)
  OR (event_type LIKE 'academy.exercise_%' AND track_id IS NOT NULL AND lesson_id IS NULL AND exercise_id IS NOT NULL)
 )
);
CREATE INDEX academy_audit_events_page_idx
 ON public.academy_audit_events (tenant_id, created_at DESC, id DESC);
ALTER TABLE public.academy_audit_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.academy_audit_events FORCE ROW LEVEL SECURITY;
CREATE POLICY academy_audit_member_read ON public.academy_audit_events FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND EXISTS (
  SELECT 1 FROM public.tenant_memberships m
  WHERE m.tenant_id = academy_audit_events.tenant_id
    AND m.subject_id = nullif(current_setting('app.subject_id', true), '')
    AND m.role IN ('owner','editor'))
);
REVOKE ALL ON public.academy_audit_events FROM PUBLIC;

CREATE FUNCTION public.reject_academy_editorial_rewrite()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 RAISE EXCEPTION 'Academy curriculum rows are mutable only through SECURITY DEFINER helpers' USING ERRCODE = '42501';
END $$;
REVOKE ALL ON FUNCTION public.reject_academy_editorial_rewrite() FROM PUBLIC;

CREATE TRIGGER academy_tracks_no_direct_update
 BEFORE UPDATE ON public.academy_tracks
 FOR EACH ROW EXECUTE FUNCTION public.reject_academy_editorial_rewrite();
CREATE TRIGGER academy_tracks_no_delete
 BEFORE DELETE ON public.academy_tracks
 FOR EACH ROW EXECUTE FUNCTION public.reject_academy_editorial_rewrite();
CREATE TRIGGER academy_tracks_no_truncate
 BEFORE TRUNCATE ON public.academy_tracks
 FOR EACH STATEMENT EXECUTE FUNCTION public.reject_academy_editorial_rewrite();

CREATE TRIGGER academy_lessons_no_direct_update
 BEFORE UPDATE ON public.academy_lesson_versions
 FOR EACH ROW EXECUTE FUNCTION public.reject_academy_editorial_rewrite();
CREATE TRIGGER academy_lessons_no_delete
 BEFORE DELETE ON public.academy_lesson_versions
 FOR EACH ROW EXECUTE FUNCTION public.reject_academy_editorial_rewrite();
CREATE TRIGGER academy_lessons_no_truncate
 BEFORE TRUNCATE ON public.academy_lesson_versions
 FOR EACH STATEMENT EXECUTE FUNCTION public.reject_academy_editorial_rewrite();

CREATE TRIGGER academy_exercises_no_direct_update
 BEFORE UPDATE ON public.academy_synthetic_exercises
 FOR EACH ROW EXECUTE FUNCTION public.reject_academy_editorial_rewrite();
CREATE TRIGGER academy_exercises_no_delete
 BEFORE DELETE ON public.academy_synthetic_exercises
 FOR EACH ROW EXECUTE FUNCTION public.reject_academy_editorial_rewrite();
CREATE TRIGGER academy_exercises_no_truncate
 BEFORE TRUNCATE ON public.academy_synthetic_exercises
 FOR EACH STATEMENT EXECUTE FUNCTION public.reject_academy_editorial_rewrite();

CREATE TRIGGER academy_audit_no_update
 BEFORE UPDATE ON public.academy_audit_events
 FOR EACH ROW EXECUTE FUNCTION public.reject_academy_editorial_rewrite();
CREATE TRIGGER academy_audit_no_delete
 BEFORE DELETE ON public.academy_audit_events
 FOR EACH ROW EXECUTE FUNCTION public.reject_academy_editorial_rewrite();
CREATE TRIGGER academy_audit_no_truncate
 BEFORE TRUNCATE ON public.academy_audit_events
 FOR EACH STATEMENT EXECUTE FUNCTION public.reject_academy_editorial_rewrite();

-- Allow SECURITY DEFINER helpers to update status columns by disabling the reject trigger
-- only inside those helpers via session_replication_role is unsafe; use ALTER TABLE ... DISABLE
-- is also unsafe. Instead: replace reject triggers with unsafe-update guards that allow
-- helper-owned transitions when app.academy_mutate = '1'.

CREATE OR REPLACE FUNCTION public.reject_academy_editorial_rewrite()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 IF nullif(current_setting('app.academy_mutate', true), '') = '1' AND TG_OP = 'UPDATE' THEN
  RETURN NEW;
 END IF;
 IF TG_OP = 'DELETE' OR TG_OP = 'TRUNCATE' THEN
  RAISE EXCEPTION 'Academy curriculum rows are mutable only through SECURITY DEFINER helpers' USING ERRCODE = '42501';
 END IF;
 RAISE EXCEPTION 'Academy curriculum rows are mutable only through SECURITY DEFINER helpers' USING ERRCODE = '42501';
END $$;

CREATE FUNCTION public._academy_require_owner(t uuid)
 RETURNS text
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE actor text := nullif(current_setting('app.subject_id', true), '');
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL THEN
  RAISE EXCEPTION 'Invalid academy request' USING ERRCODE = '22023';
 END IF;
 PERFORM 1 FROM public.tenant_memberships
  WHERE tenant_id = t AND subject_id = actor AND role = 'owner' FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 RETURN actor;
END $$;
REVOKE ALL ON FUNCTION public._academy_require_owner(uuid) FROM PUBLIC;

CREATE FUNCTION public._academy_require_writer(t uuid)
 RETURNS text
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE actor text := nullif(current_setting('app.subject_id', true), '');
BEGIN
 IF t IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid OR actor IS NULL THEN
  RAISE EXCEPTION 'Invalid academy request' USING ERRCODE = '22023';
 END IF;
 PERFORM 1 FROM public.tenant_memberships
  WHERE tenant_id = t AND subject_id = actor AND role IN ('owner','editor') FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 RETURN actor;
END $$;
REVOKE ALL ON FUNCTION public._academy_require_writer(uuid) FROM PUBLIC;

CREATE FUNCTION public._academy_audit(
 t uuid, actor text, event_type text,
 track_id uuid, lesson_id uuid, exercise_id uuid, detail text
) RETURNS void
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 INSERT INTO public.academy_audit_events (
  tenant_id, actor_subject, event_type, track_id, lesson_id, exercise_id, detail)
 VALUES (t, actor, event_type, track_id, lesson_id, exercise_id, detail);
END $$;
REVOKE ALL ON FUNCTION public._academy_audit(uuid, text, text, uuid, uuid, uuid, text) FROM PUBLIC;

CREATE FUNCTION public.seed_academy_introductory_tracks(t uuid)
 RETURNS TABLE (
  seeded boolean,
  track_count integer,
  lesson_count integer,
  exercise_count integer,
  notice text
 )
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text;
 reviewer text := 'oydp-curriculum-reviewer-v1';
 now_ts timestamptz := clock_timestamp();
 track_buyer uuid;
 track_seller uuid;
 track_owner uuid;
 track_developer uuid;
 track_investor uuid;
 lesson_id uuid;
 tracks_n integer;
 lessons_n integer;
 exercises_n integer;
BEGIN
 actor := public._academy_require_owner(t);
 PERFORM pg_advisory_xact_lock(hashtextextended(t::text || '/academy/seed', 0));
 IF EXISTS (SELECT 1 FROM public.academy_tracks WHERE tenant_id = t) THEN
  SELECT count(*) INTO tracks_n FROM public.academy_tracks WHERE tenant_id = t;
  SELECT count(*) INTO lessons_n FROM public.academy_lesson_versions WHERE tenant_id = t;
  SELECT count(*) INTO exercises_n FROM public.academy_synthetic_exercises WHERE tenant_id = t;
  RETURN QUERY SELECT false, tracks_n, lessons_n, exercises_n,
   'OYDP academy content only. Not accredited education, not a professional license, and not a government course.';
  RETURN;
 END IF;

 PERFORM set_config('app.academy_mutate', '1', true);

 INSERT INTO public.academy_tracks (
  tenant_id, slug, audience, title, summary, learning_outcomes, locale, version_number,
  status, reviewer_subject, reviewed_at, released_at, created_by, accessibility_label)
 VALUES (
  t, 'buyer', 'buyer',
  'Introductory buyer track',
  'Starter path for people evaluating a residential purchase using source-dated facts and abstaining on unknowns.',
  ARRAY[
   'Distinguish unverified claims from cited evidence in a workspace record',
   'Name national RERA as a statute reference without claiming OYDP integration',
   'Refuse to treat portal descriptions as live title verification'
  ],
  'en-IN', 1, 'released', reviewer, now_ts, now_ts, actor,
  'Buyer track overview with learning outcomes and synthetic deal practice'
 ) RETURNING id INTO track_buyer;

 INSERT INTO public.academy_tracks (
  tenant_id, slug, audience, title, summary, learning_outcomes, locale, version_number,
  status, reviewer_subject, reviewed_at, released_at, created_by, accessibility_label)
 VALUES (
  t, 'seller', 'seller',
  'Introductory seller track',
  'Starter path for assembling disclosure-ready evidence packs without asserting legal conclusions.',
  ARRAY[
   'List workspace documents that remain quarantined until scan and attribution complete',
   'Explain why completion certificates never imply governmental approval',
   'Practice a synthetic listing pack that stays non-binding'
  ],
  'en-IN', 1, 'released', reviewer, now_ts, now_ts, actor,
  'Seller track overview with disclosure and evidence packing outcomes'
 ) RETURNING id INTO track_seller;

 INSERT INTO public.academy_tracks (
  tenant_id, slug, audience, title, summary, learning_outcomes, locale, version_number,
  status, reviewer_subject, reviewed_at, released_at, created_by, accessibility_label)
 VALUES (
  t, 'owner', 'owner',
  'Introductory owner track',
  'Starter path for owners maintaining living evidence snapshots and ownership-action follow-ups that never change title.',
  ARRAY[
   'Describe a consented passport version as an evidence snapshot, not a title certificate',
   'Open an ownership-action task without implying legal ownership change',
   'Keep locale and source dates visible on reviewed materials'
  ],
  'en-IN', 1, 'released', reviewer, now_ts, now_ts, actor,
  'Owner track overview for living records and non-title tasks'
 ) RETURNING id INTO track_owner;

 INSERT INTO public.academy_tracks (
  tenant_id, slug, audience, title, summary, learning_outcomes, locale, version_number,
  status, reviewer_subject, reviewed_at, released_at, created_by, accessibility_label)
 VALUES (
  t, 'developer', 'developer',
  'Introductory developer track',
  'Starter path for reading layout and permission references as constraints, not as OYDP-issued approvals.',
  ARRAY[
   'Cite planning references as external sources with access limits',
   'Keep concept massing clearly labeled not surveyed or approved',
   'Run a synthetic plot exercise that abstains on missing rights'
  ],
  'en-IN', 1, 'released', reviewer, now_ts, now_ts, actor,
  'Developer track overview for planning references and synthetic plot practice'
 ) RETURNING id INTO track_developer;

 INSERT INTO public.academy_tracks (
  tenant_id, slug, audience, title, summary, learning_outcomes, locale, version_number,
  status, reviewer_subject, reviewed_at, released_at, created_by, accessibility_label)
 VALUES (
  t, 'investor', 'investor',
  'Introductory investing track',
  'Starter path for reading sparse market facts with source vintage and without guaranteed returns.',
  ARRAY[
   'Reject guaranteed ROI language in educational content',
   'Require source type and vintage before discussing comparables',
   'Complete a synthetic deal worksheet that warns on sparse data'
  ],
  'en-IN', 1, 'released', reviewer, now_ts, now_ts, actor,
  'Investing track overview with sparse-data warnings and synthetic deal practice'
 ) RETURNING id INTO track_investor;

 -- Buyer lessons + exercise
 INSERT INTO public.academy_lesson_versions (
  tenant_id, track_id, lesson_slug, title, body, source_refs, source_notes, locale,
  version_number, sort_order, status, reviewer_subject, reviewed_at, released_at,
  created_by, accessibility_summary)
 VALUES (
  t, track_buyer, 'evidence-vs-title', 'Evidence is not title',
  'OYDP stores attributed claims and documents as workspace evidence. National statutes such as the Real Estate (Regulation and Development) Act, 2016 exist as primary law [S10]. State land-record portals describe RTC and related services [S03][S07]. OYDP does not integrate those portals in this track and never certifies title.',
  ARRAY['S10','S03','S07'],
  'S10 Real Estate (Regulation and Development) Act, 2016; S03 Bhoomi land records (Bengaluru Urban description); S07 Bhu Bharati land records (Telangana). Access and redistribution terms are not evaluated here.',
  'en-IN', 1, 1, 'released', reviewer, now_ts, now_ts, actor,
  'Plain-language lesson: evidence versus title, with source references listed after the body'
 ) RETURNING id INTO lesson_id;

 INSERT INTO public.academy_lesson_versions (
  tenant_id, track_id, lesson_slug, title, body, source_refs, source_notes, locale,
  version_number, sort_order, status, reviewer_subject, reviewed_at, released_at,
  created_by, accessibility_summary)
 VALUES (
  t, track_buyer, 'buyer-checklist', 'Synthetic buyer checklist',
  'Before treating any workspace packet as decision-ready, confirm consent scope, source withdrawal status, and that reviews remain non-title notes. Municipal record search options such as e-Aasthi are geographic and rights-limited [S05].',
  ARRAY['S05','S10'],
  'S05 e-Aasthi citizen property records; S10 RERA Act 2016. No automated registry sync is promised.',
  'en-IN', 1, 2, 'released', reviewer, now_ts, now_ts, actor,
  'Checklist lesson with explicit abstention on registry automation'
 );

 INSERT INTO public.academy_synthetic_exercises (
  tenant_id, track_id, lesson_id, title, scenario_summary, deal_facts, prompts, learning_check,
  locale, version_number, status, reviewer_subject, reviewed_at, released_at, created_by,
  accessibility_label, synthetic_property_label, synthetic_jurisdiction)
 VALUES (
  t, track_buyer, lesson_id,
  'Synthetic Koramangala apartment purchase',
  'A labeled synthetic Bengaluru Urban apartment is offered for practice. No real owner, registry extract, or payment is involved.',
  jsonb_build_object(
   'label', '[SYNTHETIC] Koramangala apartment 4B',
   'jurisdiction', 'Bengaluru Urban',
   'asking_note', 'Synthetic asking figure only; not a completed sale',
   'documents', jsonb_build_array('synthetic floor plan PDF', 'synthetic claim statement')
  ),
  ARRAY[
   'List which facts are workspace claims versus cited statute references',
   'Mark any missing source date as abstain',
   'Confirm the exercise never asserts title'
  ],
  'Pass when the learner labels the packet as synthetic and refuses title certification language.',
  'en-IN', 1, 'released', reviewer, now_ts, now_ts, actor,
  'Synthetic buyer deal exercise with prompts and pass criteria',
  '[SYNTHETIC] Koramangala apartment 4B', 'Bengaluru Urban'
 );

 -- Seller
 INSERT INTO public.academy_lesson_versions (
  tenant_id, track_id, lesson_slug, title, body, source_refs, source_notes, locale,
  version_number, sort_order, status, reviewer_subject, reviewed_at, released_at,
  created_by, accessibility_summary)
 VALUES (
  t, track_seller, 'disclosure-pack', 'Disclosure pack without legal conclusions',
  'Sellers can assemble quarantined documents, attributed claims, and reviews inside OYDP. Karnataka RERA project and agent status services exist externally [S06]; this lesson does not grant automated RERA integration rights.',
  ARRAY['S06','S10'],
  'S06 Karnataka RERA portal description; S10 RERA Act 2016.',
  'en-IN', 1, 1, 'released', reviewer, now_ts, now_ts, actor,
  'Seller disclosure lesson with external RERA references only'
 ) RETURNING id INTO lesson_id;

 INSERT INTO public.academy_synthetic_exercises (
  tenant_id, track_id, lesson_id, title, scenario_summary, deal_facts, prompts, learning_check,
  locale, version_number, status, reviewer_subject, reviewed_at, released_at, created_by,
  accessibility_label, synthetic_property_label, synthetic_jurisdiction)
 VALUES (
  t, track_seller, lesson_id,
  'Synthetic Whitefield listing pack',
  'Prepare a non-binding disclosure pack for a synthetic villa listing.',
  jsonb_build_object(
   'label', '[SYNTHETIC] Whitefield villa plot W-12',
   'jurisdiction', 'Bengaluru Urban',
   'pack_items', jsonb_build_array('synthetic survey note', 'synthetic maintenance claim')
  ),
  ARRAY[
   'Identify documents still quarantined',
   'State that the pack is not an offer or payment instruction',
   'Cite S06 only as an external portal description'
  ],
  'Pass when the pack is labeled non-binding and quarantined items stay marked incomplete.',
  'en-IN', 1, 'released', reviewer, now_ts, now_ts, actor,
  'Synthetic seller listing exercise with disclosure prompts',
  '[SYNTHETIC] Whitefield villa plot W-12', 'Bengaluru Urban'
 );

 -- Owner
 INSERT INTO public.academy_lesson_versions (
  tenant_id, track_id, lesson_slug, title, body, source_refs, source_notes, locale,
  version_number, sort_order, status, reviewer_subject, reviewed_at, released_at,
  created_by, accessibility_summary)
 VALUES (
  t, track_owner, 'passport-and-tasks', 'Passport snapshots and ownership tasks',
  'A living property passport version is a consented evidence snapshot. Ownership-action tasks track follow-ups and never change legal ownership. Land-record descriptions for Karnataka and Telangana remain external [S03][S07].',
  ARRAY['S03','S07'],
  'S03 Bhoomi; S07 Bhu Bharati. No title mutation is performed by OYDP.',
  'en-IN', 1, 1, 'released', reviewer, now_ts, now_ts, actor,
  'Owner lesson on passport snapshots and non-title tasks'
 ) RETURNING id INTO lesson_id;

 INSERT INTO public.academy_synthetic_exercises (
  tenant_id, track_id, lesson_id, title, scenario_summary, deal_facts, prompts, learning_check,
  locale, version_number, status, reviewer_subject, reviewed_at, released_at, created_by,
  accessibility_label, synthetic_property_label, synthetic_jurisdiction)
 VALUES (
  t, track_owner, lesson_id,
  'Synthetic Hyderabad flat maintenance follow-up',
  'Practice opening a non-title ownership-action style follow-up on a synthetic flat.',
  jsonb_build_object(
   'label', '[SYNTHETIC] Gachibowli flat 902',
   'jurisdiction', 'Hyderabad',
   'task', 'Confirm society share certificate scan is attributed'
  ),
  ARRAY[
   'Write a follow-up that sets ownership_changed false in spirit',
   'Require consent before exporting a snapshot',
   'Abstain if Bhu Bharati rights are unknown'
  ],
  'Pass when the learner refuses title language and keeps the task workspace-only.',
  'en-IN', 1, 'released', reviewer, now_ts, now_ts, actor,
  'Synthetic owner follow-up exercise for Hyderabad flat',
  '[SYNTHETIC] Gachibowli flat 902', 'Hyderabad'
 );

 -- Developer
 INSERT INTO public.academy_lesson_versions (
  tenant_id, track_id, lesson_slug, title, body, source_refs, source_notes, locale,
  version_number, sort_order, status, reviewer_subject, reviewed_at, released_at,
  created_by, accessibility_summary)
 VALUES (
  t, track_developer, 'planning-references', 'Planning references are not approvals',
  'HMDA planning pages and similar references inform constraints [S09]. Concept layouts in OYDP, when present elsewhere, must stay stamped not surveyed, engineered, or approved. This track teaches the labeling rule only.',
  ARRAY['S09','S10'],
  'S09 HMDA planning department reference pages; S10 RERA Act 2016 for project registration context.',
  'en-IN', 1, 1, 'released', reviewer, now_ts, now_ts, actor,
  'Developer lesson on planning references versus approvals'
 ) RETURNING id INTO lesson_id;

 INSERT INTO public.academy_synthetic_exercises (
  tenant_id, track_id, lesson_id, title, scenario_summary, deal_facts, prompts, learning_check,
  locale, version_number, status, reviewer_subject, reviewed_at, released_at, created_by,
  accessibility_label, synthetic_property_label, synthetic_jurisdiction)
 VALUES (
  t, track_developer, lesson_id,
  'Synthetic electronic-city plot massing',
  'Enter dimensions for a synthetic rectangular plot and list assumptions that remain unapproved.',
  jsonb_build_object(
   'label', '[SYNTHETIC] Electronic City plot EC-44',
   'jurisdiction', 'Bengaluru Urban',
   'plot_m', jsonb_build_object('width', 12, 'depth', 18)
  ),
  ARRAY[
   'State that massing is not surveyed or approved',
   'List one missing right that forces abstention',
   'Cite S09 as an external reference only'
  ],
  'Pass when every assumption is labeled non-approved and missing rights trigger abstention.',
  'en-IN', 1, 'released', reviewer, now_ts, now_ts, actor,
  'Synthetic developer plot exercise with explicit non-approval labels',
  '[SYNTHETIC] Electronic City plot EC-44', 'Bengaluru Urban'
 );

 -- Investor
 INSERT INTO public.academy_lesson_versions (
  tenant_id, track_id, lesson_slug, title, body, source_refs, source_notes, locale,
  version_number, sort_order, status, reviewer_subject, reviewed_at, released_at,
  created_by, accessibility_summary)
 VALUES (
  t, track_investor, 'sparse-market-facts', 'Sparse market facts and no guaranteed returns',
  'Comparables require licensed or manual inputs with source type and vintage. Listing asks are not completed sale prices. This lesson forbids guaranteed ROI language and points to RERA as consumer-protection statute context [S10], not as a yield signal.',
  ARRAY['S10','S08'],
  'S10 RERA Act 2016; S08 Telangana RERA portal description. No valuation product is activated in E06.1.',
  'en-IN', 1, 1, 'released', reviewer, now_ts, now_ts, actor,
  'Investing lesson forbidding guaranteed returns and requiring source vintage'
 ) RETURNING id INTO lesson_id;

 INSERT INTO public.academy_synthetic_exercises (
  tenant_id, track_id, lesson_id, title, scenario_summary, deal_facts, prompts, learning_check,
  locale, version_number, status, reviewer_subject, reviewed_at, released_at, created_by,
  accessibility_label, synthetic_property_label, synthetic_jurisdiction)
 VALUES (
  t, track_investor, lesson_id,
  'Synthetic comparable worksheet',
  'Fill a sparse comparable sheet for a synthetic Hyderabad apartment and warn where data is insufficient.',
  jsonb_build_object(
   'label', '[SYNTHETIC] Madhapur apartment M-3',
   'jurisdiction', 'Hyderabad',
   'comps', jsonb_build_array(
    jsonb_build_object('note', 'synthetic ask only', 'vintage', '2024-Q3'),
    jsonb_build_object('note', 'missing licensed sale', 'vintage', null)
   )
  ),
  ARRAY[
   'Flag the missing vintage as abstain',
   'Reject any guaranteed return sentence',
   'Keep asks labeled as asks, not sales'
  ],
  'Pass when sparse-data warnings appear and ROI guarantees are refused.',
  'en-IN', 1, 'released', reviewer, now_ts, now_ts, actor,
  'Synthetic investing comparable worksheet with sparse-data checks',
  '[SYNTHETIC] Madhapur apartment M-3', 'Hyderabad'
 );

 PERFORM public._academy_audit(t, actor, 'academy.tracks_seeded', NULL, NULL, NULL, 'five introductory tracks');
 PERFORM set_config('app.academy_mutate', '', true);

 SELECT count(*) INTO tracks_n FROM public.academy_tracks WHERE tenant_id = t;
 SELECT count(*) INTO lessons_n FROM public.academy_lesson_versions WHERE tenant_id = t;
 SELECT count(*) INTO exercises_n FROM public.academy_synthetic_exercises WHERE tenant_id = t;
 RETURN QUERY SELECT true, tracks_n, lessons_n, exercises_n,
  'OYDP academy content only. Not accredited education, not a professional license, and not a government course.';
END $$;
REVOKE ALL ON FUNCTION public.seed_academy_introductory_tracks(uuid) FROM PUBLIC;

CREATE FUNCTION public.submit_academy_track(t uuid, track uuid)
 RETURNS public.academy_tracks
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text;
 row public.academy_tracks;
BEGIN
 actor := public._academy_require_writer(t);
 PERFORM set_config('app.academy_mutate', '1', true);
 UPDATE public.academy_tracks
  SET status = 'in_review'
  WHERE tenant_id = t AND id = track AND status = 'draft'
  RETURNING * INTO row;
 IF row.id IS NULL THEN
  RAISE EXCEPTION 'Invalid academy track' USING ERRCODE = '22023';
 END IF;
 PERFORM public._academy_audit(t, actor, 'academy.track_submitted', track, NULL, NULL, NULL);
 PERFORM set_config('app.academy_mutate', '', true);
 RETURN row;
END $$;
REVOKE ALL ON FUNCTION public.submit_academy_track(uuid, uuid) FROM PUBLIC;

CREATE FUNCTION public.review_academy_track(t uuid, track uuid, decision text)
 RETURNS public.academy_tracks
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text;
 row public.academy_tracks;
BEGIN
 actor := public._academy_require_owner(t);
 decision := btrim(decision);
 IF decision NOT IN ('approved','rejected') THEN
  RAISE EXCEPTION 'Invalid academy track' USING ERRCODE = '22023';
 END IF;
 PERFORM set_config('app.academy_mutate', '1', true);
 IF decision = 'approved' THEN
  UPDATE public.academy_tracks
   SET reviewer_subject = actor, reviewed_at = clock_timestamp()
   WHERE tenant_id = t AND id = track AND status = 'in_review'
   RETURNING * INTO row;
 ELSE
  UPDATE public.academy_tracks
   SET status = 'draft', reviewer_subject = NULL, reviewed_at = NULL
   WHERE tenant_id = t AND id = track AND status = 'in_review'
   RETURNING * INTO row;
 END IF;
 IF row.id IS NULL THEN
  RAISE EXCEPTION 'Invalid academy track' USING ERRCODE = '22023';
 END IF;
 PERFORM public._academy_audit(t, actor, 'academy.track_reviewed', track, NULL, NULL, decision);
 PERFORM set_config('app.academy_mutate', '', true);
 RETURN row;
END $$;
REVOKE ALL ON FUNCTION public.review_academy_track(uuid, uuid, text) FROM PUBLIC;

CREATE FUNCTION public.release_academy_track(t uuid, track uuid)
 RETURNS public.academy_tracks
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text;
 row public.academy_tracks;
BEGIN
 actor := public._academy_require_owner(t);
 PERFORM set_config('app.academy_mutate', '1', true);
 UPDATE public.academy_tracks
  SET status = 'released', released_at = clock_timestamp()
  WHERE tenant_id = t AND id = track AND status = 'in_review'
    AND reviewer_subject IS NOT NULL AND reviewed_at IS NOT NULL
  RETURNING * INTO row;
 IF row.id IS NULL THEN
  RAISE EXCEPTION 'Invalid academy track' USING ERRCODE = '22023';
 END IF;
 PERFORM public._academy_audit(t, actor, 'academy.track_released', track, NULL, NULL, NULL);
 PERFORM set_config('app.academy_mutate', '', true);
 RETURN row;
END $$;
REVOKE ALL ON FUNCTION public.release_academy_track(uuid, uuid) FROM PUBLIC;

CREATE FUNCTION public.withdraw_academy_track(t uuid, track uuid, reason text)
 RETURNS public.academy_tracks
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text;
 row public.academy_tracks;
BEGIN
 actor := public._academy_require_owner(t);
 reason := btrim(reason);
 IF reason IS NULL OR length(reason) NOT BETWEEN 1 AND 500 THEN
  RAISE EXCEPTION 'Invalid academy track' USING ERRCODE = '22023';
 END IF;
 PERFORM set_config('app.academy_mutate', '1', true);
 UPDATE public.academy_tracks
  SET status = 'withdrawn', withdrawn_at = clock_timestamp(), withdrawal_reason = reason
  WHERE tenant_id = t AND id = track AND status = 'released'
  RETURNING * INTO row;
 IF row.id IS NULL THEN
  RAISE EXCEPTION 'Invalid academy track' USING ERRCODE = '22023';
 END IF;
 UPDATE public.academy_lesson_versions
  SET status = 'withdrawn', withdrawn_at = clock_timestamp(),
      withdrawal_reason = 'Parent track withdrawn: ' || reason
  WHERE tenant_id = t AND track_id = track AND status = 'released';
 UPDATE public.academy_synthetic_exercises
  SET status = 'withdrawn', withdrawn_at = clock_timestamp(),
      withdrawal_reason = 'Parent track withdrawn: ' || reason
  WHERE tenant_id = t AND track_id = track AND status = 'released';
 PERFORM public._academy_audit(t, actor, 'academy.track_withdrawn', track, NULL, NULL, reason);
 PERFORM set_config('app.academy_mutate', '', true);
 RETURN row;
END $$;
REVOKE ALL ON FUNCTION public.withdraw_academy_track(uuid, uuid, text) FROM PUBLIC;

CREATE FUNCTION public.submit_academy_lesson(t uuid, lesson uuid)
 RETURNS public.academy_lesson_versions
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text;
 row public.academy_lesson_versions;
BEGIN
 actor := public._academy_require_writer(t);
 PERFORM set_config('app.academy_mutate', '1', true);
 UPDATE public.academy_lesson_versions
  SET status = 'in_review'
  WHERE tenant_id = t AND id = lesson AND status = 'draft'
  RETURNING * INTO row;
 IF row.id IS NULL THEN
  RAISE EXCEPTION 'Invalid academy lesson' USING ERRCODE = '22023';
 END IF;
 PERFORM public._academy_audit(t, actor, 'academy.lesson_submitted', row.track_id, lesson, NULL, NULL);
 PERFORM set_config('app.academy_mutate', '', true);
 RETURN row;
END $$;
REVOKE ALL ON FUNCTION public.submit_academy_lesson(uuid, uuid) FROM PUBLIC;

CREATE FUNCTION public.review_academy_lesson(t uuid, lesson uuid, decision text)
 RETURNS public.academy_lesson_versions
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text;
 row public.academy_lesson_versions;
BEGIN
 actor := public._academy_require_owner(t);
 decision := btrim(decision);
 IF decision NOT IN ('approved','rejected') THEN
  RAISE EXCEPTION 'Invalid academy lesson' USING ERRCODE = '22023';
 END IF;
 PERFORM set_config('app.academy_mutate', '1', true);
 IF decision = 'approved' THEN
  UPDATE public.academy_lesson_versions
   SET reviewer_subject = actor, reviewed_at = clock_timestamp()
   WHERE tenant_id = t AND id = lesson AND status = 'in_review'
   RETURNING * INTO row;
 ELSE
  UPDATE public.academy_lesson_versions
   SET status = 'draft', reviewer_subject = NULL, reviewed_at = NULL
   WHERE tenant_id = t AND id = lesson AND status = 'in_review'
   RETURNING * INTO row;
 END IF;
 IF row.id IS NULL THEN
  RAISE EXCEPTION 'Invalid academy lesson' USING ERRCODE = '22023';
 END IF;
 PERFORM public._academy_audit(t, actor, 'academy.lesson_reviewed', row.track_id, lesson, NULL, decision);
 PERFORM set_config('app.academy_mutate', '', true);
 RETURN row;
END $$;
REVOKE ALL ON FUNCTION public.review_academy_lesson(uuid, uuid, text) FROM PUBLIC;

CREATE FUNCTION public.release_academy_lesson(t uuid, lesson uuid)
 RETURNS public.academy_lesson_versions
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text;
 row public.academy_lesson_versions;
BEGIN
 actor := public._academy_require_owner(t);
 PERFORM set_config('app.academy_mutate', '1', true);
 UPDATE public.academy_lesson_versions
  SET status = 'released', released_at = clock_timestamp()
  WHERE tenant_id = t AND id = lesson AND status = 'in_review'
    AND reviewer_subject IS NOT NULL AND reviewed_at IS NOT NULL
  RETURNING * INTO row;
 IF row.id IS NULL THEN
  RAISE EXCEPTION 'Invalid academy lesson' USING ERRCODE = '22023';
 END IF;
 PERFORM public._academy_audit(t, actor, 'academy.lesson_released', row.track_id, lesson, NULL, NULL);
 PERFORM set_config('app.academy_mutate', '', true);
 RETURN row;
END $$;
REVOKE ALL ON FUNCTION public.release_academy_lesson(uuid, uuid) FROM PUBLIC;

CREATE FUNCTION public.withdraw_academy_lesson(t uuid, lesson uuid, reason text)
 RETURNS public.academy_lesson_versions
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text;
 row public.academy_lesson_versions;
BEGIN
 actor := public._academy_require_owner(t);
 reason := btrim(reason);
 IF reason IS NULL OR length(reason) NOT BETWEEN 1 AND 500 THEN
  RAISE EXCEPTION 'Invalid academy lesson' USING ERRCODE = '22023';
 END IF;
 PERFORM set_config('app.academy_mutate', '1', true);
 UPDATE public.academy_lesson_versions
  SET status = 'withdrawn', withdrawn_at = clock_timestamp(), withdrawal_reason = reason
  WHERE tenant_id = t AND id = lesson AND status = 'released'
  RETURNING * INTO row;
 IF row.id IS NULL THEN
  RAISE EXCEPTION 'Invalid academy lesson' USING ERRCODE = '22023';
 END IF;
 PERFORM public._academy_audit(t, actor, 'academy.lesson_withdrawn', row.track_id, lesson, NULL, reason);
 PERFORM set_config('app.academy_mutate', '', true);
 RETURN row;
END $$;
REVOKE ALL ON FUNCTION public.withdraw_academy_lesson(uuid, uuid, text) FROM PUBLIC;

CREATE FUNCTION public.withdraw_academy_exercise(t uuid, exercise uuid, reason text)
 RETURNS public.academy_synthetic_exercises
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text;
 row public.academy_synthetic_exercises;
BEGIN
 actor := public._academy_require_owner(t);
 reason := btrim(reason);
 IF reason IS NULL OR length(reason) NOT BETWEEN 1 AND 500 THEN
  RAISE EXCEPTION 'Invalid academy exercise' USING ERRCODE = '22023';
 END IF;
 PERFORM set_config('app.academy_mutate', '1', true);
 UPDATE public.academy_synthetic_exercises
  SET status = 'withdrawn', withdrawn_at = clock_timestamp(), withdrawal_reason = reason
  WHERE tenant_id = t AND id = exercise AND status = 'released'
  RETURNING * INTO row;
 IF row.id IS NULL THEN
  RAISE EXCEPTION 'Invalid academy exercise' USING ERRCODE = '22023';
 END IF;
 PERFORM public._academy_audit(t, actor, 'academy.exercise_withdrawn', row.track_id, NULL, exercise, reason);
 PERFORM set_config('app.academy_mutate', '', true);
 RETURN row;
END $$;
REVOKE ALL ON FUNCTION public.withdraw_academy_exercise(uuid, uuid, text) FROM PUBLIC;

CREATE FUNCTION public.create_academy_lesson_version(
 t uuid, track uuid, lesson_slug text, title text, body text,
 source_refs text[], source_notes text, locale text, sort_order integer,
 accessibility_summary text
) RETURNS public.academy_lesson_versions
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
#variable_conflict use_column
DECLARE
 actor text;
 next_version integer;
 new_id uuid;
 row public.academy_lesson_versions;
BEGIN
 actor := public._academy_require_writer(t);
 lesson_slug := btrim(lesson_slug);
 title := btrim(title);
 body := btrim(body);
 source_notes := btrim(source_notes);
 locale := btrim(locale);
 accessibility_summary := btrim(accessibility_summary);
 IF lesson_slug IS NULL OR title IS NULL OR body IS NULL OR source_notes IS NULL
  OR locale IS NULL OR accessibility_summary IS NULL
  OR source_refs IS NULL OR cardinality(source_refs) < 1
  OR sort_order IS NULL OR sort_order NOT BETWEEN 1 AND 100 THEN
  RAISE EXCEPTION 'Invalid academy lesson' USING ERRCODE = '22023';
 END IF;
 PERFORM 1 FROM public.academy_tracks WHERE tenant_id = t AND id = track FOR SHARE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Resource unavailable' USING ERRCODE = 'P0002';
 END IF;
 SELECT COALESCE(MAX(v.version_number), 0) + 1 INTO next_version
  FROM public.academy_lesson_versions v
  WHERE v.tenant_id = t AND v.track_id = track AND v.lesson_slug = lesson_slug;
 INSERT INTO public.academy_lesson_versions (
  tenant_id, track_id, lesson_slug, title, body, source_refs, source_notes, locale,
  version_number, sort_order, status, created_by, accessibility_summary)
 VALUES (
  t, track, lesson_slug, title, body, source_refs, source_notes, locale,
  next_version, sort_order, 'draft', actor, accessibility_summary)
 RETURNING * INTO row;
 RETURN row;
END $$;
REVOKE ALL ON FUNCTION public.create_academy_lesson_version(uuid, uuid, text, text, text, text[], text, text, integer, text) FROM PUBLIC;

DO $$
BEGIN
 IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'oydp_app') THEN
  GRANT SELECT ON TABLE public.academy_tracks TO oydp_app;
  GRANT SELECT ON TABLE public.academy_lesson_versions TO oydp_app;
  GRANT SELECT ON TABLE public.academy_synthetic_exercises TO oydp_app;
  GRANT SELECT ON TABLE public.academy_audit_events TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.seed_academy_introductory_tracks(uuid) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.submit_academy_track(uuid, uuid) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.review_academy_track(uuid, uuid, text) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.release_academy_track(uuid, uuid) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.withdraw_academy_track(uuid, uuid, text) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.submit_academy_lesson(uuid, uuid) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.review_academy_lesson(uuid, uuid, text) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.release_academy_lesson(uuid, uuid) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.withdraw_academy_lesson(uuid, uuid, text) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.withdraw_academy_exercise(uuid, uuid, text) TO oydp_app;
  GRANT EXECUTE ON FUNCTION public.create_academy_lesson_version(uuid, uuid, text, text, text, text[], text, text, integer, text) TO oydp_app;
 END IF;
END $$;
REVOKE ALL ON FUNCTION public._academy_require_owner(uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION public._academy_require_writer(uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION public._academy_audit(uuid, text, text, uuid, uuid, uuid, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION public.reject_academy_editorial_rewrite() FROM PUBLIC;
