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
    raise ValueError(f"Unknown provider: {provider}")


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


def _observe_gee(polygon_geojson: dict, baseline_year: int) -> ObservedMetrics:
    raise NotImplementedError(
        "GEE provider requires earthengine-api + authentication; see ml/requirements.txt. "
        "Use provider='mock' with staged observations for offline runs."
    )
