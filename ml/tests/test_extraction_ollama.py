"""Live test of the real Ollama document extractor.

Skipped automatically when Ollama (or the qwen2.5 model) is not available, so the rest of the
suite stays green on machines without it.
"""

import pytest

MODEL = "qwen2.5:3b"


def _ollama_available() -> bool:
    try:
        import ollama

        ollama.generate(model=MODEL, prompt="say {}", format="json", options={"temperature": 0})
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _ollama_available(), reason="Ollama / qwen2.5 not available")


def test_extracts_greenacres_fields():
    from ml.modality_b_nlp.extract.extractor import extract_claims

    with open("datasets/pdds/greenacres_pdd.txt", encoding="utf-8") as f:
        text = f.read()
    c = extract_claims(text, provider="ollama")

    assert c.registry_ref == "VCS-844"
    assert c.project_type == "REDD+"
    assert c.area_ha == pytest.approx(5000, rel=0.01)
    assert c.crediting_period_start == 2019
    assert c.total_claimed_credits == pytest.approx(1_000_000, rel=0.05)
    assert c.claimed_baseline_deforestation_rate == pytest.approx(0.04, rel=0.01)


def test_real_extraction_drives_pipeline_to_rejected():
    from ml.service.pipeline import run_verification

    with open("datasets/pdds/greenacres_pdd.txt", encoding="utf-8") as f:
        pdd_text = f.read()
    polygon = {
        "type": "Polygon",
        "coordinates": [[[0, 0], [0.0636, 0], [0.0636, 0.0636], [0, 0.0636], [0, 0]]],
    }
    obs = {
        "observed_forest_ha": 2300,
        "forest_at_baseline_ha": 2500,
        "deforestation_ha_since_baseline": 300,
        "regional_reference_def_rate": 0.01,
        "biomass_tco2_low": 900_000,
        "biomass_tco2_high": 1_150_000,
        "years_elapsed": 5,
        "cloud_fraction": 0.1,
    }
    r = run_verification(
        project_id=1,
        pdd_hash="0x" + "11" * 32,
        polygon_hash="0x" + "22" * 32,
        polygon_geojson=polygon,
        claim_source=pdd_text,
        observations=obs,
        provider_b="ollama",
    )
    assert r.grade >= 3  # C or worse — over-credited
