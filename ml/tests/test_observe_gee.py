"""Live test of the real Google Earth Engine satellite provider (modality A).

Skipped automatically when Earth Engine is not available/authenticated, so the suite stays green
on machines without it. Set EE_PROJECT or run `earthengine set_project <id>` first.
"""

import os
import pytest


def _ee_available() -> bool:
    try:
        import ee

        proj = os.environ.get("EE_PROJECT")
        ee.Initialize(project=proj) if proj else ee.Initialize()
        ee.Number(1).add(1).getInfo()
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _ee_available(), reason="Earth Engine not available")

# Intact rainforest polygon, Central Kalimantan, Borneo (~5000 ha).
POLYGON = {
    "type": "Polygon",
    "coordinates": [[[112.0, -2.8], [112.0636, -2.8], [112.0636, -2.7364], [112.0, -2.7364], [112.0, -2.8]]],
}


def test_gee_returns_real_forest_metrics():
    from ml.modality_a_vision.infer.observe import observe

    m = observe(POLYGON, baseline_year=2019, provider="gee")
    # Geometry is exact ~5000 ha; the area is mostly forest.
    assert 4500 < m.geometric_area_ha < 5500
    assert m.observed_forest_ha > 3000
    assert m.forest_at_baseline_ha > 3000
    assert m.years_elapsed == 5
    assert m.regional_reference_def_rate >= 0.0


def test_gee_drives_pipeline_flags_overstated_threat():
    from ml.service.pipeline import run_verification

    # Use a dict claim (mock B) so this test isolates the real GEE -> pipeline path.
    claim = {
        "registry_ref": "VCS-844", "project_type": "REDD+", "area_ha": 5000,
        "crediting_period_start": 2019, "total_claimed_credits": 1_000_000,
        "claimed_baseline_deforestation_rate": 0.04,
    }
    r = run_verification(
        project_id=1,
        pdd_hash="0x" + "11" * 32,
        polygon_hash="0x" + "22" * 32,
        polygon_geojson=POLYGON,
        claim_source=claim,
        provider_b="mock",
        provider_a="gee",
    )
    # Real intact forest + a PDD claiming 4%/yr threat => over-credited (threat overstated).
    assert r.grade >= 3
