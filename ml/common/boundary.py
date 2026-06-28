"""Resolve a project boundary for verification, with a trust-ranked fallback chain so that an
arbitrary real PDD can be processed.

Priority (most→least trustworthy):
  1. registry      — authoritative boundary from the registry/boundary DB (by project id)
  2. pdd_coordinates — a boundary derived from coordinates stated in the PDD itself + claimed area
  3. user          — a polygon the developer supplied (flagged: developer-supplied)

The satellite step needs *some* boundary; this guarantees one for any document that either is in the
boundary DB, states its coordinates, or comes with a polygon — while making the trust level explicit.
"""

from __future__ import annotations

import math
from typing import Any, Dict, Optional, Tuple

from ml.common import registry


class NoBoundary(Exception):
    pass


def box_from_centroid(lat: float, lon: float, area_ha: float) -> Dict[str, Any]:
    """A square GeoJSON polygon of ~area_ha hectares centred on (lat, lon)."""
    side_m = math.sqrt(max(area_ha, 1.0) * 10_000.0)
    half = side_m / 2.0
    dlat = half / 111_320.0
    dlon = half / (111_320.0 * max(math.cos(math.radians(lat)), 1e-6))
    return {
        "type": "Polygon",
        "coordinates": [[
            [lon - dlon, lat - dlat],
            [lon + dlon, lat - dlat],
            [lon + dlon, lat + dlat],
            [lon - dlon, lat + dlat],
            [lon - dlon, lat - dlat],
        ]],
    }


def _registry_boundary(registry_ref: Optional[str]) -> Optional[Dict[str, Any]]:
    if not registry_ref:
        return None
    try:
        return registry.resolve_project(registry_ref)["polygon_geojson"]
    except registry.ProjectNotFound:
        return None


def resolve_boundary(
    registry_ref: Optional[str],
    centroid: Optional[Tuple[float, float]],
    area_ha: Optional[float],
    user_polygon: Optional[Dict[str, Any]] = None,
    user_centroid: Optional[Tuple[float, float]] = None,
    user_area_ha: Optional[float] = None,
) -> Dict[str, Any]:
    """Return {polygon_geojson, source, trust, note}.

    Priority: registry > coordinates in the PDD > user-supplied coordinates > user polygon.
    """
    poly = _registry_boundary(registry_ref)
    if poly is not None:
        return {
            "polygon_geojson": poly,
            "source": "registry",
            "trust": "authoritative",
            "note": f"Official boundary for {registry_ref} from the registry/boundary database.",
        }

    if centroid is not None and area_ha:
        lat, lon = centroid
        return {
            "polygon_geojson": box_from_centroid(lat, lon, area_ha),
            "source": "pdd_coordinates",
            "trust": "document-derived",
            "note": (
                f"Approximate boundary (~{area_ha:,.0f} ha box) derived from coordinates stated in "
                f"the PDD ({lat:.4f}, {lon:.4f})."
            ),
        }

    # User-supplied coordinates + area (the area may come from the PDD if the user didn't give one).
    eff_area = user_area_ha or area_ha
    if user_centroid is not None and eff_area:
        lat, lon = user_centroid
        return {
            "polygon_geojson": box_from_centroid(lat, lon, eff_area),
            "source": "user_coordinates",
            "trust": "developer-supplied",
            "note": (
                f"Approximate boundary (~{eff_area:,.0f} ha box) from submitter-supplied coordinates "
                f"({lat:.4f}, {lon:.4f})."
            ),
        }

    if user_polygon is not None:
        return {
            "polygon_geojson": user_polygon,
            "source": "user",
            "trust": "developer-supplied",
            "note": "Boundary supplied by the submitter (lower trust; not from the registry).",
        }

    # Coordinates were given (in the PDD or by the user) but no area to size the box.
    if (centroid is not None or user_centroid is not None) and not eff_area:
        raise NoBoundary(
            "Coordinates given but the project AREA is unknown (not found in the PDD). "
            "Enter the project's Area (ha) and try again."
        )

    raise NoBoundary(
        "No boundary available: project not in the boundary DB, no coordinates in the PDD, and no "
        "coordinates or polygon supplied. Enter the project's latitude, longitude and area."
    )
