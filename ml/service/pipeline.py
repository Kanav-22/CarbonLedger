"""Verification pipeline core — the off-chain computation the relayer invokes.

run_verification(...) runs modality B (claims) + modality A (observed) + reconciliation, and
returns everything the relayer needs to call VerificationOracle.fulfillVerification:
  - the packed on-chain report tuple,
  - the model-weights commitment,
  - the recomputed input-data hash (bound to the anchored evidence),
  - the human-readable markdown.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional

from ml.common.hashing import input_bundle_hash, model_weights_hash
from ml.modality_b_nlp.extract.extractor import extract_claims
from ml.modality_a_vision.infer.observe import observe
from ml.reconciliation.report import build_report, pack_for_chain, to_markdown

# Files that define the committed models. With mock providers these are absent and the
# commitment hashes their names (stable + reproducible). Real weights drop in here later.
MODEL_PATHS = (
    "ml/modality_a_vision/models/eurosat_vit/model.safetensors",
    "ml/modality_b_nlp/models/extractor.json",
)


@dataclass
class VerificationResult:
    project_id: int
    packed: Dict[str, Any]
    model_weights_hash: str
    input_data_hash: str
    report_markdown: str
    grade: int


def run_verification(
    project_id: int,
    pdd_hash: str,
    polygon_hash: str,
    polygon_geojson: dict,
    claim_source: Any,
    *,
    observations: Optional[Dict[str, Any]] = None,
    provider_b: str = "mock",
    provider_a: str = "mock",
    report_cid: str = "ipfs://pending",
) -> VerificationResult:
    claimed = extract_claims(claim_source, provider=provider_b)
    observed = observe(
        polygon_geojson,
        baseline_year=claimed.crediting_period_start,
        provider=provider_a,
        observations=observations,
    )

    report = build_report(claimed, observed)
    packed = pack_for_chain(report, report_cid)

    mw_hash = model_weights_hash(MODEL_PATHS)
    in_hash = input_bundle_hash(pdd_hash, polygon_hash)

    # Stamp commitments into the packed tuple (the oracle re-stamps/validates these too).
    packed["modelWeightsHash"] = mw_hash
    packed["inputDataHash"] = in_hash

    return VerificationResult(
        project_id=project_id,
        packed=packed,
        model_weights_hash=mw_hash,
        input_data_hash=in_hash,
        report_markdown=to_markdown(report),
        grade=int(report.grade),
    )
