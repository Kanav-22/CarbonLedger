"""Test the service content-store + verify-by-hash wiring (what the dApp+relayer exercise).

Uses mock providers so it is fast and portable; the live ollama/gee paths are covered by their
own guarded tests.
"""

import os
import tempfile

# Point the store at a temp file before importing it.
os.environ["CL_STORE_PATH"] = os.path.join(tempfile.gettempdir(), "cl_store_test.json")

from ml.service import store  # noqa: E402
from ml.service.pipeline import run_verification  # noqa: E402
from ml.common.hashing import input_bundle_hash  # noqa: E402

PDD_HASH = "0x" + "aa" * 32
POLYGON_HASH = "0x" + "bb" * 32


def test_store_roundtrip_and_verify_by_hash():
    polygon = {
        "type": "Polygon",
        "coordinates": [[[0, 0], [0.0636, 0], [0.0636, 0.0636], [0, 0.0636], [0, 0]]],
    }
    claim = {
        "registry_ref": "VCS-844", "project_type": "REDD+", "area_ha": 5000,
        "crediting_period_start": 2019, "total_claimed_credits": 1_000_000,
        "claimed_baseline_deforestation_rate": 0.04,
    }
    observations = {
        "observed_forest_ha": 2300, "forest_at_baseline_ha": 2500,
        "deforestation_ha_since_baseline": 300, "regional_reference_def_rate": 0.01,
        "biomass_tco2_low": 900_000, "biomass_tco2_high": 1_150_000,
        "years_elapsed": 5, "cloud_fraction": 0.1,
    }

    key = store.put(
        PDD_HASH, POLYGON_HASH,
        {"polygon_geojson": polygon, "claim_source": claim, "observations": observations,
         "provider_a": "mock", "provider_b": "mock"},
    )
    assert key == input_bundle_hash(PDD_HASH, POLYGON_HASH).lower()

    rec = store.get(key)
    assert rec is not None and rec["pdd_hash"] == PDD_HASH

    # The relayer resolves by hash, then runs the pipeline on the stored inputs.
    result = run_verification(
        project_id=7,
        pdd_hash=rec["pdd_hash"],
        polygon_hash=rec["polygon_hash"],
        polygon_geojson=rec["polygon_geojson"],
        claim_source=rec["claim_source"],
        observations=rec.get("observations"),
        provider_a=rec["provider_a"],
        provider_b=rec["provider_b"],
    )
    assert result.grade >= 3  # over-credited -> flagged
    # The verdict's input binding equals the on-chain bundle hash the relayer checks.
    assert result.input_data_hash.lower() == key
