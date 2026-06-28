"""FastAPI wrapper around the verification pipeline.

POST /verify  -> runs modality B + A + reconciliation, returns the packed on-chain report tuple,
                 model/input commitments, and the markdown. The relayer calls this.

Run: uvicorn ml.service.api:app --port 8000
(Requires fastapi + uvicorn; see ml/requirements.txt. The pipeline core itself has no web deps
 and is unit-tested directly in ml/tests/test_pipeline.py.)
"""

from __future__ import annotations

from typing import Any, Dict, Optional

try:
    from fastapi import FastAPI
    from pydantic import BaseModel
except Exception:  # pragma: no cover - web deps optional for the core
    FastAPI = None  # type: ignore
    BaseModel = object  # type: ignore

from ml.service.pipeline import run_verification


if FastAPI is not None:

    class VerifyRequest(BaseModel):
        project_id: int
        pdd_hash: str
        polygon_hash: str
        polygon_geojson: Dict[str, Any]
        claim_source: Dict[str, Any]
        observations: Optional[Dict[str, Any]] = None
        provider_a: str = "mock"
        provider_b: str = "mock"
        report_cid: str = "ipfs://pending"

    app = FastAPI(title="Carbon Ledger Verification Service")

    @app.get("/health")
    def health() -> Dict[str, str]:
        return {"status": "ok"}

    @app.post("/verify")
    def verify(req: VerifyRequest) -> Dict[str, Any]:
        result = run_verification(
            project_id=req.project_id,
            pdd_hash=req.pdd_hash,
            polygon_hash=req.polygon_hash,
            polygon_geojson=req.polygon_geojson,
            claim_source=req.claim_source,
            observations=req.observations,
            provider_a=req.provider_a,
            provider_b=req.provider_b,
            report_cid=req.report_cid,
        )
        return {
            "project_id": result.project_id,
            "packed": result.packed,
            "modelWeightsHash": result.model_weights_hash,
            "inputDataHash": result.input_data_hash,
            "grade": result.grade,
            "reportMarkdown": result.report_markdown,
        }
