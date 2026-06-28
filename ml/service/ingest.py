"""Ingest an arbitrary real PDD (PDF bytes): parse -> extract claims -> resolve a boundary ->
store for verification. Returns the on-chain hashes + the extracted claims + the boundary trust.

This is what makes "bring any real PDD" work: it does not require the project to be pre-loaded;
it derives the boundary from the registry, the PDD's own coordinates, or a supplied polygon.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from typing import Any, Dict, Optional

from ml.common.hashing import input_bundle_hash
from ml.common.boundary import resolve_boundary
from ml.modality_b_nlp.extract.pdf_parser import pdf_bytes_to_text
from ml.modality_b_nlp.extract.extractor import extract_claims
from ml.service import store


def _sha256_hex(data: bytes) -> str:
    return "0x" + hashlib.sha256(data).hexdigest()


def _canonical_polygon(polygon: Dict[str, Any]) -> bytes:
    return json.dumps(polygon, sort_keys=True, separators=(",", ":")).encode()


def ingest_pdf(
    pdf_bytes: bytes,
    registry_ref: Optional[str] = None,
    user_polygon: Optional[Dict[str, Any]] = None,
    user_centroid: Optional[tuple] = None,
    user_area_ha: Optional[float] = None,
    provider_a: str = "gee",
    provider_b: str = "ollama",
) -> Dict[str, Any]:
    text = pdf_bytes_to_text(pdf_bytes)
    claims = extract_claims(text, provider=provider_b)

    # Only an explicitly-supplied registry_ref is trusted to select an authoritative boundary.
    # The LLM-extracted ref is informational only (it can be wrong/hallucinated), so it must NOT
    # pick a boundary — otherwise a misread id could verify against the wrong project's polygon.
    boundary = resolve_boundary(
        registry_ref,
        claims.location_centroid,
        claims.area_ha,
        user_polygon=user_polygon,
        user_centroid=user_centroid,
        user_area_ha=user_area_ha,
    )
    polygon = boundary["polygon_geojson"]

    pdd_hash = _sha256_hex(pdf_bytes)
    polygon_hash = _sha256_hex(_canonical_polygon(polygon))

    store.put(
        pdd_hash,
        polygon_hash,
        {
            "polygon_geojson": polygon,
            "claim_source": text,
            "observations": None,
            "provider_a": provider_a,
            "provider_b": provider_b,
            "report_cid": f"ipfs://report/{claims.registry_ref}",
        },
    )

    return {
        "registry_ref": claims.registry_ref,
        "pdd_hash": pdd_hash,
        "polygon_hash": polygon_hash,
        "input_bundle_hash": input_bundle_hash(pdd_hash, polygon_hash),
        "claims": asdict(claims),
        "polygon_geojson": polygon,
        "boundary_source": boundary["source"],
        "trust": boundary["trust"],
        "note": boundary["note"],
    }
