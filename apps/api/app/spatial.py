"""E07 SpatialLedger helpers: coverage, CRS, GeoJSON, classification, proximity.

Deterministic only. Does not scrape government portals or assert survey title.
"""
from __future__ import annotations

import json
import math
import re
from typing import Any, Literal

COVERAGE_JURISDICTIONS = frozenset({
    'Bengaluru Urban',
    'Bengaluru Rural',
    'Hyderabad',
    'Karnataka:Bagalkot',
    'Karnataka:Ballari',
    'Karnataka:Belagavi',
    'Karnataka:Bidar',
    'Karnataka:Chamarajanagar',
    'Karnataka:Chikkaballapur',
    'Karnataka:Chikkamagaluru',
    'Karnataka:Chitradurga',
    'Karnataka:Dakshina Kannada',
    'Karnataka:Davanagere',
    'Karnataka:Dharwad',
    'Karnataka:Gadag',
    'Karnataka:Hassan',
    'Karnataka:Haveri',
    'Karnataka:Kalaburagi',
    'Karnataka:Kodagu',
    'Karnataka:Kolar',
    'Karnataka:Koppal',
    'Karnataka:Mandya',
    'Karnataka:Mysuru',
    'Karnataka:Raichur',
    'Karnataka:Ramanagara',
    'Karnataka:Shivamogga',
    'Karnataka:Tumakuru',
    'Karnataka:Udupi',
    'Karnataka:Uttara Kannada',
    'Karnataka:Vijayapura',
    'Karnataka:Yadgir',
    'Karnataka:Vijayanagara',
    # Short forms accepted by the spatial layer table / API.
    'Mysuru',
    'Tumakuru',
    'Ramanagara',
    'Kolar',
    'Chikkaballapur',
    'Mandya',
    'Hassan',
})

ALLOWED_SRIDS = frozenset({4326, 32643, 32644})
DISTANCE_METHODS = frozenset({
    'geodesic_wgs84',
    'projected_epsg_32643',
    'projected_epsg_32644',
})

FORBIDDEN_GOV_HOSTS = frozenset({
    'bhoomi.karnataka.gov.in',
    'eaasthi.karnataka.gov.in',
    'rera.karnataka.gov.in',
    'k-rera.karnataka.gov.in',
    'bhubharati.telangana.gov.in',
    'bhu.bharati.gov.in',
})

_CONTROL = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f]')
_URLISH = re.compile(r'https?://([A-Za-z0-9.-]+)', re.IGNORECASE)

SOURCE_LIMITATION = (
    'Spatial results are OYDP-held overlays with disclosed source limits. '
    'Not a cadastral certificate, government registry extract, or title verification.'
)
SPATIAL_NOTICE = SOURCE_LIMITATION
SPATIAL_LAYER_NOTICE = (
    'SpatialLedger layer only. Tenant-held authorized overlay with source limits; '
    'not a survey certificate, title boundary, or government endorsement.'
)

MatchResult = Literal['overlap', 'boundary', 'unknown']


class SpatialValidationError(ValueError):
    """Reject invalid or out-of-policy spatial input before it reaches SQL."""


def assert_coverage_jurisdiction(jurisdiction: str) -> str:
    cleaned = jurisdiction.strip()
    if cleaned not in COVERAGE_JURISDICTIONS:
        raise SpatialValidationError('Unsupported spatial coverage jurisdiction')
    return cleaned


def assert_allowed_srid(srid: int) -> int:
    if srid not in ALLOWED_SRIDS:
        raise SpatialValidationError('Unsupported CRS')
    return srid


def assert_srid(srid: int) -> int:
    return assert_allowed_srid(srid)


def assert_distance_method(method: str, layer_srid: int | None = None) -> str:
    cleaned = method.strip()
    if cleaned not in DISTANCE_METHODS:
        raise SpatialValidationError('Unsupported distance method')
    if cleaned == 'projected_epsg_32643' and layer_srid not in (None, 32643):
        raise SpatialValidationError('CRS mismatch for projected distance method')
    if cleaned == 'projected_epsg_32644' and layer_srid not in (None, 32644):
        raise SpatialValidationError('CRS mismatch for projected distance method')
    if cleaned == 'geodesic_wgs84' and layer_srid not in (None, 4326):
        raise SpatialValidationError('CRS mismatch for geodesic distance method')
    return cleaned


def assert_no_gov_import_reference(text: str) -> None:
    for match in _URLISH.finditer(text or ''):
        host = match.group(1).lower().rstrip('.')
        if host in FORBIDDEN_GOV_HOSTS or any(host.endswith('.' + h) for h in FORBIDDEN_GOV_HOSTS):
            raise SpatialValidationError('Government portal import is not permitted')


def _finite_number(value: Any, lo: float, hi: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SpatialValidationError('Invalid coordinates')
    number = float(value)
    if number != number or number in (float('inf'), float('-inf')) or number < lo or number > hi:
        raise SpatialValidationError('Invalid coordinates')
    return number


def _validate_position(pos: Any, *, geographic: bool) -> list[float]:
    if not isinstance(pos, (list, tuple)) or len(pos) < 2 or len(pos) > 3:
        raise SpatialValidationError('Invalid coordinates')
    if geographic:
        lon = _finite_number(pos[0], -180.0, 180.0)
        lat = _finite_number(pos[1], -90.0, 90.0)
    else:
        lon = _finite_number(pos[0], -1.0e8, 1.0e8)
        lat = _finite_number(pos[1], -1.0e8, 1.0e8)
    out = [lon, lat]
    if len(pos) == 3:
        out.append(_finite_number(pos[2], -1.0e5, 1.0e5))
    return out


def _shoelace(ring: list[list[float]]) -> float:
    total = 0.0
    for i in range(len(ring) - 1):
        x1, y1 = ring[i][0], ring[i][1]
        x2, y2 = ring[i + 1][0], ring[i + 1][1]
        total += x1 * y2 - x2 * y1
    return total / 2.0


def _validate_ring(ring: Any, *, geographic: bool, closed: bool) -> list[list[float]]:
    if not isinstance(ring, list) or len(ring) < (4 if closed else 2):
        raise SpatialValidationError('Invalid geometry')
    points = [_validate_position(item, geographic=geographic) for item in ring]
    if closed and points[0][:2] != points[-1][:2]:
        raise SpatialValidationError('Polygon rings must be closed')
    if closed and abs(_shoelace(points)) < 1e-12:
        raise SpatialValidationError('Degenerate polygon ring')
    return points


def validate_geojson_geometry(payload: dict[str, Any], *, srid: int) -> dict[str, Any]:
    assert_allowed_srid(srid)
    if not isinstance(payload, dict) or payload.get('type') is None:
        raise SpatialValidationError('Invalid geometry')
    if 'crs' in payload or 'bbox' in payload:
        raise SpatialValidationError('Inline CRS or bbox is not accepted')
    geographic = srid == 4326
    gtype = payload['type']
    coords = payload.get('coordinates')
    if gtype == 'Point':
        return {'type': 'Point', 'coordinates': _validate_position(coords, geographic=geographic)}
    if gtype == 'Polygon':
        if not isinstance(coords, list) or not coords:
            raise SpatialValidationError('Invalid geometry')
        rings = [_validate_ring(ring, geographic=geographic, closed=True) for ring in coords]
        return {'type': 'Polygon', 'coordinates': rings}
    raise SpatialValidationError('Unsupported geometry type')


def geojson_geometry_text(geometry: dict[str, Any]) -> str:
    text = json.dumps(geometry, separators=(',', ':'), ensure_ascii=True)
    if _CONTROL.search(text) or len(text) > 200_000:
        raise SpatialValidationError('Invalid geometry')
    assert_no_gov_import_reference(text)
    return text


def geometry_to_ewkt(geometry: dict[str, Any], srid: int) -> str:
    validated = validate_geojson_geometry(geometry, srid=srid)
    if validated['type'] == 'Point':
        x, y = validated['coordinates'][0], validated['coordinates'][1]
        return f'SRID={srid};POINT({x} {y})'
    rings = []
    for ring in validated['coordinates']:
        rings.append('(' + ', '.join(f'{p[0]} {p[1]}' for p in ring) + ')')
    return f"SRID={srid};POLYGON({', '.join(rings)})"


def module_imports_forbidden_hosts(source: str) -> bool:
    lowered = source.lower()
    return any(host in lowered for host in FORBIDDEN_GOV_HOSTS) and (
        'http://' in lowered or 'https://' in lowered or 'urllib' in lowered or 'requests.' in lowered
    )


def _on_segment(point: tuple[float, float], a: tuple[float, float], b: tuple[float, float],
                eps: float = 1e-9) -> bool:
    x, y = point
    x1, y1 = a
    x2, y2 = b
    cross = (x - x1) * (y2 - y1) - (y - y1) * (x2 - x1)
    if abs(cross) > eps:
        return False
    dot = (x - x1) * (x2 - x1) + (y - y1) * (y2 - y1)
    if dot < -eps:
        return False
    return dot <= (x2 - x1) ** 2 + (y2 - y1) ** 2 + eps


def point_in_ring(point: tuple[float, float], ring: list[list[float]]) -> bool:
    x, y = point
    inside = False
    for i in range(len(ring) - 1):
        x1, y1 = ring[i][0], ring[i][1]
        x2, y2 = ring[i + 1][0], ring[i + 1][1]
        if _on_segment(point, (x1, y1), (x2, y2)):
            return False
        intersect = ((y1 > y) != (y2 > y)) and (
            x < (x2 - x1) * (y - y1) / ((y2 - y1) or math.copysign(1e-15, y2 - y1)) + x1
        )
        if intersect:
            inside = not inside
    return inside


def classify_point_in_polygon(point: tuple[float, float], polygon: list[list[list[float]]]) -> MatchResult:
    if not polygon:
        return 'unknown'
    shell = polygon[0]
    for i in range(len(shell) - 1):
        if _on_segment(point, (shell[i][0], shell[i][1]), (shell[i + 1][0], shell[i + 1][1])):
            return 'boundary'
    if not point_in_ring(point, shell):
        return 'unknown'
    for hole in polygon[1:]:
        for i in range(len(hole) - 1):
            if _on_segment(point, (hole[i][0], hole[i][1]), (hole[i + 1][0], hole[i + 1][1])):
                return 'boundary'
        if point_in_ring(point, hole):
            return 'unknown'
    return 'overlap'


def classify_against_polygons(
    point: tuple[float, float],
    polygons: list[list[list[list[float]]]],
) -> tuple[MatchResult, str]:
    if not polygons:
        return 'unknown', 'missing_sources'
    outcomes = [classify_point_in_polygon(point, poly) for poly in polygons]
    overlaps = [i for i, result in enumerate(outcomes) if result == 'overlap']
    boundaries = [i for i, result in enumerate(outcomes) if result == 'boundary']
    if len(overlaps) > 1:
        return 'unknown', 'boundary_ambiguity'
    if len(overlaps) == 1:
        return 'overlap', 'interior'
    if len(boundaries) > 1:
        return 'unknown', 'boundary_ambiguity'
    if len(boundaries) == 1:
        return 'boundary', 'boundary'
    return 'unknown', 'outside'


def haversine_meters(a: tuple[float, float], b: tuple[float, float]) -> float:
    lon1, lat1 = map(math.radians, a)
    lon2, lat2 = map(math.radians, b)
    dlon = lon2 - lon1
    dlat = lat2 - lat1
    chord = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * 6371008.8 * math.asin(min(1.0, math.sqrt(chord)))


def projected_meters(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])
