"""Modality B — extract a project's *claimed* fields from its Project Design Document.

Provider pattern so the heavy LLM is swappable and the pipeline runs offline:
  - "mock"   : reads a structured JSON stub (used for local end-to-end runs / tests).
  - "ollama" : local Qwen2.5 extraction (free tier) — implemented as a thin stub that is only
               exercised when an Ollama server is reachable.

Both return a ClaimedFields. Production extraction adds PDF parsing (pymupdf/pdfplumber) +
strict-JSON-schema prompting + validators; the schema and return type are already fixed here.
"""

from __future__ import annotations

import json
from typing import Any, Dict

from ml.common.schemas import ClaimedFields

# Canonical field set the extractor is responsible for.
CLAIM_FIELDS = (
    "registry_ref",
    "project_type",
    "area_ha",
    "crediting_period_start",
    "total_claimed_credits",
    "estimated_annual_er_tco2",
    "claimed_baseline_deforestation_rate",
    "location_centroid",
)


def _from_dict(d: Dict[str, Any]) -> ClaimedFields:
    centroid = d.get("location_centroid")
    if isinstance(centroid, list):
        centroid = tuple(centroid)
    return ClaimedFields(
        registry_ref=str(d["registry_ref"]),
        project_type=str(d.get("project_type", "REDD+")),
        area_ha=float(d["area_ha"]),
        crediting_period_start=int(d["crediting_period_start"]),
        total_claimed_credits=float(d["total_claimed_credits"]),
        estimated_annual_er_tco2=(
            float(d["estimated_annual_er_tco2"]) if d.get("estimated_annual_er_tco2") is not None else None
        ),
        claimed_baseline_deforestation_rate=(
            float(d["claimed_baseline_deforestation_rate"])
            if d.get("claimed_baseline_deforestation_rate") is not None
            else None
        ),
        location_centroid=centroid,
        confidence=d.get("confidence", {f: 1.0 for f in CLAIM_FIELDS}),
    )


def extract_claims(source: Any, provider: str = "mock") -> ClaimedFields:
    """Extract ClaimedFields from `source`.

    For provider="mock", `source` is a dict or a path to a JSON file with the claimed fields.
    """
    if provider == "mock":
        if isinstance(source, str):
            with open(source, "r", encoding="utf-8") as f:
                source = json.load(f)
        if not isinstance(source, dict):
            raise TypeError("mock provider expects a dict or JSON file path")
        return _from_dict(source)

    if provider == "ollama":
        return _extract_with_ollama(source)

    raise ValueError(f"Unknown provider: {provider}")


def _extract_with_ollama(pdd_text: str, model: str = "qwen2.5") -> ClaimedFields:
    """Local LLM extraction (free tier). Requires a running Ollama server + the model pulled.

    Kept minimal; the prompt enforces a strict JSON schema and we validate via _from_dict.
    """
    import ollama  # type: ignore  # noqa

    schema_hint = ", ".join(CLAIM_FIELDS)
    prompt = (
        "Extract these fields from the carbon project design document as strict JSON "
        f"({schema_hint}). Use null when unknown. Rates are fractions per year.\n\n"
        f"DOCUMENT:\n{pdd_text}\n\nJSON:"
    )
    resp = ollama.generate(model=model, prompt=prompt, format="json")
    return _from_dict(json.loads(resp["response"]))
