-- E07 SpatialLedger GIS Intelligence (E07.1 foundation + E07.2/E07.3).
-- Requires PostGIS on the active public schema. Not the PR #1 reference tree.
-- Overlays stay tenant-scoped, attributed, dated, and never title-certified.

CREATE EXTENSION IF NOT EXISTS postgis;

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
  'passport.share_created','passport.share_revoked','passport.manifest_signed','passport.share_retrieved',
  'passport.lifecycle_requested','passport.lifecycle_held','passport.lifecycle_completed',
  'passport.lifecycle_denied','passport.erasure_applied','passport.notification_recorded',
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
  'correction.requested','correction.approved','correction.rejected',
  'spatial.location_recorded','spatial.layer_imported','spatial.feature_recorded','spatial.export_recorded'));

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
      'passport.manifest_signed','passport.lifecycle_requested','passport.lifecycle_held',
      'passport.lifecycle_completed','passport.lifecycle_denied','passport.erasure_applied',
      'passport.notification_recorded',
      'evidence_request.opened','evidence_request.submitted','evidence_request.reviewed',
      'evidence_request.closed','evidence_request.cancelled',
      'correction.requested','correction.approved','correction.rejected',
      'spatial.location_recorded','spatial.layer_imported','spatial.feature_recorded','spatial.export_recorded',
      'case.opened','case.transitioned','case.closed','case.cancelled',
      'case_comment.recorded',
      'case_review.requested','case_review.completed','case_review.cancelled',
      'case_offer.submitted','case_offer.countered','case_offer.withdrawn','case_offer.accepted','case_offer.expired')
     AND target_subject IS NULL AND access_expires_at IS NULL AND claim_id IS NULL AND correction_id IS NULL
     AND document_id IS NULL AND identifier_id IS NULL AND review_id IS NULL AND consent_id IS NULL)
 OR (event_type IN ('invitation.created','invitation.accepted','invitation.rejected','invitation.revoked',
                   'passport.share_created','passport.share_revoked','passport.share_retrieved',
                   'case_participant.added','case_participant.activated','case_participant.revoked',
                   'case_participant.replaced','case_participant.expired')
     AND target_subject IS NOT NULL AND access_expires_at IS NULL AND claim_id IS NULL AND correction_id IS NULL
     AND document_id IS NULL AND identifier_id IS NULL AND review_id IS NULL AND consent_id IS NULL)
);

-- ---------------------------------------------------------------------------
-- Property geotag (approximate pin; never a surveyed cadastral boundary)
-- ---------------------------------------------------------------------------
CREATE TABLE public.property_locations (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 property_id uuid NOT NULL,
 epsg_srid integer NOT NULL CHECK (epsg_srid IN (4326, 32643, 32644)),
 geom geometry(Point) NOT NULL,
 uncertainty_meters numeric(12,3) NOT NULL CHECK (uncertainty_meters >= 0 AND uncertainty_meters <= 100000),
 recorded_by text NOT NULL CHECK (length(recorded_by) BETWEEN 1 AND 255),
 recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 notice text NOT NULL DEFAULT
  'Approximate property pin only. Not a surveyed cadastral boundary or title certificate.'
  CHECK (notice = 'Approximate property pin only. Not a surveyed cadastral boundary or title certificate.'),
 UNIQUE (tenant_id, property_id),
 UNIQUE (tenant_id, id),
 FOREIGN KEY (tenant_id, property_id) REFERENCES public.properties (tenant_id, id),
 CHECK (ST_SRID(geom) = epsg_srid),
 CHECK (GeometryType(geom) = 'POINT'),
 CHECK (ST_IsValid(geom))
);
CREATE INDEX property_locations_geom_idx ON public.property_locations USING GIST (geom);
ALTER TABLE public.property_locations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.property_locations FORCE ROW LEVEL SECURITY;
CREATE POLICY property_location_private_read ON public.property_locations FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND EXISTS (
  SELECT 1 FROM public.properties p
  WHERE p.tenant_id = property_locations.tenant_id AND p.id = property_locations.property_id)
);
REVOKE ALL ON public.property_locations FROM PUBLIC;

-- ---------------------------------------------------------------------------
-- Authorized dated layers
-- ---------------------------------------------------------------------------
CREATE TABLE public.spatial_layers (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 property_id uuid NOT NULL,
 name text NOT NULL CHECK (length(btrim(name)) BETWEEN 1 AND 200),
 layer_kind text NOT NULL CHECK (layer_kind IN ('jurisdiction_polygon','overlay_feature','amenity')),
 coverage_jurisdiction text NOT NULL CHECK (coverage_jurisdiction IN (
  'Bengaluru Urban','Bengaluru Rural','Hyderabad','Mysuru','Tumakuru','Ramanagara',
  'Kolar','Chikkaballapur','Mandya','Hassan')),
 epsg_srid integer NOT NULL CHECK (epsg_srid IN (4326, 32643, 32644)),
 source_name text NOT NULL CHECK (length(btrim(source_name)) BETWEEN 1 AND 200),
 source_id uuid,
 source_effective_date date NOT NULL,
 accuracy_limit text NOT NULL CHECK (length(btrim(accuracy_limit)) BETWEEN 1 AND 500),
 availability text NOT NULL DEFAULT 'available' CHECK (availability IN ('available','unavailable','withdrawn')),
 title_verified boolean NOT NULL DEFAULT false CHECK (title_verified = false),
 created_by text NOT NULL CHECK (length(created_by) BETWEEN 1 AND 255),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE (tenant_id, id),
 UNIQUE (tenant_id, property_id, id),
 FOREIGN KEY (tenant_id, property_id) REFERENCES public.properties (tenant_id, id),
 FOREIGN KEY (tenant_id, source_id) REFERENCES public.evidence_sources (tenant_id, id)
);
CREATE INDEX spatial_layers_page_idx
 ON public.spatial_layers (tenant_id, property_id, created_at DESC, id DESC);
ALTER TABLE public.spatial_layers ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.spatial_layers FORCE ROW LEVEL SECURITY;
CREATE POLICY spatial_layer_private_read ON public.spatial_layers FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND availability = 'available'
 AND source_name IS NOT NULL
 AND source_effective_date IS NOT NULL
 AND accuracy_limit IS NOT NULL
 AND epsg_srid IS NOT NULL
 AND EXISTS (
  SELECT 1 FROM public.properties p
  WHERE p.tenant_id = spatial_layers.tenant_id AND p.id = spatial_layers.property_id)
 AND (
  source_id IS NULL
  OR EXISTS (
   SELECT 1 FROM public.evidence_sources s
   WHERE s.tenant_id = spatial_layers.tenant_id
     AND s.id = spatial_layers.source_id
     AND s.withdrawn_at IS NULL)
 )
);
REVOKE ALL ON public.spatial_layers FROM PUBLIC;

CREATE TABLE public.spatial_features (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 layer_id uuid NOT NULL,
 property_id uuid NOT NULL,
 name text NOT NULL CHECK (length(btrim(name)) BETWEEN 1 AND 200),
 geom geometry NOT NULL,
 created_by text NOT NULL CHECK (length(created_by) BETWEEN 1 AND 255),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE (tenant_id, id),
 UNIQUE (tenant_id, layer_id, id),
 FOREIGN KEY (tenant_id, property_id, layer_id)
  REFERENCES public.spatial_layers (tenant_id, property_id, id),
 CHECK (GeometryType(geom) IN ('POLYGON','POINT')),
 CHECK (ST_IsValid(geom)),
 CHECK (NOT ST_IsEmpty(geom))
);
CREATE INDEX spatial_features_geom_idx ON public.spatial_features USING GIST (geom);
CREATE INDEX spatial_features_layer_idx
 ON public.spatial_features (tenant_id, layer_id, created_at DESC, id DESC);
ALTER TABLE public.spatial_features ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.spatial_features FORCE ROW LEVEL SECURITY;
CREATE POLICY spatial_feature_private_read ON public.spatial_features FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND EXISTS (
  SELECT 1 FROM public.spatial_layers l
  WHERE l.tenant_id = spatial_features.tenant_id AND l.id = spatial_features.layer_id)
);
REVOKE ALL ON public.spatial_features FROM PUBLIC;

CREATE TABLE public.spatial_exports (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id uuid NOT NULL,
 property_id uuid NOT NULL,
 layer_id uuid,
 exported_by text NOT NULL CHECK (length(exported_by) BETWEEN 1 AND 255),
 exported_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 payload_digest bytea NOT NULL CHECK (octet_length(payload_digest) = 32),
 notice text NOT NULL DEFAULT
  'Permissioned spatial export only. Not cached across tenants. Not a title certificate.'
  CHECK (notice = 'Permissioned spatial export only. Not cached across tenants. Not a title certificate.'),
 UNIQUE (tenant_id, id),
 FOREIGN KEY (tenant_id, property_id) REFERENCES public.properties (tenant_id, id),
 FOREIGN KEY (tenant_id, property_id, layer_id)
  REFERENCES public.spatial_layers (tenant_id, property_id, id)
);
CREATE INDEX spatial_exports_page_idx
 ON public.spatial_exports (tenant_id, property_id, exported_at DESC, id DESC);
ALTER TABLE public.spatial_exports ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.spatial_exports FORCE ROW LEVEL SECURITY;
CREATE POLICY spatial_export_private_read ON public.spatial_exports FOR SELECT USING (
 tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
 AND EXISTS (
  SELECT 1 FROM public.properties p
  WHERE p.tenant_id = spatial_exports.tenant_id AND p.id = spatial_exports.property_id)
);
REVOKE ALL ON public.spatial_exports FROM PUBLIC;

CREATE FUNCTION public.reject_spatial_rewrite()
 RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 RAISE EXCEPTION 'SpatialLedger rows are append-only except controlled helpers' USING ERRCODE = '42501';
END $$;

-- property_locations may be replaced only by record_property_location (no direct DML grants).
CREATE TRIGGER spatial_layers_no_rewrite
 BEFORE UPDATE OR DELETE ON public.spatial_layers
 FOR EACH ROW EXECUTE FUNCTION public.reject_spatial_rewrite();
CREATE TRIGGER spatial_features_no_rewrite
 BEFORE UPDATE OR DELETE ON public.spatial_features
 FOR EACH ROW EXECUTE FUNCTION public.reject_spatial_rewrite();
CREATE TRIGGER spatial_exports_no_rewrite
 BEFORE UPDATE OR DELETE ON public.spatial_exports
 FOR EACH ROW EXECUTE FUNCTION public.reject_spatial_rewrite();

CREATE FUNCTION public._actor_can_edit_spatial(t uuid, property_id uuid)
 RETURNS boolean LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 role text;
BEGIN
 IF actor IS NULL OR nullif(current_setting('app.tenant_id', true), '')::uuid IS DISTINCT FROM t THEN
  RETURN false;
 END IF;
 SELECT m.role INTO role FROM public.tenant_memberships m
  WHERE m.tenant_id = t AND m.subject_id = actor;
 IF role IS NULL OR role NOT IN ('owner','editor') THEN
  RETURN false;
 END IF;
 RETURN public.actor_can_edit_property(t, property_id);
END $$;
REVOKE ALL ON FUNCTION public._actor_can_edit_spatial(uuid, uuid) FROM PUBLIC;

CREATE FUNCTION public._readable_spatial_property(t uuid, property_id uuid)
 RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
 SELECT EXISTS (
  SELECT 1
  FROM public.properties p
  JOIN public.tenant_memberships m ON m.tenant_id = p.tenant_id
  WHERE p.tenant_id = t AND p.id = property_id
    AND t = nullif(current_setting('app.tenant_id', true), '')::uuid
    AND m.subject_id = nullif(current_setting('app.subject_id', true), '')
    AND (p.created_by = m.subject_id OR EXISTS (
      SELECT 1 FROM public.property_read_grants g
      WHERE g.tenant_id = t AND g.property_id = p.id AND g.subject_id = m.subject_id
        AND NOT g.revoked AND g.expires_at > clock_timestamp()
    ) OR EXISTS (
      SELECT 1 FROM public.property_write_grants g
      WHERE g.tenant_id = t AND g.property_id = p.id AND g.subject_id = m.subject_id
        AND NOT g.revoked AND g.expires_at > clock_timestamp()
    ))
 );
$$;
REVOKE ALL ON FUNCTION public._readable_spatial_property(uuid, uuid) FROM PUBLIC;

CREATE FUNCTION public.record_property_location(
 t uuid, p_property_id uuid, srid integer, ewkt text, uncertainty numeric)
 RETURNS TABLE (
  id uuid, tenant_id uuid, property_id uuid, epsg_srid integer,
  longitude double precision, latitude double precision,
  uncertainty_meters numeric, recorded_by text, recorded_at timestamptz, notice text
 ) LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp AS $$
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 g geometry;
 new_id uuid;
BEGIN
 IF actor IS NULL OR nullif(current_setting('app.tenant_id', true), '')::uuid IS DISTINCT FROM t THEN
  RAISE EXCEPTION 'Invalid request' USING ERRCODE = '22023';
 END IF;
 IF srid NOT IN (4326, 32643, 32644) THEN
  RAISE EXCEPTION 'Unsupported CRS' USING ERRCODE = '22023';
 END IF;
 IF NOT public._actor_can_edit_spatial(t, p_property_id) THEN
  RAISE EXCEPTION 'Not found' USING ERRCODE = 'P0002';
 END IF;
 BEGIN
  g := ST_GeomFromEWKT(ewkt);
 EXCEPTION WHEN others THEN
  RAISE EXCEPTION 'Invalid geometry' USING ERRCODE = '22023';
 END;
 IF GeometryType(g) <> 'POINT' OR NOT ST_IsValid(g) OR ST_SRID(g) <> srid THEN
  RAISE EXCEPTION 'Invalid geometry' USING ERRCODE = '22023';
 END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended(t::text || '/location/' || p_property_id::text, 0));
 DELETE FROM public.property_locations pl
  WHERE pl.tenant_id = t AND pl.property_id = p_property_id;
 INSERT INTO public.property_locations (
  tenant_id, property_id, epsg_srid, geom, uncertainty_meters, recorded_by)
 VALUES (t, p_property_id, srid, g, uncertainty, actor)
 RETURNING public.property_locations.id INTO new_id;
 INSERT INTO public.property_audit_events (
  tenant_id, property_id, event_type, actor_subject)
 VALUES (t, p_property_id, 'spatial.location_recorded', actor);
 RETURN QUERY
  SELECT pl.id, pl.tenant_id, pl.property_id, pl.epsg_srid,
         ST_X(pl.geom), ST_Y(pl.geom), pl.uncertainty_meters, pl.recorded_by, pl.recorded_at, pl.notice
  FROM public.property_locations pl WHERE pl.id = new_id;
END $$;
REVOKE ALL ON FUNCTION public.record_property_location(uuid, uuid, integer, text, numeric) FROM PUBLIC;

CREATE FUNCTION public.import_spatial_layer(
 t uuid, property_id uuid, layer_name text, kind text, coverage text,
 srid integer, source_name text, source uuid, effective_date date, accuracy text)
 RETURNS public.spatial_layers
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp AS $$
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 row public.spatial_layers;
BEGIN
 IF actor IS NULL OR nullif(current_setting('app.tenant_id', true), '')::uuid IS DISTINCT FROM t THEN
  RAISE EXCEPTION 'Invalid request' USING ERRCODE = '22023';
 END IF;
 IF NOT public._actor_can_edit_spatial(t, property_id) THEN
  RAISE EXCEPTION 'Not found' USING ERRCODE = 'P0002';
 END IF;
 IF coverage NOT IN (
  'Bengaluru Urban','Bengaluru Rural','Hyderabad','Mysuru','Tumakuru','Ramanagara',
  'Kolar','Chikkaballapur','Mandya','Hassan') THEN
  RAISE EXCEPTION 'Unsupported spatial coverage jurisdiction' USING ERRCODE = '22023';
 END IF;
 IF srid NOT IN (4326, 32643, 32644) THEN
  RAISE EXCEPTION 'Unsupported CRS' USING ERRCODE = '22023';
 END IF;
 IF kind NOT IN ('jurisdiction_polygon','overlay_feature','amenity') THEN
  RAISE EXCEPTION 'Invalid spatial layer' USING ERRCODE = '22023';
 END IF;
 IF btrim(source_name) = '' OR btrim(accuracy) = '' OR effective_date IS NULL THEN
  RAISE EXCEPTION 'Missing spatial source metadata' USING ERRCODE = '22023';
 END IF;
 IF source IS NOT NULL THEN
  PERFORM 1 FROM public.evidence_sources s
   WHERE s.tenant_id = t AND s.id = source AND s.withdrawn_at IS NULL FOR SHARE;
  IF NOT FOUND THEN
   RAISE EXCEPTION 'Missing spatial source metadata' USING ERRCODE = '22023';
  END IF;
 END IF;
 INSERT INTO public.spatial_layers (
  tenant_id, property_id, name, layer_kind, coverage_jurisdiction, epsg_srid,
  source_name, source_id, source_effective_date, accuracy_limit, created_by)
 VALUES (
  t, property_id, btrim(layer_name), kind, coverage, srid,
  btrim(source_name), source, effective_date, btrim(accuracy), actor)
 RETURNING * INTO row;
 INSERT INTO public.property_audit_events (
  tenant_id, property_id, event_type, actor_subject)
 VALUES (t, property_id, 'spatial.layer_imported', actor);
 RETURN row;
END $$;
REVOKE ALL ON FUNCTION public.import_spatial_layer(uuid, uuid, text, text, text, integer, text, uuid, date, text) FROM PUBLIC;

CREATE FUNCTION public.record_spatial_feature(
 t uuid, p_property_id uuid, layer uuid, feature_name text, ewkt text)
 RETURNS TABLE (
  id uuid, tenant_id uuid, layer_id uuid, property_id uuid, name text,
  geojson jsonb, epsg_srid integer, created_by text, created_at timestamptz
 ) LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp AS $$
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 layer_row public.spatial_layers;
 g geometry;
 new_id uuid;
BEGIN
 IF actor IS NULL OR nullif(current_setting('app.tenant_id', true), '')::uuid IS DISTINCT FROM t THEN
  RAISE EXCEPTION 'Invalid request' USING ERRCODE = '22023';
 END IF;
 IF NOT public._actor_can_edit_spatial(t, p_property_id) THEN
  RAISE EXCEPTION 'Not found' USING ERRCODE = 'P0002';
 END IF;
 SELECT * INTO layer_row FROM public.spatial_layers l
  WHERE l.tenant_id = t AND l.property_id = p_property_id AND l.id = layer
  FOR UPDATE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'Not found' USING ERRCODE = 'P0002';
 END IF;
 IF layer_row.availability <> 'available' THEN
  RAISE EXCEPTION 'Spatial layer unavailable' USING ERRCODE = '22023';
 END IF;
 BEGIN
  g := ST_GeomFromEWKT(ewkt);
 EXCEPTION WHEN others THEN
  RAISE EXCEPTION 'Invalid geometry' USING ERRCODE = '22023';
 END;
 IF ST_SRID(g) <> layer_row.epsg_srid THEN
  RAISE EXCEPTION 'CRS mismatch' USING ERRCODE = '22023';
 END IF;
 IF NOT ST_IsValid(g) OR ST_IsEmpty(g) THEN
  RAISE EXCEPTION 'Invalid geometry' USING ERRCODE = '22023';
 END IF;
 IF layer_row.layer_kind = 'jurisdiction_polygon' AND GeometryType(g) <> 'POLYGON' THEN
  RAISE EXCEPTION 'Invalid geometry' USING ERRCODE = '22023';
 END IF;
 IF GeometryType(g) NOT IN ('POLYGON','POINT') THEN
  RAISE EXCEPTION 'Invalid geometry' USING ERRCODE = '22023';
 END IF;
 INSERT INTO public.spatial_features (
  tenant_id, layer_id, property_id, name, geom, created_by)
 VALUES (t, layer, p_property_id, btrim(feature_name), g, actor)
 RETURNING public.spatial_features.id INTO new_id;
 INSERT INTO public.property_audit_events (
  tenant_id, property_id, event_type, actor_subject)
 VALUES (t, p_property_id, 'spatial.feature_recorded', actor);
 RETURN QUERY
  SELECT f.id, f.tenant_id, f.layer_id, f.property_id, f.name,
         ST_AsGeoJSON(f.geom)::jsonb, layer_row.epsg_srid, f.created_by, f.created_at
  FROM public.spatial_features f WHERE f.id = new_id;
END $$;
REVOKE ALL ON FUNCTION public.record_spatial_feature(uuid, uuid, uuid, text, text) FROM PUBLIC;

CREATE FUNCTION public.match_property_jurisdiction(
 t uuid, property_id uuid, layer uuid DEFAULT NULL)
 RETURNS TABLE (
  match_result text, reason text, layer_id uuid, feature_id uuid, feature_name text,
  source_name text, source_effective_date date, accuracy_limit text, availability text,
  epsg_srid integer, source_limitations text
 ) LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp AS $$
DECLARE
 loc public.property_locations;
 layer_row public.spatial_layers;
 overlap_count integer;
 boundary_count integer;
 chosen_feature uuid;
 chosen_name text;
BEGIN
 IF nullif(current_setting('app.tenant_id', true), '')::uuid IS DISTINCT FROM t THEN
  RAISE EXCEPTION 'Invalid request' USING ERRCODE = '22023';
 END IF;
 IF NOT public._readable_spatial_property(t, property_id) THEN
  RAISE EXCEPTION 'Not found' USING ERRCODE = 'P0002';
 END IF;
 SELECT * INTO loc FROM public.property_locations pl
  WHERE pl.tenant_id = t AND pl.property_id = match_property_jurisdiction.property_id;
 IF NOT FOUND THEN
  match_result := 'unknown'; reason := 'missing_location';
  source_limitations := 'Spatial results are OYDP-held overlays with disclosed source limits. Not a cadastral certificate, government registry extract, or title verification.';
  RETURN NEXT; RETURN;
 END IF;
 SELECT * INTO layer_row FROM public.spatial_layers l
  WHERE l.tenant_id = t
    AND l.property_id = match_property_jurisdiction.property_id
    AND l.layer_kind = 'jurisdiction_polygon'
    AND l.availability = 'available'
    AND (layer IS NULL OR l.id = layer)
  ORDER BY l.created_at DESC, l.id DESC
  LIMIT 1;
 IF NOT FOUND THEN
  match_result := 'unknown'; reason := 'missing_sources';
  source_limitations := 'Spatial results are OYDP-held overlays with disclosed source limits. Not a cadastral certificate, government registry extract, or title verification.';
  RETURN NEXT; RETURN;
 END IF;
 IF layer_row.source_name IS NULL OR layer_row.source_effective_date IS NULL
    OR layer_row.accuracy_limit IS NULL OR layer_row.epsg_srid IS NULL THEN
  match_result := 'unknown'; reason := 'missing_sources'; layer_id := layer_row.id;
  availability := layer_row.availability; epsg_srid := layer_row.epsg_srid;
  source_limitations := 'Spatial results are OYDP-held overlays with disclosed source limits. Not a cadastral certificate, government registry extract, or title verification.';
  RETURN NEXT; RETURN;
 END IF;
 IF loc.epsg_srid <> layer_row.epsg_srid THEN
  match_result := 'unknown'; reason := 'crs_mismatch'; layer_id := layer_row.id;
  source_name := layer_row.source_name; source_effective_date := layer_row.source_effective_date;
  accuracy_limit := layer_row.accuracy_limit; availability := layer_row.availability;
  epsg_srid := layer_row.epsg_srid;
  source_limitations := 'Spatial results are OYDP-held overlays with disclosed source limits. Not a cadastral certificate, government registry extract, or title verification.';
  RETURN NEXT; RETURN;
 END IF;
 SELECT count(*) FILTER (WHERE ST_Contains(f.geom, loc.geom)),
        count(*) FILTER (WHERE ST_Touches(f.geom, loc.geom))
   INTO overlap_count, boundary_count
 FROM public.spatial_features f
 WHERE f.tenant_id = t AND f.layer_id = layer_row.id AND GeometryType(f.geom) = 'POLYGON';
 layer_id := layer_row.id;
 source_name := layer_row.source_name;
 source_effective_date := layer_row.source_effective_date;
 accuracy_limit := layer_row.accuracy_limit;
 availability := layer_row.availability;
 epsg_srid := layer_row.epsg_srid;
 source_limitations := 'Spatial results are OYDP-held overlays with disclosed source limits. Not a cadastral certificate, government registry extract, or title verification.';
 IF overlap_count > 1 OR (overlap_count = 0 AND boundary_count > 1) THEN
  match_result := 'unknown'; reason := 'boundary_ambiguity'; RETURN NEXT; RETURN;
 END IF;
 IF overlap_count = 1 THEN
  SELECT f.id, f.name INTO chosen_feature, chosen_name
  FROM public.spatial_features f
  WHERE f.tenant_id = t AND f.layer_id = layer_row.id AND ST_Contains(f.geom, loc.geom)
  ORDER BY f.id ASC
  LIMIT 1;
  match_result := 'overlap'; reason := 'interior'; feature_id := chosen_feature; feature_name := chosen_name;
  RETURN NEXT; RETURN;
 END IF;
 IF boundary_count = 1 THEN
  SELECT f.id, f.name INTO chosen_feature, chosen_name
  FROM public.spatial_features f
  WHERE f.tenant_id = t AND f.layer_id = layer_row.id AND ST_Touches(f.geom, loc.geom)
  ORDER BY f.id ASC
  LIMIT 1;
  match_result := 'boundary'; reason := 'boundary'; feature_id := chosen_feature; feature_name := chosen_name;
  RETURN NEXT; RETURN;
 END IF;
 match_result := 'unknown'; reason := 'outside'; RETURN NEXT;
END $$;
REVOKE ALL ON FUNCTION public.match_property_jurisdiction(uuid, uuid, uuid) FROM PUBLIC;

CREATE FUNCTION public.property_spatial_proximity(
 t uuid, property_id uuid, radius_meters numeric, method text, layer uuid DEFAULT NULL)
 RETURNS TABLE (
  feature_id uuid, layer_id uuid, feature_name text, layer_name text, layer_kind text,
  distance_meters numeric, distance_units text, distance_method text,
  source_name text, source_effective_date date, accuracy_limit text, availability text,
  epsg_srid integer, source_limitations text
 ) LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp AS $$
DECLARE
 loc public.property_locations;
 expected_srid integer;
BEGIN
 IF nullif(current_setting('app.tenant_id', true), '')::uuid IS DISTINCT FROM t THEN
  RAISE EXCEPTION 'Invalid request' USING ERRCODE = '22023';
 END IF;
 IF radius_meters IS NULL OR radius_meters < 0 OR radius_meters > 100000 THEN
  RAISE EXCEPTION 'Invalid proximity radius' USING ERRCODE = '22023';
 END IF;
 IF method NOT IN ('geodesic_wgs84','projected_epsg_32643','projected_epsg_32644') THEN
  RAISE EXCEPTION 'Unsupported distance method' USING ERRCODE = '22023';
 END IF;
 IF NOT public._readable_spatial_property(t, property_id) THEN
  RAISE EXCEPTION 'Not found' USING ERRCODE = 'P0002';
 END IF;
 SELECT * INTO loc FROM public.property_locations pl
  WHERE pl.tenant_id = t AND pl.property_id = property_spatial_proximity.property_id;
 IF NOT FOUND THEN
  RETURN;
 END IF;
 expected_srid := CASE method
  WHEN 'geodesic_wgs84' THEN 4326
  WHEN 'projected_epsg_32643' THEN 32643
  ELSE 32644 END;
 IF loc.epsg_srid <> expected_srid THEN
  RAISE EXCEPTION 'CRS mismatch' USING ERRCODE = '22023';
 END IF;
 RETURN QUERY
 SELECT f.id, l.id, f.name, l.name, l.layer_kind,
        CASE
          WHEN method = 'geodesic_wgs84' THEN
            ST_Distance(loc.geom::geography, f.geom::geography)::numeric
          ELSE ST_Distance(loc.geom, f.geom)::numeric
        END AS distance_meters,
        'meters'::text,
        method,
        l.source_name, l.source_effective_date, l.accuracy_limit, l.availability, l.epsg_srid,
        'Spatial results are OYDP-held overlays with disclosed source limits. Not a cadastral certificate, government registry extract, or title verification.'::text
 FROM public.spatial_features f
 JOIN public.spatial_layers l
   ON l.tenant_id = f.tenant_id AND l.id = f.layer_id AND l.property_id = f.property_id
 WHERE f.tenant_id = t
   AND l.property_id = property_spatial_proximity.property_id
   AND l.availability = 'available'
   AND l.epsg_srid = expected_srid
   AND (layer IS NULL OR l.id = layer)
   AND CASE
         WHEN method = 'geodesic_wgs84' THEN
           ST_DWithin(loc.geom::geography, f.geom::geography, radius_meters)
         ELSE ST_DWithin(loc.geom, f.geom, radius_meters)
       END
 ORDER BY distance_meters ASC, f.id ASC;
END $$;
REVOKE ALL ON FUNCTION public.property_spatial_proximity(uuid, uuid, numeric, text, uuid) FROM PUBLIC;

CREATE FUNCTION public.record_spatial_export(
 t uuid, property_id uuid, layer uuid, digest bytea)
 RETURNS public.spatial_exports
 LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp AS $$
DECLARE
 actor text := nullif(current_setting('app.subject_id', true), '');
 row public.spatial_exports;
BEGIN
 IF actor IS NULL OR nullif(current_setting('app.tenant_id', true), '')::uuid IS DISTINCT FROM t THEN
  RAISE EXCEPTION 'Invalid request' USING ERRCODE = '22023';
 END IF;
 IF NOT public._readable_spatial_property(t, property_id) THEN
  RAISE EXCEPTION 'Not found' USING ERRCODE = 'P0002';
 END IF;
 IF octet_length(digest) <> 32 THEN
  RAISE EXCEPTION 'Invalid request' USING ERRCODE = '22023';
 END IF;
 IF layer IS NOT NULL THEN
  PERFORM 1 FROM public.spatial_layers l
   WHERE l.tenant_id = t AND l.property_id = record_spatial_export.property_id AND l.id = layer;
  IF NOT FOUND THEN
   RAISE EXCEPTION 'Not found' USING ERRCODE = 'P0002';
  END IF;
 END IF;
 INSERT INTO public.spatial_exports (
  tenant_id, property_id, layer_id, exported_by, payload_digest)
 VALUES (t, property_id, layer, actor, digest)
 RETURNING * INTO row;
 INSERT INTO public.property_audit_events (
  tenant_id, property_id, event_type, actor_subject)
 VALUES (t, property_id, 'spatial.export_recorded', actor);
 RETURN row;
END $$;
REVOKE ALL ON FUNCTION public.record_spatial_export(uuid, uuid, uuid, bytea) FROM PUBLIC;
