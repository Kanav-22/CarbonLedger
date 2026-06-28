"""Geo + temporal alignment helpers for the reconciliation layer.

Kept dependency-free: a geodesic polygon area so we can check a PDD's claimed `area_ha`
against the actual geometry of its boundary without requiring shapely/pyproj. (The production
modality-A service may swap in pyproj equal-area projection; this is the portable fallback.)
"""

from __future__ import annotations

import math
from typing import List, Sequence, Tuple

EARTH_RADIUS_M = 6_371_008.8  # mean Earth radius (m)


def geodesic_polygon_area_ha(ring: Sequence[Tuple[float, float]]) -> float:
    """Area in hectares of a polygon ring given as [(lon, lat), ...].

    Uses the spherical excess (L'Huilier-style) shoelace on the sphere. Accurate enough
    (<0.1% for project-scale polygons) to flag gross claimed-vs-geometry mismatches.
    """
    if len(ring) < 3:
        return 0.0

    coords = list(ring)
    if coords[0] != coords[-1]:
        coords.append(coords[0])

    total = 0.0
    for i in range(len(coords) - 1):
        lon1, lat1 = math.radians(coords[i][0]), math.radians(coords[i][1])
        lon2, lat2 = math.radians(coords[i + 1][0]), math.radians(coords[i + 1][1])
        total += (lon2 - lon1) * (2 + math.sin(lat1) + math.sin(lat2))

    area_m2 = abs(total * EARTH_RADIUS_M * EARTH_RADIUS_M / 2.0)
    return area_m2 / 10_000.0


def extract_outer_ring(geojson: dict) -> List[Tuple[float, float]]:
    """Pull the first outer ring from a GeoJSON Polygon/MultiPolygon/Feature."""
    geom = geojson
    if geojson.get("type") == "Feature":
        geom = geojson["geometry"]
    if geom["type"] == "Polygon":
        return [tuple(c) for c in geom["coordinates"][0]]
    if geom["type"] == "MultiPolygon":
        return [tuple(c) for c in geom["coordinates"][0][0]]
    raise ValueError(f"Unsupported geometry type: {geom.get('type')}")


def temporal_confidence(cloud_fraction: float) -> float:
    """Map cloud fraction (0..1) to a confidence multiplier (0..1)."""
    return max(0.0, min(1.0, 1.0 - cloud_fraction))
