"""E07.2/E07.3 SpatialLedger against disposable PostGIS."""
import os
from uuid import uuid4

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from scripts.migrate import migrate, provision_runtime

DSN = os.getenv('TEST_DATABASE_URL')
pytestmark = pytest.mark.skipif(not DSN, reason='TEST_DATABASE_URL is required for real PostgreSQL tests')
PASSWORD = 'synthetic-test-only-password-32-chars'


@pytest.fixture(scope='module', autouse=True)
def database():
    migrate(DSN)
    provision_runtime(DSN, PASSWORD)
    with psycopg.connect(DSN) as conn:
        version = conn.execute("SELECT extversion FROM pg_extension WHERE extname='postgis'").fetchone()
        assert version is not None, 'Migration 028 must enable PostGIS'


@pytest.fixture
def api(monkeypatch):
    from fastapi.testclient import TestClient
    from app.auth import require_mfa, verified_subject
    from app.main import app, access_token_iat

    monkeypatch.setenv('DATABASE_URL', make_conninfo(DSN, user='oydp_app', password=PASSWORD))
    app.dependency_overrides[verified_subject] = lambda: 'spatial-alice'
    app.dependency_overrides[access_token_iat] = lambda: 2**31 - 1
    app.dependency_overrides[require_mfa] = lambda: True
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def _seed_member(tenant, subject='spatial-alice', role='owner'):
    with psycopg.connect(DSN) as conn:
        conn.execute(
            'INSERT INTO tenant_memberships VALUES (%s,%s,%s) ON CONFLICT DO NOTHING',
            (tenant, subject, role),
        )


def _property(api, tenant, label='Spatial parcel'):
    headers = {'X-Tenant-ID': str(tenant)}
    created = api.post(
        '/v1/properties',
        headers=headers,
        json={'label': label, 'jurisdiction': 'Bengaluru Urban'},
    )
    assert created.status_code == 201, created.text
    return created.json()['id'], headers


def test_spatial_layer_requires_source_rights_attestation(api):
    tenant = uuid4()
    _seed_member(tenant)
    property_id, headers = _property(api, tenant)
    url = f'/v1/properties/{property_id}/spatial/layers'
    payload = {
        'name': 'Synthetic rights check', 'layer_kind': 'amenity',
        'coverage_jurisdiction': 'Bengaluru Urban', 'epsg_srid': 4326,
        'source_name': 'Synthetic fixture', 'source_effective_date': '2026-01-01',
        'accuracy_limit': 'Synthetic points only',
    }
    assert api.post(url, headers=headers, json=payload).status_code == 422
    denied = api.post(url, headers=headers, json=payload | {'rights_attested': False})
    assert denied.status_code == 422
    assert denied.json()['detail'] == 'Spatial source rights must be attested'
    assert api.get(url, headers=headers).json()['items'] == []


def test_proof_import_locate_jurisdiction_and_proximity(api):
    tenant = uuid4()
    _seed_member(tenant)
    property_id, headers = _property(api, tenant)

    layer = api.post(
        f'/v1/properties/{property_id}/spatial/layers',
        headers=headers,
        json={
            'name': 'Authorized ward polygons 2024-06',
            'layer_kind': 'jurisdiction_polygon',
            'coverage_jurisdiction': 'Bengaluru Urban',
            'epsg_srid': 4326,
            'source_name': 'Licensed partner overlay',
            'source_effective_date': '2024-06-01',
            'rights_attested': True,
            'accuracy_limit': '±5 m authorized sketch, not cadastral',
        },
    )
    assert layer.status_code == 201, layer.text
    body = layer.json()
    assert body['title_verified'] is False
    assert body['availability'] == 'available'
    assert 'source_limitations' in body
    layer_id = body['id']

    feature = api.post(
        f'/v1/properties/{property_id}/spatial/layers/{layer_id}/features',
        headers=headers,
        json={
            'name': 'Ward A',
            'geometry': {
                'type': 'Polygon',
                'coordinates': [[
                    [77.60, 12.93], [77.62, 12.93], [77.62, 12.94], [77.60, 12.94], [77.60, 12.93],
                ]],
            },
        },
    )
    assert feature.status_code == 201, feature.text

    amenity_layer = api.post(
        f'/v1/properties/{property_id}/spatial/layers',
        headers=headers,
        json={
            'name': 'Nearby amenities',
            'layer_kind': 'amenity',
            'coverage_jurisdiction': 'Bengaluru Urban',
            'epsg_srid': 4326,
            'source_name': 'Tenant-held amenity pins',
            'source_effective_date': '2024-06-01',
            'rights_attested': True,
            'accuracy_limit': 'consumer GPS',
        },
    )
    assert amenity_layer.status_code == 201, amenity_layer.text
    amenity_id = amenity_layer.json()['id']
    nearby_feature = api.post(
        f'/v1/properties/{property_id}/spatial/layers/{amenity_id}/features',
        headers=headers,
        json={
            'name': 'Park gate',
            'geometry': {'type': 'Point', 'coordinates': [77.6101, 12.9352]},
        },
    )
    assert nearby_feature.status_code == 201, nearby_feature.text

    location = api.put(
        f'/v1/properties/{property_id}/spatial/location',
        headers=headers,
        json={
            'epsg_srid': 4326,
            'geometry': {'type': 'Point', 'coordinates': [77.61, 12.935]},
            'uncertainty_meters': 25,
        },
    )
    assert location.status_code == 200, location.text
    assert location.json()['title_verified'] is False

    jurisdiction = api.get(
        f'/v1/properties/{property_id}/spatial/jurisdiction',
        headers=headers,
        params={'layer_id': str(layer_id)},
    )
    assert jurisdiction.status_code == 200, jurisdiction.text
    assert jurisdiction.json()['match_result'] == 'overlap'
    assert jurisdiction.json()['source_effective_date'] == '2024-06-01'
    assert 'cadastral' in jurisdiction.json()['source_limitations'].lower()

    proximity = api.get(
        f'/v1/properties/{property_id}/spatial/proximity',
        headers=headers,
        params={'radius_meters': 500, 'distance_method': 'geodesic_wgs84'},
    )
    assert proximity.status_code == 200, proximity.text
    assert proximity.json()['distance_units'] == 'meters'
    assert proximity.json()['distance_method'] == 'geodesic_wgs84'
    park_gate = next(item for item in proximity.json()['items'] if item['feature_name'] == 'Park gate')
    assert 77 < park_gate['longitude'] < 78
    assert 12 < park_gate['latitude'] < 14

    workspace = api.get(f'/v1/properties/{property_id}/map-workspace', headers=headers)
    assert workspace.status_code == 200, workspace.text
    payload = workspace.json()
    assert payload['cache_allowed'] is False
    assert payload['title_verified'] is False
    assert payload['jurisdiction']['match_result'] == 'overlap'
    assert len(payload['layers']) >= 2

    exported = api.post(
        f'/v1/properties/{property_id}/spatial/exports',
        headers=headers,
        json={'layer_id': layer_id, 'radius_meters': 500, 'distance_method': 'geodesic_wgs84'},
    )
    assert exported.status_code == 201, exported.text
    assert exported.json()['cache_allowed'] is False
    assert len(exported.json()['payload_digest']) == 64


def test_invalid_polygon_crs_mismatch_holes_boundary_missing_and_denied(api):
    tenant = uuid4()
    _seed_member(tenant)
    property_id, headers = _property(api, tenant, label='Edge spatial')

    assert api.post(
        f'/v1/properties/{property_id}/spatial/layers',
        headers=headers,
        json={
            'name': 'Out of coverage',
            'layer_kind': 'jurisdiction_polygon',
            'coverage_jurisdiction': 'Mumbai',
            'epsg_srid': 4326,
            'source_name': 'X',
            'source_effective_date': '2024-06-01',
            'rights_attested': True,
            'accuracy_limit': 'n/a',
        },
    ).status_code == 422

    layer_id = api.post(
        f'/v1/properties/{property_id}/spatial/layers',
        headers=headers,
        json={
            'name': 'Valid layer',
            'layer_kind': 'jurisdiction_polygon',
            'coverage_jurisdiction': 'Bengaluru Urban',
            'epsg_srid': 4326,
            'source_name': 'Partner',
            'source_effective_date': '2024-06-01',
            'rights_attested': True,
            'accuracy_limit': '±5 m',
        },
    ).json()['id']

    invalid = api.post(
        f'/v1/properties/{property_id}/spatial/layers/{layer_id}/features',
        headers=headers,
        json={
            'name': 'Open ring',
            'geometry': {'type': 'Polygon', 'coordinates': [[[0, 0], [1, 0], [1, 1]]]},
        },
    )
    assert invalid.status_code == 422

    hole_poly = api.post(
        f'/v1/properties/{property_id}/spatial/layers/{layer_id}/features',
        headers=headers,
        json={
            'name': 'Shell with hole',
            'geometry': {
                'type': 'Polygon',
                'coordinates': [
                    [[77.60, 12.93], [77.62, 12.93], [77.62, 12.95], [77.60, 12.95], [77.60, 12.93]],
                    [[77.605, 12.935], [77.615, 12.935], [77.615, 12.945], [77.605, 12.945], [77.605, 12.935]],
                ],
            },
        },
    )
    assert hole_poly.status_code == 201, hole_poly.text

    api.put(
        f'/v1/properties/{property_id}/spatial/location',
        headers=headers,
        json={
            'epsg_srid': 4326,
            'geometry': {'type': 'Point', 'coordinates': [77.610, 12.940]},
            'uncertainty_meters': 5,
        },
    )
    in_hole = api.get(f'/v1/properties/{property_id}/spatial/jurisdiction', headers=headers)
    assert in_hole.status_code == 200
    assert in_hole.json()['match_result'] == 'unknown'

    # Boundary point on the outer ring.
    api.put(
        f'/v1/properties/{property_id}/spatial/location',
        headers=headers,
        json={
            'epsg_srid': 4326,
            'geometry': {'type': 'Point', 'coordinates': [77.60, 12.94]},
            'uncertainty_meters': 1,
        },
    )
    on_boundary = api.get(f'/v1/properties/{property_id}/spatial/jurisdiction', headers=headers)
    assert on_boundary.json()['match_result'] in {'boundary', 'unknown'}

    # CRS mismatch: projected location against WGS84 layer.
    api.put(
        f'/v1/properties/{property_id}/spatial/location',
        headers=headers,
        json={
            'epsg_srid': 32643,
            'geometry': {'type': 'Point', 'coordinates': [779000.0, 1430000.0]},
            'uncertainty_meters': 5,
        },
    )
    mismatched = api.get(f'/v1/properties/{property_id}/spatial/jurisdiction', headers=headers)
    assert mismatched.json()['match_result'] == 'unknown'
    assert mismatched.json()['reason'] == 'crs_mismatch'

    missing = api.get(
        f'/v1/properties/{uuid4()}/spatial/layers',
        headers=headers,
    )
    assert missing.status_code == 404

    other = uuid4()
    _seed_member(other, 'spatial-mallory')
    from app.auth import verified_subject
    from app.main import app

    app.dependency_overrides[verified_subject] = lambda: 'spatial-mallory'
    denied = api.get(
        f'/v1/properties/{property_id}/spatial/layers/{layer_id}',
        headers={'X-Tenant-ID': str(other)},
    )
    assert denied.status_code in {403, 404}
