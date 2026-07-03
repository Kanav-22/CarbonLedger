"""End-to-end test of the off-chain verification pipeline (modality B + A + reconciliation)."""

from ml.service.pipeline import run_verification
from ml.common.hashing import input_bundle_hash

PDD_HASH = "0x" + "11" * 32
POLYGON_HASH = "0x" + "22" * 32


def _box(side_deg: float, lon0: float = 0.0, lat0: float = 0.0) -> dict:
    return {
        "type": "Polygon",
        "coordinates": [[
            [lon0, lat0],
            [lon0 + side_deg, lat0],
            [lon0 + side_deg, lat0 + side_deg],
            [lon0, lat0 + side_deg],
            [lon0, lat0],
        ]],
    }


def test_pipeline_flags_greenacres():
    # ~5000 ha box.
    polygon = _box(0.0636)
    claim = {
        "registry_ref": "VCS-GreenAcres",
        "project_type": "REDD+",
        "area_ha": 5000,
        "crediting_period_start": 2019,
        "total_claimed_credits": 1_000_000,
        "claimed_baseline_deforestation_rate": 0.04,
    }
    observations = {
        "observed_forest_ha": 2300,
        "forest_at_baseline_ha": 2500,
        "deforestation_ha_since_baseline": 300,
        "regional_reference_def_rate": 0.01,
        "biomass_tco2_low": 900_000,
        "biomass_tco2_high": 1_150_000,
        "years_elapsed": 5,
        "cloud_fraction": 0.1,
    }

    result = run_verification(
        project_id=1,
        pdd_hash=PDD_HASH,
        polygon_hash=POLYGON_HASH,
        polygon_geojson=polygon,
        claim_source=claim,
        observations=observations,
        provider_a="mock",
        provider_b="mock",
    )

    # Over-credited -> high grade (3=C,4=D,5=Rejected)
    assert result.grade >= 3, result.report_markdown
    assert result.packed["creditInflationX"] > 2 * 10_000
    # input hash binding is reproducible and matches the canonical function
    assert result.input_data_hash == input_bundle_hash(PDD_HASH, POLYGON_HASH)
    # model commitment is a 32-byte hex
    assert result.model_weights_hash.startswith("0x") and len(result.model_weights_hash) == 66


def test_pipeline_passes_clean_project():
    polygon = _box(0.0285)  # ~1000 ha
    claim = {
        "registry_ref": "VCS-Clean",
        "project_type": "REDD+",
        "area_ha": 1000,
        "crediting_period_start": 2019,
        "total_claimed_credits": 23_000,
        "claimed_baseline_deforestation_rate": 0.011,
    }
    observations = {
        "observed_forest_ha": 980,
        "forest_at_baseline_ha": 1000,
        "deforestation_ha_since_baseline": 5,
        "regional_reference_def_rate": 0.01,
        "biomass_tco2_low": 400_000,
        "biomass_tco2_high": 490_000,
        "years_elapsed": 5,
        "cloud_fraction": 0.05,
    }
    result = run_verification(
        project_id=2,
        pdd_hash=PDD_HASH,
        polygon_hash=POLYGON_HASH,
        polygon_geojson=polygon,
        claim_source=claim,
        observations=observations,
        provider_a="mock",
        provider_b="mock",
    )
    assert result.grade == 1, result.report_markdown  # Grade A
