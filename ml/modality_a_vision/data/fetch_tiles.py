"""Fetch real Sentinel-2 image tiles from Google Earth Engine as numpy arrays.

Returns an (H, W, 3) RGB array (B4,B3,B2) for a project polygon — actual satellite pixels that
the vision transformer classifies. Used by modality A's `vit` provider.
"""

from __future__ import annotations

import os
from typing import Tuple

import numpy as np


def fetch_rgb_tile(
    polygon_geojson: dict,
    year: int = 2023,
    scale: int = 20,
    project: str | None = None,
) -> np.ndarray:
    """Median cloud-filtered Sentinel-2 RGB tile over the polygon, as uint8 (H, W, 3)."""
    import ee

    project = project or os.environ.get("EE_PROJECT")
    try:
        ee.Initialize(project=project) if project else ee.Initialize()
    except Exception:
        ee.Initialize(project=project)

    geom = ee.Geometry(
        polygon_geojson if polygon_geojson.get("type") != "Feature" else polygon_geojson["geometry"]
    )
    col = (
        ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")
        .filterBounds(geom)
        .filterDate(f"{year}-01-01", f"{year}-12-31")
        .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 20))
        .median()
    )
    img = col.select(["B4", "B3", "B2"]).reproject(crs="EPSG:4326", scale=scale)
    props = img.sampleRectangle(region=geom, defaultValue=0).getInfo()["properties"]

    r = np.array(props["B4"], dtype=np.float32)
    g = np.array(props["B3"], dtype=np.float32)
    b = np.array(props["B2"], dtype=np.float32)
    rgb = np.stack([r, g, b], axis=-1)

    # Sentinel-2 SR reflectance ~0..3000 for land; scale to 0..255 for an image model.
    rgb = np.clip(rgb / 3000.0, 0, 1) * 255.0
    return rgb.astype(np.uint8)


def tile_image(arr: np.ndarray, chip: int = 64) -> Tuple[np.ndarray, int, int]:
    """Split (H, W, 3) into a stack of (N, chip, chip, 3) non-overlapping chips."""
    h, w, _ = arr.shape
    ny, nx = h // chip, w // chip
    chips = []
    for i in range(ny):
        for j in range(nx):
            chips.append(arr[i * chip : (i + 1) * chip, j * chip : (j + 1) * chip])
    return np.stack(chips) if chips else np.empty((0, chip, chip, 3), np.uint8), ny, nx
