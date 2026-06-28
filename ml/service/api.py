"""FastAPI verification service — drives the real two-transformer pipeline for the dApp.

Endpoints:
  GET  /health      -> liveness
  GET  /model_hash  -> the model-weights commitment the regulator must allow-list on-chain
  POST /submit      -> store a project's PDD/polygon + provider choice (dApp calls this before
                       registering on-chain), keyed by the input-bundle hash
  POST /verify      -> resolve a project's stored inputs by input_data_hash, run modality B + A +
                       reconciliation, return the packed on-chain report + commitments (relayer calls this)

Run: uvicorn ml.service.api:app --port 8000
(The pipeline core has no web deps and is unit-tested directly; FastAPI is only the transport.)
"""

from __future__ import annotations

from typing import Any, Dict, Optional

try:
    from fastapi import FastAPI, HTTPException
    from fastapi.middleware.cors import CORSMiddleware
    from pydantic import BaseModel
except Exception:  # pragma: no cover - web deps optional for the core
    FastAPI = None  # type: ignore
    BaseModel = object  # type: ignore

import base64

from ml.common.hashing import model_weights_hash, input_bundle_hash
from ml.common.registry import resolve_project, list_projects, ProjectNotFound
from ml.common.boundary import NoBoundary
from ml.service.pipeline import run_verification, MODEL_PATHS
from ml.service.ingest import ingest_pdf
from ml.service import store


if FastAPI is not None:

    class SubmitRequest(BaseModel):
        pdd_hash: str
        polygon_hash: str
        polygon_geojson: Dict[str, Any]
        claim_source: Any  # PDD text (ollama) or a claim dict (mock)
        observations: Optional[Dict[str, Any]] = None
        provider_a: str = "gee"
        provider_b: str = "ollama"
        report_cid: str = "ipfs://pending"

    class VerifyRequest(BaseModel):
        project_id: int
        input_data_hash: str

    class ResolveRequest(BaseModel):
        registry_ref: str
        provider_a: str = "gee"
        provider_b: str = "ollama"

    class IngestPdfRequest(BaseModel):
        pdf_base64: str
        registry_ref: Optional[str] = None
        polygon_geojson: Optional[Dict[str, Any]] = None
        latitude: Optional[float] = None
        longitude: Optional[float] = None
        area_ha: Optional[float] = None
        provider_a: str = "gee"
        provider_b: str = "ollama"

    app = FastAPI(title="Carbon Ledger Verification Service")

    # Allow the local dApp (Vite dev server / any localhost origin) to call the service.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health")
    def health() -> Dict[str, str]:
        return {"status": "ok"}

    @app.get("/projects")
    def projects() -> Dict[str, Any]:
        return {"registry_refs": list_projects()}

    @app.post("/resolve")
    def resolve(req: ResolveRequest) -> Dict[str, Any]:
        """Authoritative resolution: fetch the official PDD + boundary for a registry id, store them
        for verification, and return the content hashes the dApp anchors on-chain. The developer
        cannot alter these — this is what closes the self-inspection gap."""
        try:
            rec = resolve_project(req.registry_ref)
        except ProjectNotFound:
            raise HTTPException(status_code=404, detail=f"Unknown registry ref {req.registry_ref}")

        store.put(
            rec["pdd_hash"],
            rec["polygon_hash"],
            {
                "polygon_geojson": rec["polygon_geojson"],
                "claim_source": rec["pdd_text"],
                "observations": None,
                "provider_a": req.provider_a,
                "provider_b": req.provider_b,
                "report_cid": f"ipfs://report/{req.registry_ref}",
            },
        )
        return {
            "registry_ref": rec["registry_ref"],
            "pdd_hash": rec["pdd_hash"],
            "polygon_hash": rec["polygon_hash"],
            "input_bundle_hash": input_bundle_hash(rec["pdd_hash"], rec["polygon_hash"]),
            "pdd_text": rec["pdd_text"],
            "polygon_geojson": rec["polygon_geojson"],
        }

    @app.get("/model_hash")
    def model_hash() -> Dict[str, str]:
        return {"modelWeightsHash": model_weights_hash(MODEL_PATHS)}

    @app.get("/snapshot")
    def snapshot(registry_ref: str) -> Dict[str, str]:
        """Public Sentinel-2 thumbnail URL of the project area (boundary outlined) for the report."""
        try:
            rec = resolve_project(registry_ref)
        except ProjectNotFound:
            raise HTTPException(status_code=404, detail=f"Unknown registry ref {registry_ref}")
        from ml.modality_a_vision.infer.observe import snapshot_url
        try:
            return {"url": snapshot_url(rec["polygon_geojson"])}
        except Exception as e:
            raise HTTPException(status_code=502, detail=f"snapshot failed: {e}")

    @app.post("/submit")
    def submit(req: SubmitRequest) -> Dict[str, str]:
        key = store.put(
            req.pdd_hash,
            req.polygon_hash,
            {
                "polygon_geojson": req.polygon_geojson,
                "claim_source": req.claim_source,
                "observations": req.observations,
                "provider_a": req.provider_a,
                "provider_b": req.provider_b,
                "report_cid": req.report_cid,
            },
        )
        return {"input_bundle_hash": key}

    @app.post("/ingest_pdf")
    def ingest(req: IngestPdfRequest) -> Dict[str, Any]:
        """Ingest an arbitrary PDD (base64 PDF): parse, extract claims, resolve a boundary, store.
        Returns the on-chain hashes + extracted claims + boundary trust level."""
        try:
            data = base64.b64decode(req.pdf_base64)
        except Exception:
            raise HTTPException(status_code=400, detail="pdf_base64 is not valid base64")
        centroid = (
            (req.latitude, req.longitude)
            if req.latitude is not None and req.longitude is not None
            else None
        )
        try:
            return ingest_pdf(
                data,
                registry_ref=req.registry_ref,
                user_polygon=req.polygon_geojson,
                user_centroid=centroid,
                user_area_ha=req.area_ha,
                provider_a=req.provider_a,
                provider_b=req.provider_b,
            )
        except NoBoundary as e:
            raise HTTPException(status_code=422, detail=str(e))

    @app.post("/verify")
    def verify(req: VerifyRequest) -> Dict[str, Any]:
        rec = store.get(req.input_data_hash)
        if rec is None:
            raise HTTPException(status_code=404, detail="No submitted inputs for that input_data_hash")
        result = run_verification(
            project_id=req.project_id,
            pdd_hash=rec["pdd_hash"],
            polygon_hash=rec["polygon_hash"],
            polygon_geojson=rec["polygon_geojson"],
            claim_source=rec["claim_source"],
            observations=rec.get("observations"),
            provider_a=rec.get("provider_a", "gee"),
            provider_b=rec.get("provider_b", "ollama"),
            report_cid=rec.get("report_cid", "ipfs://pending"),
        )
        return {
            "project_id": result.project_id,
            "packed": result.packed,
            "modelWeightsHash": result.model_weights_hash,
            "inputDataHash": result.input_data_hash,
            "grade": result.grade,
            "reportMarkdown": result.report_markdown,
        }
