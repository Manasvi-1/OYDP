"""Golden unit tests for E07 polygon classification and validation."""
import pytest

from app.spatial import (
    SpatialValidationError,
    assert_coverage_jurisdiction,
    assert_distance_method,
    assert_srid,
    classify_against_polygons,
    classify_point_in_polygon,
    haversine_meters,
    projected_meters,
    validate_geojson_geometry,
)


def test_coverage_and_srid_allowlists():
    assert assert_coverage_jurisdiction('Bengaluru Urban') == 'Bengaluru Urban'
    assert assert_srid(4326) == 4326
    with pytest.raises(SpatialValidationError):
        assert_coverage_jurisdiction('Mumbai')
    with pytest.raises(SpatialValidationError):
        assert_srid(3857)


def test_invalid_polygons_and_crs_bounds():
    with pytest.raises(SpatialValidationError):
        validate_geojson_geometry(
            {'type': 'Polygon', 'coordinates': [[[0, 0], [1, 0], [1, 1]]]},
            srid=4326,
        )
    with pytest.raises(SpatialValidationError):
        validate_geojson_geometry({'type': 'Point', 'coordinates': [200, 12]}, srid=4326)
    with pytest.raises(SpatialValidationError):
        validate_geojson_geometry(
            {'type': 'Polygon', 'coordinates': [[[0, 0], [1, 0], [0, 0], [0, 0]]]},
            srid=4326,
        )


def test_holes_keep_interior_outside_shell_inside():
    shell = [[0, 0], [4, 0], [4, 4], [0, 4], [0, 0]]
    hole = [[1, 1], [3, 1], [3, 3], [1, 3], [1, 1]]
    assert classify_point_in_polygon((2, 2), [shell, hole]) == 'unknown'
    assert classify_point_in_polygon((0.5, 0.5), [shell, hole]) == 'overlap'
    assert classify_point_in_polygon((0, 2), [shell, hole]) == 'boundary'


def test_boundary_ambiguity_and_missing_sources():
    a = [[[0, 0], [2, 0], [2, 2], [0, 2], [0, 0]]]
    b = [[[1, 0], [3, 0], [3, 2], [1, 2], [1, 0]]]
    result, reason = classify_against_polygons((1.5, 1), [a, b])
    assert result == 'unknown' and reason == 'boundary_ambiguity'
    result, reason = classify_against_polygons((5, 5), [])
    assert result == 'unknown' and reason == 'missing_sources'


def test_crs_mismatch_for_distance_methods():
    assert assert_distance_method('geodesic_wgs84', 4326) == 'geodesic_wgs84'
    with pytest.raises(SpatialValidationError):
        assert_distance_method('geodesic_wgs84', 32643)
    with pytest.raises(SpatialValidationError):
        assert_distance_method('projected_epsg_32643', 4326)


def test_reproducible_distance_units_are_meters():
    d1 = haversine_meters((77.61, 12.935), (77.6101, 12.9352))
    d2 = haversine_meters((77.61, 12.935), (77.6101, 12.9352))
    assert d1 == d2
    assert d1 > 0
    assert projected_meters((0, 0), (3, 4)) == 5.0
