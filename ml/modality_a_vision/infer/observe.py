"""Modality A — measure *observed* reality for a project polygon + time window.

Provider pattern:
  - "mock" : geometric area is computed exactly from the polygon; the remaining observed metrics
             come from a supplied `observations` dict (the staged "satellite reality" for local
             runs / tests / the West-et-al replay).
  - "gee"  : Google Earth Engine — pull Sentinel-2 composite, Hansen lossyear, Dynamic World,
             ESA CCI Biomass over the polygon (stub; requires `earthengine-api` + auth).

Both return an ObservedMetrics. The geometric area is always real (from the polygon), so even the
mock provider performs a genuine claimed-area-vs-geometry check.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from ml.common.schemas import ObservedMetrics
from ml.reconciliation.align import geodesic_polygon_area_ha, extract_outer_ring


def observe(
    polygon_geojson: dict,
    baseline_year: int,
    provider: str = "mock",
    observations: Optional[Dict[str, Any]] = None,
) -> ObservedMetrics:
    if provider == "mock":
        return _observe_mock(polygon_geojson, observations or {})
    if provider == "gee":
        return _observe_gee(polygon_geojson, baseline_year)
    if provider == "vit":
        return _observe_vit(polygon_geojson, baseline_year)
    raise ValueError(f"Unknown provider: {provider}")


def _observe_vit(polygon_geojson: dict, baseline_year: int) -> ObservedMetrics:
    """Like 'gee', but the *current* forest area comes from a Vision Transformer run on a real
    Sentinel-2 tile (real pixels -> ViT), while Hansen still supplies the temporal change and the
    regional reference rate. This is the genuine 'two transformers' modality A."""
    from ml.modality_a_vision.data.fetch_tiles import fetch_rgb_tile
    from ml.modality_a_vision.infer.vision_model import forest_fraction

    base = _observe_gee(polygon_geojson, baseline_year)
    tile = fetch_rgb_tile(polygon_geojson, year=HANSEN_LATEST_YEAR)
    frac = forest_fraction(tile)
    observed_forest_ha = frac * base.geometric_area_ha

    return ObservedMetrics(
        observed_forest_ha=observed_forest_ha,
        geometric_area_ha=base.geometric_area_ha,
        forest_at_baseline_ha=base.forest_at_baseline_ha,
        deforestation_ha_since_baseline=base.deforestation_ha_since_baseline,
        regional_reference_def_rate=base.regional_reference_def_rate,
        biomass_tco2_low=observed_forest_ha * _tco2_per_ha(AGB_LOW_T_HA),
        biomass_tco2_high=observed_forest_ha * _tco2_per_ha(AGB_HIGH_T_HA),
        years_elapsed=base.years_elapsed,
        cloud_fraction=base.cloud_fraction,
    )


def _observe_mock(polygon_geojson: dict, obs: Dict[str, Any]) -> ObservedMetrics:
    geometric_area_ha = geodesic_polygon_area_ha(extract_outer_ring(polygon_geojson))

    # Sensible defaults when not staged: assume mostly-forested, low loss.
    forest = float(obs.get("observed_forest_ha", geometric_area_ha * 0.9))
    baseline = float(obs.get("forest_at_baseline_ha", geometric_area_ha * 0.95))
    return ObservedMetrics(
        observed_forest_ha=forest,
        geometric_area_ha=geometric_area_ha,
        forest_at_baseline_ha=baseline,
        deforestation_ha_since_baseline=float(obs.get("deforestation_ha_since_baseline", 0.0)),
        regional_reference_def_rate=float(obs.get("regional_reference_def_rate", 0.01)),
        biomass_tco2_low=float(obs.get("biomass_tco2_low", forest * 450)),
        biomass_tco2_high=float(obs.get("biomass_tco2_high", forest * 550)),
        years_elapsed=int(obs.get("years_elapsed", 5)),
        cloud_fraction=float(obs.get("cloud_fraction", 0.05)),
    )


def snapshot_url(polygon_geojson: dict, year: int = 2024, project: str | None = None) -> str:
    """Return a public PNG thumbnail URL of a recent Sentinel-2 true-colour composite over the
    project area, with the boundary outlined in red. Used to show a satellite image in the report."""
    import os
    import ee

    project = project or os.environ.get(_EE_PROJECT_ENV)
    try:
        ee.Initialize(project=project) if project else ee.Initialize()
    except Exception:
        ee.Initialize(project=project)

    geom = ee.Geometry(
        polygon_geojson if polygon_geojson.get("type") != "Feature" else polygon_geojson["geometry"]
    )
    s2 = (
        ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")
        .filterBounds(geom)
        .filterDate(f"{year - 1}-01-01", f"{year}-12-31")
        .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 20))
        .median()
    )
    rgb = s2.select(["B4", "B3", "B2"]).visualize(min=0, max=3000)
    outline = (
        ee.Image()
        .byte()
        .paint(ee.FeatureCollection([ee.Feature(geom)]), 1, 3)
        .visualize(palette=["#ff3b30"])
    )
    blended = rgb.blend(outline)
    return blended.getThumbURL(
        {"region": geom.bounds().getInfo(), "dimensions": 640, "format": "png"}
    )


# --- Real Google Earth Engine provider ---------------------------------------------------------

HANSEN_ASSET = "UMD/hansen/global_forest_change_2024_v1_12"
HANSEN_LATEST_YEAR = 2024
CANOPY_THRESHOLD = 30  # % tree cover to count as "forest" (standard FAO-style cutoff)
# Above-ground biomass proxy for tropical forest (t/ha). ESA CCI Biomass / GEDI can replace this.
AGB_LOW_T_HA = 150.0
AGB_HIGH_T_HA = 350.0
C_FRACTION = 0.47
CO2_PER_C = 44.0 / 12.0
_EE_PROJECT_ENV = "EE_PROJECT"


def _tco2_per_ha(agb_t_ha: float) -> float:
    return agb_t_ha * C_FRACTION * CO2_PER_C


def _observe_gee(polygon_geojson: dict, baseline_year: int) -> ObservedMetrics:
    """Pull real observed metrics from Hansen Global Forest Change over the project polygon.

    Computes forest area at baseline, current forest, deforestation since baseline (all in ha),
    and a regional reference deforestation rate from a buffer around the project. Biomass is a
    documented per-ha proxy (swap in ESA CCI Biomass / GEDI for production).
    """
    import os
    import ee

    project = os.environ.get(_EE_PROJECT_ENV)
    try:
        ee.Initialize(project=project) if project else ee.Initialize()
    except Exception:
        ee.Initialize(project=project)

    geom = ee.Geometry(polygon_geojson if polygon_geojson.get("type") != "Feature" else polygon_geojson["geometry"])
    hansen = ee.Image(HANSEN_ASSET)
    treecover = hansen.select("treecover2000")
    # lossyear is masked over no-loss pixels; unmask to 0 so the forest masks are computed correctly.
    lossyear = hansen.select("lossyear").unmask(0)
    pix = ee.Image.pixelArea()

    forest2000 = treecover.gte(CANOPY_THRESHOLD)
    base_code = max(0, baseline_year - 2000)
    loss_before_base = lossyear.gte(1).And(lossyear.lte(base_code))
    loss_since_base = lossyear.gt(base_code)  # up to latest

    forest_at_baseline = forest2000.And(loss_before_base.Not())
    loss_since = forest_at_baseline.And(loss_since_base)
    forest_now = forest_at_baseline.And(loss_since.Not())

    bands = (
        forest_at_baseline.multiply(pix).rename("base")
        .addBands(forest_now.multiply(pix).rename("now"))
        .addBands(loss_since.multiply(pix).rename("loss"))
    )
    scale = 30

    def _areas(region):
        d = bands.reduceRegion(
            reducer=ee.Reducer.sum(), geometry=region, scale=scale, maxPixels=1e10, bestEffort=True
        ).getInfo()
        return {k: (v or 0.0) / 10_000.0 for k, v in d.items()}  # m2 -> ha

    proj = _areas(geom)
    buf = _areas(geom.buffer(20_000))

    years = max(HANSEN_LATEST_YEAR - baseline_year, 1)
    geometric_area_ha = geom.area(maxError=10).getInfo() / 10_000.0
    forest_now_ha = proj["now"]
    forest_base_ha = proj["base"]
    loss_ha = proj["loss"]

    ref_rate = (buf["loss"] / buf["base"] / years) if buf["base"] > 0 else 0.0

    return ObservedMetrics(
        observed_forest_ha=forest_now_ha,
        geometric_area_ha=geometric_area_ha,
        forest_at_baseline_ha=forest_base_ha,
        deforestation_ha_since_baseline=loss_ha,
        regional_reference_def_rate=ref_rate,
        biomass_tco2_low=forest_now_ha * _tco2_per_ha(AGB_LOW_T_HA),
        biomass_tco2_high=forest_now_ha * _tco2_per_ha(AGB_HIGH_T_HA),
        years_elapsed=years,
        cloud_fraction=0.0,  # Hansen is an annual cloud-free composite; S2-based estimate optional
    )
