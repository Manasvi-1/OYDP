"""E07 SpatialLedger HTTP surface — jurisdiction, proximity, and map workspace."""

import hashlib
import json
from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from fastapi import Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from app.spatial import (
    SOURCE_LIMITATION,
    SPATIAL_NOTICE,
    SpatialValidationError,
    assert_coverage_jurisdiction,
    assert_distance_method,
    assert_srid,
    geometry_to_ewkt,
    validate_geojson_geometry,
)


def register_spatial_routes(app, *, deps: dict[str, Any]) -> None:
    authorized_db = deps['authorized_db']
    require_mfa = deps['require_mfa']
    require_writer_role = deps['require_writer_role']
    readable_property = deps['readable_property']
    call_trusted = deps['call_trusted']
    tenant_expr = deps['tenant_expr']
    page_result = deps['page_result']
    cursor_context = deps['cursor_context']

    class GeoJSONGeometry(BaseModel):
        model_config = ConfigDict(extra='forbid')
        type: Literal['Point', 'Polygon']
        coordinates: list[Any]

    class PropertyLocationCreate(BaseModel):
        model_config = ConfigDict(extra='forbid')
        epsg_srid: int
        geometry: GeoJSONGeometry
        uncertainty_meters: float = Field(ge=0, le=100000)

    class PropertyLocationRecord(BaseModel):
        id: UUID
        tenant_id: UUID
        property_id: UUID
        epsg_srid: int
        longitude: float
        latitude: float
        uncertainty_meters: float
        recorded_by: str
        recorded_at: datetime
        notice: Literal[
            'Approximate property pin only. Not a surveyed cadastral boundary or title certificate.'
        ]
        title_verified: Literal[False] = False
        source_limitations: Literal[SOURCE_LIMITATION] = SOURCE_LIMITATION

    class SpatialLayerCreate(BaseModel):
        model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
        name: str = Field(min_length=1, max_length=200)
        layer_kind: Literal['jurisdiction_polygon', 'overlay_feature', 'amenity']
        coverage_jurisdiction: str = Field(min_length=1, max_length=100)
        epsg_srid: int
        source_name: str = Field(min_length=1, max_length=200)
        source_id: UUID | None = None
        source_effective_date: date
        accuracy_limit: str = Field(min_length=1, max_length=500)
        rights_attested: bool = Field(strict=True)

    class SpatialLayerRecord(BaseModel):
        id: UUID
        tenant_id: UUID
        property_id: UUID
        name: str
        layer_kind: Literal['jurisdiction_polygon', 'overlay_feature', 'amenity']
        coverage_jurisdiction: str
        epsg_srid: int
        source_name: str
        source_id: UUID | None
        source_effective_date: date
        accuracy_limit: str
        availability: Literal['available', 'unavailable', 'withdrawn']
        rights_attested: Literal[True]
        title_verified: Literal[False]
        created_by: str
        created_at: datetime
        source_limitations: Literal[SOURCE_LIMITATION] = SOURCE_LIMITATION
        notice: Literal[SPATIAL_NOTICE] = SPATIAL_NOTICE

    class SpatialLayerPage(BaseModel):
        items: list[SpatialLayerRecord]
        next_cursor: str | None
        notice: Literal[SPATIAL_NOTICE] = SPATIAL_NOTICE

    class SpatialFeatureCreate(BaseModel):
        model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
        name: str = Field(min_length=1, max_length=200)
        geometry: GeoJSONGeometry

    class SpatialFeatureRecord(BaseModel):
        id: UUID
        tenant_id: UUID
        layer_id: UUID
        property_id: UUID
        name: str
        geometry: dict[str, Any]
        epsg_srid: int
        created_by: str
        created_at: datetime
        title_verified: Literal[False] = False
        source_limitations: Literal[SOURCE_LIMITATION] = SOURCE_LIMITATION

    class JurisdictionMatch(BaseModel):
        property_id: UUID
        match_result: Literal['overlap', 'boundary', 'unknown']
        reason: str
        layer_id: UUID | None = None
        feature_id: UUID | None = None
        feature_name: str | None = None
        source_name: str | None = None
        source_effective_date: date | None = None
        accuracy_limit: str | None = None
        availability: str | None = None
        epsg_srid: int | None = None
        title_verified: Literal[False] = False
        source_limitations: Literal[SOURCE_LIMITATION] = SOURCE_LIMITATION
        notice: Literal[SPATIAL_NOTICE] = SPATIAL_NOTICE

    class ProximityFeature(BaseModel):
        feature_id: UUID
        layer_id: UUID
        feature_name: str
        layer_name: str
        layer_kind: str
        distance_meters: float
        longitude: float
        latitude: float
        distance_units: Literal['meters']
        distance_method: str
        source_name: str
        source_effective_date: date
        accuracy_limit: str
        availability: str
        epsg_srid: int
        source_limitations: Literal[SOURCE_LIMITATION] = SOURCE_LIMITATION

    class ProximityPage(BaseModel):
        property_id: UUID
        radius_meters: float
        distance_units: Literal['meters']
        distance_method: str
        items: list[ProximityFeature]
        title_verified: Literal[False] = False
        source_limitations: Literal[SOURCE_LIMITATION] = SOURCE_LIMITATION
        notice: Literal[SPATIAL_NOTICE] = SPATIAL_NOTICE

    class MapWorkspace(BaseModel):
        property_id: UUID
        location: PropertyLocationRecord | None
        layers: list[SpatialLayerRecord]
        jurisdiction: JurisdictionMatch
        nearby: list[ProximityFeature]
        title_verified: Literal[False] = False
        cache_allowed: Literal[False] = False
        source_limitations: Literal[SOURCE_LIMITATION] = SOURCE_LIMITATION
        notice: Literal[SPATIAL_NOTICE] = SPATIAL_NOTICE

    class SpatialExportCreate(BaseModel):
        model_config = ConfigDict(extra='forbid')
        layer_id: UUID | None = None
        radius_meters: float = Field(default=500, ge=0, le=100000)
        distance_method: Literal[
            'geodesic_wgs84', 'projected_epsg_32643', 'projected_epsg_32644'
        ] = 'geodesic_wgs84'

    class SpatialExportRecord(BaseModel):
        id: UUID
        tenant_id: UUID
        property_id: UUID
        layer_id: UUID | None
        exported_by: str
        exported_at: datetime
        payload_digest: str
        workspace: MapWorkspace
        notice: Literal[
            'Permissioned spatial export only. Not cached across tenants. Not a title certificate.'
        ]
        cache_allowed: Literal[False] = False
        title_verified: Literal[False] = False
        source_limitations: Literal[SOURCE_LIMITATION] = SOURCE_LIMITATION

    def present_layer(row) -> dict[str, Any]:
        return {
            'id': row['id'],
            'tenant_id': row['tenant_id'],
            'property_id': row['property_id'],
            'name': row['name'],
            'layer_kind': row['layer_kind'],
            'coverage_jurisdiction': row['coverage_jurisdiction'],
            'epsg_srid': row['epsg_srid'],
            'source_name': row['source_name'],
            'source_id': row['source_id'],
            'rights_attested': row['rights_attested'],
            'source_effective_date': row['source_effective_date'],
            'accuracy_limit': row['accuracy_limit'],
            'availability': row['availability'],
            'title_verified': False,
            'created_by': row['created_by'],
            'created_at': row['created_at'],
            'source_limitations': SOURCE_LIMITATION,
            'notice': SPATIAL_NOTICE,
        }

    def present_location(row) -> dict[str, Any]:
        return {
            'id': row['id'],
            'tenant_id': row['tenant_id'],
            'property_id': row['property_id'],
            'epsg_srid': row['epsg_srid'],
            'longitude': float(row['longitude']),
            'latitude': float(row['latitude']),
            'uncertainty_meters': float(row['uncertainty_meters']),
            'recorded_by': row['recorded_by'],
            'recorded_at': row['recorded_at'],
            'notice': row['notice'],
            'title_verified': False,
            'source_limitations': SOURCE_LIMITATION,
        }

    def present_match(property_id: UUID, row) -> dict[str, Any]:
        return {
            'property_id': property_id,
            'match_result': row['match_result'],
            'reason': row['reason'],
            'layer_id': row.get('layer_id'),
            'feature_id': row.get('feature_id'),
            'feature_name': row.get('feature_name'),
            'source_name': row.get('source_name'),
            'source_effective_date': row.get('source_effective_date'),
            'accuracy_limit': row.get('accuracy_limit'),
            'availability': row.get('availability'),
            'epsg_srid': row.get('epsg_srid'),
            'title_verified': False,
            'source_limitations': SOURCE_LIMITATION,
            'notice': SPATIAL_NOTICE,
        }

    def present_nearby(row) -> dict[str, Any]:
        return {
            'feature_id': row['feature_id'],
            'layer_id': row['layer_id'],
            'feature_name': row['feature_name'],
            'layer_name': row['layer_name'],
            'layer_kind': row['layer_kind'],
            'distance_meters': float(row['distance_meters']),
            'longitude': row['longitude'],
            'latitude': row['latitude'],
            'distance_units': 'meters',
            'distance_method': row['distance_method'],
            'source_name': row['source_name'],
            'source_effective_date': row['source_effective_date'],
            'accuracy_limit': row['accuracy_limit'],
            'availability': row['availability'],
            'epsg_srid': row['epsg_srid'],
            'source_limitations': SOURCE_LIMITATION,
        }

    def load_location(conn, property_id: UUID):
        return conn.execute(
            f"""SELECT id, tenant_id, property_id, epsg_srid,
                       ST_X(ST_Transform(geom, 4326)) AS longitude,
                       ST_Y(ST_Transform(geom, 4326)) AS latitude,
                       uncertainty_meters, recorded_by, recorded_at, notice
                  FROM property_locations
                 WHERE property_id=%s AND tenant_id={tenant_expr}""",
            (property_id,),
        ).fetchone()

    def load_layers(conn, property_id: UUID) -> list[dict[str, Any]]:
        rows = conn.execute(
            f"""SELECT * FROM spatial_layers
                 WHERE property_id=%s AND tenant_id={tenant_expr}
                 ORDER BY created_at DESC, id DESC""",
            (property_id,),
        ).fetchall()
        return [present_layer(row) for row in rows]

    def load_match(conn, property_id: UUID, layer_id: UUID | None = None):
        row = call_trusted(
            conn,
            f"""SELECT * FROM public.match_property_jurisdiction({tenant_expr}, %s, %s)""",
            (property_id, layer_id),
        )
        return present_match(property_id, row)

    def load_proximity(
        conn,
        property_id: UUID,
        radius_meters: float,
        method: str,
        layer_id: UUID | None = None,
    ) -> list[dict[str, Any]]:
        rows = conn.execute(
            f"""SELECT * FROM public.property_spatial_proximity({tenant_expr}, %s, %s::numeric, %s, %s)""",
            (property_id, radius_meters, method, layer_id),
        ).fetchall()
        return [present_nearby(row) for row in rows]

    def build_workspace(
        conn,
        property_id: UUID,
        *,
        radius_meters: float = 500,
        distance_method: str = 'geodesic_wgs84',
        layer_id: UUID | None = None,
    ) -> dict[str, Any]:
        location = load_location(conn, property_id)
        method = distance_method
        if location is not None:
            try:
                method = assert_distance_method(distance_method, int(location['epsg_srid']))
            except SpatialValidationError as exc:
                raise HTTPException(422, str(exc)) from None
        nearby: list[dict[str, Any]] = []
        if location is not None:
            try:
                nearby = load_proximity(conn, property_id, radius_meters, method, layer_id)
            except HTTPException as exc:
                if exc.status_code != 422:
                    raise
                nearby = []
        return {
            'property_id': property_id,
            'location': present_location(location) if location else None,
            'layers': load_layers(conn, property_id),
            'jurisdiction': load_match(conn, property_id, layer_id),
            'nearby': nearby,
            'title_verified': False,
            'cache_allowed': False,
            'source_limitations': SOURCE_LIMITATION,
            'notice': SPATIAL_NOTICE,
        }

    @app.put(
        '/v1/properties/{property_id}/spatial/location',
        status_code=200,
        response_model=PropertyLocationRecord,
    )
    def upsert_property_location(
        property_id: UUID,
        payload: PropertyLocationCreate,
        access=Depends(authorized_db, scope='function'),
        mfa=Depends(require_mfa),
    ):
        conn, role = access
        require_writer_role(role)
        readable_property(conn, property_id)
        try:
            srid = assert_srid(payload.epsg_srid)
            geometry = validate_geojson_geometry(payload.geometry.model_dump(), srid=srid)
            if geometry['type'] != 'Point':
                raise SpatialValidationError('Property location must be a Point')
            ewkt = geometry_to_ewkt(geometry, srid)
        except SpatialValidationError as exc:
            raise HTTPException(422, str(exc)) from None
        row = call_trusted(
            conn,
            f"""SELECT * FROM public.record_property_location({tenant_expr}, %s, %s, %s, %s::numeric)""",
            (property_id, srid, ewkt, payload.uncertainty_meters),
        )
        return present_location(row)

    @app.get(
        '/v1/properties/{property_id}/spatial/location',
        response_model=PropertyLocationRecord,
    )
    def get_property_location(
        property_id: UUID,
        access=Depends(authorized_db, scope='function'),
    ):
        conn, _role = access
        readable_property(conn, property_id)
        row = load_location(conn, property_id)
        if row is None:
            raise HTTPException(404, 'Not found')
        return present_location(row)

    @app.post(
        '/v1/properties/{property_id}/spatial/layers',
        status_code=201,
        response_model=SpatialLayerRecord,
    )
    def import_layer(
        property_id: UUID,
        payload: SpatialLayerCreate,
        access=Depends(authorized_db, scope='function'),
        mfa=Depends(require_mfa),
    ):
        conn, role = access
        require_writer_role(role)
        readable_property(conn, property_id)
        try:
            coverage = assert_coverage_jurisdiction(payload.coverage_jurisdiction)
            srid = assert_srid(payload.epsg_srid)
        except SpatialValidationError as exc:
            raise HTTPException(422, str(exc)) from None
        row = call_trusted(
            conn,
            f"""SELECT * FROM public.import_spatial_layer(
                {tenant_expr}, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (
                property_id,
                payload.name,
                payload.layer_kind,
                coverage,
                srid,
                payload.source_name,
                payload.source_id,
                payload.source_effective_date,
                payload.accuracy_limit,
                payload.rights_attested,
            ),
        )
        return present_layer(row)

    @app.get(
        '/v1/properties/{property_id}/spatial/layers',
        response_model=SpatialLayerPage,
    )
    def list_layers(
        property_id: UUID,
        access=Depends(authorized_db, scope='function'),
        limit: int = Query(25, ge=1, le=100),
        cursor: str | None = Query(None, max_length=512),
    ):
        conn, _role = access
        readable_property(conn, property_id)
        scope, at, record_id = cursor_context(conn, 'spatial_layers', cursor, property_id)
        rows = conn.execute(
            f"""SELECT * FROM spatial_layers
                 WHERE property_id=%s AND tenant_id={tenant_expr}
                   AND (%s::timestamptz IS NULL OR (created_at, id)<(%s::timestamptz, %s::uuid))
                 ORDER BY created_at DESC, id DESC
                 LIMIT %s""",
            (property_id, at, at, record_id, limit + 1),
        ).fetchall()
        page = page_result(rows, limit, scope, 'created_at')
        page['items'] = [present_layer(row) for row in page['items']]
        page['notice'] = SPATIAL_NOTICE
        return page

    @app.get(
        '/v1/properties/{property_id}/spatial/layers/{layer_id}',
        response_model=SpatialLayerRecord,
    )
    def get_layer(
        property_id: UUID,
        layer_id: UUID,
        access=Depends(authorized_db, scope='function'),
    ):
        conn, _role = access
        readable_property(conn, property_id)
        row = conn.execute(
            f"""SELECT * FROM spatial_layers
                 WHERE id=%s AND property_id=%s AND tenant_id={tenant_expr}""",
            (layer_id, property_id),
        ).fetchone()
        if row is None:
            raise HTTPException(404, 'Not found')
        return present_layer(row)

    @app.post(
        '/v1/properties/{property_id}/spatial/layers/{layer_id}/features',
        status_code=201,
        response_model=SpatialFeatureRecord,
    )
    def add_feature(
        property_id: UUID,
        layer_id: UUID,
        payload: SpatialFeatureCreate,
        access=Depends(authorized_db, scope='function'),
        mfa=Depends(require_mfa),
    ):
        conn, role = access
        require_writer_role(role)
        readable_property(conn, property_id)
        layer = conn.execute(
            f"""SELECT epsg_srid, layer_kind FROM spatial_layers
                 WHERE id=%s AND property_id=%s AND tenant_id={tenant_expr}""",
            (layer_id, property_id),
        ).fetchone()
        if layer is None:
            raise HTTPException(404, 'Not found')
        try:
            geometry = validate_geojson_geometry(
                payload.geometry.model_dump(), srid=int(layer['epsg_srid'])
            )
            if layer['layer_kind'] == 'jurisdiction_polygon' and geometry['type'] != 'Polygon':
                raise SpatialValidationError('Jurisdiction features must be polygons')
            ewkt = geometry_to_ewkt(geometry, int(layer['epsg_srid']))
        except SpatialValidationError as exc:
            raise HTTPException(422, str(exc)) from None
        row = call_trusted(
            conn,
            f"""SELECT * FROM public.record_spatial_feature({tenant_expr}, %s, %s, %s, %s)""",
            (property_id, layer_id, payload.name, ewkt),
        )
        return {
            'id': row['id'],
            'tenant_id': row['tenant_id'],
            'layer_id': row['layer_id'],
            'property_id': row['property_id'],
            'name': row['name'],
            'geometry': row['geojson'],
            'epsg_srid': row['epsg_srid'],
            'created_by': row['created_by'],
            'created_at': row['created_at'],
            'title_verified': False,
            'source_limitations': SOURCE_LIMITATION,
        }

    @app.get(
        '/v1/properties/{property_id}/spatial/jurisdiction',
        response_model=JurisdictionMatch,
    )
    def jurisdiction_match(
        property_id: UUID,
        access=Depends(authorized_db, scope='function'),
        layer_id: UUID | None = Query(None),
    ):
        conn, _role = access
        readable_property(conn, property_id)
        return load_match(conn, property_id, layer_id)

    @app.get(
        '/v1/properties/{property_id}/spatial/proximity',
        response_model=ProximityPage,
    )
    def proximity_lookup(
        property_id: UUID,
        access=Depends(authorized_db, scope='function'),
        radius_meters: float = Query(500, ge=0, le=100000),
        distance_method: Literal[
            'geodesic_wgs84', 'projected_epsg_32643', 'projected_epsg_32644'
        ] = Query('geodesic_wgs84'),
        layer_id: UUID | None = Query(None),
    ):
        conn, _role = access
        readable_property(conn, property_id)
        location = load_location(conn, property_id)
        if location is None:
            return {
                'property_id': property_id,
                'radius_meters': radius_meters,
                'distance_units': 'meters',
                'distance_method': distance_method,
                'items': [],
                'title_verified': False,
                'source_limitations': SOURCE_LIMITATION,
                'notice': SPATIAL_NOTICE,
            }
        try:
            method = assert_distance_method(distance_method, int(location['epsg_srid']))
            items = load_proximity(conn, property_id, radius_meters, method, layer_id)
        except SpatialValidationError as exc:
            raise HTTPException(422, str(exc)) from None
        return {
            'property_id': property_id,
            'radius_meters': radius_meters,
            'distance_units': 'meters',
            'distance_method': method,
            'items': items,
            'title_verified': False,
            'source_limitations': SOURCE_LIMITATION,
            'notice': SPATIAL_NOTICE,
        }

    @app.get(
        '/v1/properties/{property_id}/map-workspace',
        response_model=MapWorkspace,
    )
    def map_workspace(
        property_id: UUID,
        access=Depends(authorized_db, scope='function'),
        radius_meters: float = Query(500, ge=0, le=100000),
        distance_method: Literal[
            'geodesic_wgs84', 'projected_epsg_32643', 'projected_epsg_32644'
        ] = Query('geodesic_wgs84'),
        layer_id: UUID | None = Query(None),
    ):
        conn, _role = access
        readable_property(conn, property_id)
        return build_workspace(
            conn,
            property_id,
            radius_meters=radius_meters,
            distance_method=distance_method,
            layer_id=layer_id,
        )

    @app.post(
        '/v1/properties/{property_id}/spatial/exports',
        status_code=201,
        response_model=SpatialExportRecord,
    )
    def export_spatial_workspace(
        property_id: UUID,
        payload: SpatialExportCreate,
        access=Depends(authorized_db, scope='function'),
        mfa=Depends(require_mfa),
    ):
        conn, _role = access
        readable_property(conn, property_id)
        if payload.layer_id is not None:
            layer = conn.execute(
                f"""SELECT id FROM spatial_layers
                     WHERE id=%s AND property_id=%s AND tenant_id={tenant_expr}""",
                (payload.layer_id, property_id),
            ).fetchone()
            if layer is None:
                raise HTTPException(404, 'Not found')
        workspace = build_workspace(
            conn,
            property_id,
            radius_meters=payload.radius_meters,
            distance_method=payload.distance_method,
            layer_id=payload.layer_id,
        )
        digest = hashlib.sha256(
            json.dumps(workspace, default=str, sort_keys=True).encode('utf-8')
        ).digest()
        row = call_trusted(
            conn,
            f"""SELECT * FROM public.record_spatial_export({tenant_expr}, %s, %s, %s)""",
            (property_id, payload.layer_id, digest),
        )
        return {
            'id': row['id'],
            'tenant_id': row['tenant_id'],
            'property_id': row['property_id'],
            'layer_id': row['layer_id'],
            'exported_by': row['exported_by'],
            'exported_at': row['exported_at'],
            'payload_digest': digest.hex(),
            'workspace': workspace,
            'notice': row['notice'],
            'cache_allowed': False,
            'title_verified': False,
            'source_limitations': SOURCE_LIMITATION,
        }
