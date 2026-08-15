"""Load West et al. (2023) project boundaries from the archive shapefiles as WGS84 GeoJSON.

This is what makes the §3 independent-observation cross-check possible: West ships per-country
polygon shapefiles (`Shapefiles.7z` in the replication archive) with the *same* `ID`/`REDD`
schema as the CSVs. We select each project's `REDD==1` polygon, reproject it from the
shapefile's native equal-area projection to EPSG:4326, and hand the GeoJSON to our own Modality-A
GEE pull.

Honesty guard (stated in the paper): the *boundaries* are still West's — only the *observation*
over them (our Hansen/Sentinel pull) is independent. The claim is "independent observation over
the same boundaries," not "independent boundaries."

Dependencies: pyshp (`shapefile`) + pyproj. Both pure-Python-friendly; listed in
ml/requirements.txt.
"""

from __future__ import annotations

import os
from typing import Dict, List, Optional, Tuple

_HERE = os.path.dirname(__file__)
_ROOT = os.path.abspath(os.path.join(_HERE, "..", ".."))
SHP_DIR = os.path.join(
    _ROOT, "datasets", "labels_west_et_al", "raw", "ext",
    "West et al. (2023) data", "Shapefiles",
)

# West's published tables use a few IDs that differ from the replication archive numbering.
# Mirror benchmark_west._ID_ALIAS so the join is identical.
_ID_ALIAS = {("Peru", "1882"): "1182"}

_COUNTRY_FILE = {
    "Peru": "Peru_polygons.shp",
    "Colombia": "Colombia_polygons.shp",
    "DRC": "DRC_polygons.shp",
    "Tanzania": "Tanzania_polygons.shp",
    "Cambodia": "Cambodia_polygons.shp",
    "Zambia": "Zambia_polygons.shp",
}


class BoundaryUnavailable(Exception):
    """Raised when the shapefiles are not extracted or a project polygon is not found."""


def shapefiles_present() -> bool:
    return os.path.isdir(SHP_DIR) and os.path.isfile(os.path.join(SHP_DIR, "Peru_polygons.shp"))


def _prj_wkt(shp_path: str) -> str:
    prj = shp_path[:-4] + ".prj"
    with open(prj, "r", encoding="utf-8", errors="ignore") as f:
        return f.read().strip()


def _transformer(wkt: str):
    from pyproj import CRS, Transformer

    src = CRS.from_wkt(wkt)
    return Transformer.from_crs(src, CRS.from_epsg(4326), always_xy=True)


def _reproject_coords(coords, tf):
    """Recursively reproject a GeoJSON coordinate array (x,y) -> (lon,lat)."""
    if coords and isinstance(coords[0], (int, float)):
        lon, lat = tf.transform(coords[0], coords[1])
        return [lon, lat]
    return [_reproject_coords(c, tf) for c in coords]


def _decimate_ring(ring: List, max_pts: int) -> List:
    """Stride a ring down to at most max_pts vertices, always keeping the closing point.

    These boundaries have tens of thousands of vertices, which (a) overflows Earth Engine's
    10 MB inline-geometry payload limit and (b) is far finer than Hansen's 30 m grid. Decimating
    to a few hundred points changes the enclosed area negligibly. Mirrors the approach in
    scripts/ingest_boundaries.py."""
    if len(ring) <= max_pts:
        return ring
    step = max(1, len(ring) // max_pts)
    return ring[::step] + [ring[-1]]


def _decimate(coords, kind: str, max_pts: int):
    if kind == "Polygon":
        return [_decimate_ring(r, max_pts) for r in coords]
    return [[_decimate_ring(r, max_pts) for r in poly] for poly in coords]


def project_polygon(country: str, west_id: str, max_pts: int = 600) -> Dict:
    """Return the project's REDD==1 boundary as a WGS84 GeoJSON Polygon/MultiPolygon geometry.

    Rings are decimated to <= max_pts vertices to stay under Earth Engine's inline-geometry
    payload limit while preserving enclosed area at Hansen's 30 m scale."""
    import shapefile  # pyshp

    if not shapefiles_present():
        raise BoundaryUnavailable(
            f"West shapefiles not found at {SHP_DIR}. Extract Shapefiles.7z first "
            f"(see ml/evaluation/west_boundaries.extract_shapefiles)."
        )
    fname = _COUNTRY_FILE.get(country)
    if not fname:
        raise BoundaryUnavailable(f"no shapefile mapping for country {country!r}")
    shp_path = os.path.join(SHP_DIR, fname)
    archive_id = _ID_ALIAS.get((country, west_id), west_id)

    r = shapefile.Reader(shp_path)
    fields = [f[0] for f in r.fields[1:]]
    id_i, redd_i = fields.index("ID"), fields.index("REDD")

    geoms: List[Dict] = []
    for sr in r.iterShapeRecords():
        rec = sr.record
        if str(rec[id_i]).strip() == str(archive_id) and str(rec[redd_i]).strip() == "1":
            geoms.append(sr.shape.__geo_interface__)
    if not geoms:
        raise BoundaryUnavailable(f"no REDD==1 polygon for {country}-{west_id} (archive {archive_id})")

    tf = _transformer(_prj_wkt(shp_path))

    # Merge all project parts into a single (Multi)Polygon and reproject to lon/lat.
    polys: List = []
    for g in geoms:
        if g["type"] == "Polygon":
            polys.append(g["coordinates"])
        elif g["type"] == "MultiPolygon":
            polys.extend(g["coordinates"])
    # Decimate in the native CRS first (fewer points to reproject), then reproject to lon/lat.
    polys = [[_decimate_ring(r, max_pts) for r in p] for p in polys]
    polys = [_reproject_coords(p, tf) for p in polys]

    if len(polys) == 1:
        return {"type": "Polygon", "coordinates": polys[0]}
    return {"type": "MultiPolygon", "coordinates": polys}


def extract_shapefiles() -> str:
    """Extract Shapefiles.7z from the West archive if not already extracted. Returns SHP_DIR."""
    if shapefiles_present():
        return SHP_DIR
    import py7zr

    src = os.path.join(
        _ROOT, "datasets", "labels_west_et_al", "raw", "ext",
        "West et al. (2023) data", "Shapefiles.7z",
    )
    if not os.path.isfile(src):
        raise BoundaryUnavailable(f"neither extracted shapefiles nor {src} present")
    out = os.path.dirname(src)
    with py7zr.SevenZipFile(src, "r") as z:
        z.extractall(path=out)
    return SHP_DIR
