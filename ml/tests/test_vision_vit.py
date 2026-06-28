"""Live test of the ViT modality-A provider (real Sentinel-2 imagery -> ViT -> forest fraction).

Skipped unless the fine-tuned ViT exists AND Earth Engine is available.
"""

import os
import pytest

MODEL_DIR = os.path.join("ml", "modality_a_vision", "models", "eurosat_vit")


def _ready() -> bool:
    if not os.path.isdir(MODEL_DIR):
        return False
    try:
        import ee

        proj = os.environ.get("EE_PROJECT")
        ee.Initialize(project=proj) if proj else ee.Initialize()
        ee.Number(1).getInfo()
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _ready(), reason="ViT model or Earth Engine not available")

POLYGON = {
    "type": "Polygon",
    "coordinates": [[[112.0, -2.8], [112.0636, -2.8], [112.0636, -2.7364], [112.0, -2.7364], [112.0, -2.8]]],
}


def test_vit_sees_forest_on_intact_polygon():
    from ml.modality_a_vision.infer.observe import observe

    m = observe(POLYGON, baseline_year=2019, provider="vit")
    # Intact rainforest: the ViT should classify most of the tile as forest.
    frac = m.observed_forest_ha / max(m.geometric_area_ha, 1e-9)
    assert 0.0 <= frac <= 1.0
    assert frac > 0.5, f"expected mostly-forest, got fraction {frac:.2f}"
