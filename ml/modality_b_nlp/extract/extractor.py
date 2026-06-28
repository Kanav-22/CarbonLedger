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


def _f(v: Any, default: float = 0.0) -> float:
    return float(v) if v is not None else default


def _from_dict(d: Dict[str, Any]) -> ClaimedFields:
    centroid = d.get("location_centroid")
    if isinstance(centroid, list):
        centroid = tuple(centroid)
    return ClaimedFields(
        registry_ref=str(d.get("registry_ref") or "UNKNOWN"),
        project_type=str(d.get("project_type") or "REDD+"),
        area_ha=_f(d.get("area_ha")),
        crediting_period_start=int(_f(d.get("crediting_period_start"))),
        total_claimed_credits=_f(d.get("total_claimed_credits")),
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


_NUM_RE = __import__("re").compile(r"-?\d[\d,]*\.?\d*")


def _coerce_num(v: Any) -> Any:
    """Pull a number out of values like '5,000 ha' or '4%/yr' (-> 0.04 handled by caller)."""
    if v is None or isinstance(v, (int, float)):
        return v
    if isinstance(v, str):
        m = _NUM_RE.search(v.replace(",", ""))
        if not m:
            return None
        return float(m.group().replace(",", ""))
    return v


def _coerce_centroid(v: Any) -> Any:
    """Parse a centroid into (lat, lon) floats from [lat,lon], {lat,lon}, or 'lat, lon'."""
    if v is None:
        return None
    if isinstance(v, dict):
        lat = v.get("lat", v.get("latitude"))
        lon = v.get("lon", v.get("lng", v.get("longitude")))
        v = [lat, lon]
    if isinstance(v, str):
        parts = [p for p in _NUM_RE.findall(v.replace(",", " ")) if p]
        v = parts[:2] if len(parts) >= 2 else None
    if isinstance(v, (list, tuple)) and len(v) >= 2:
        try:
            lat, lon = float(v[0]), float(v[1])
        except (TypeError, ValueError):
            return None
        if -90 <= lat <= 90 and -180 <= lon <= 180:
            return (lat, lon)
    return None


def _normalize(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Map a loosely-structured LLM JSON object onto the canonical claim schema."""
    g = lambda *keys: next((raw[k] for k in keys if k in raw and raw[k] not in (None, "", "null")), None)

    rate = _coerce_num(g("claimed_baseline_deforestation_rate", "baseline_deforestation_rate"))
    if rate is not None and rate > 1:  # model returned a percent like 4 -> 0.04
        rate = rate / 100.0

    annual = _coerce_num(g("estimated_annual_er_tco2", "annual_er", "annual_emission_reductions"))
    total = _coerce_num(g("total_claimed_credits", "total_credits", "estimated_total_er"))
    years = _coerce_num(g("crediting_period_years", "crediting_period_length", "period_years"))
    # Fallback: if total wasn't stated but annual + period length are, derive it.
    if total is None and annual is not None and years:
        total = annual * years
    # Project-type can come back verbose ("REDD+ (Reduced ...)"); keep the leading token.
    ptype = (g("project_type", "type") or "REDD+")
    for tag in ("REDD+", "ARR", "IFM"):
        if isinstance(ptype, str) and tag.lower() in ptype.lower():
            ptype = tag
            break

    out: Dict[str, Any] = {
        "registry_ref": g("registry_ref", "project_id", "vcs_id") or "UNKNOWN",
        "project_type": ptype,
        "area_ha": _coerce_num(g("area_ha", "project_area", "area")),
        "crediting_period_start": _coerce_num(g("crediting_period_start", "start_year", "baseline_year")),
        "total_claimed_credits": total,
        "estimated_annual_er_tco2": annual,
        "claimed_baseline_deforestation_rate": rate,
        "location_centroid": _coerce_centroid(g("location_centroid", "centroid", "coordinates", "location")),
    }
    if out["crediting_period_start"] is not None:
        out["crediting_period_start"] = int(out["crediting_period_start"])
    return out


def find_coordinates(text: str):
    """Best-effort scan for a (lat, lon) in real coordinate notations.

    Deliberately strict: requires a degree symbol or explicit lat/long labels, so it never mistakes
    section numbers like '1.1 Summary' or addresses like '8º andar' for coordinates.
    """
    import re

    # 1) Degree-minute-second, e.g. 8°54'00"S ... 67°18'30"W
    dms = re.search(
        r"(\d{1,3})\s*[°º]\s*(\d{1,2})\s*['′]\s*([\d.]*)\s*[\"″]?\s*([NS])"
        r".{0,20}?(\d{1,3})\s*[°º]\s*(\d{1,2})\s*['′]\s*([\d.]*)\s*[\"″]?\s*([EW])",
        text,
    )
    if dms:
        lat = (int(dms.group(1)) + int(dms.group(2)) / 60 + float(dms.group(3) or 0) / 3600)
        lon = (int(dms.group(5)) + int(dms.group(6)) / 60 + float(dms.group(7) or 0) / 3600)
        lat *= -1 if dms.group(4).upper() == "S" else 1
        lon *= -1 if dms.group(8).upper() == "W" else 1
        return (lat, lon)

    # 2) Decimal WITH a degree symbol, e.g. 8.90°S 67.30°W
    dec = re.search(
        r"(\d{1,3}\.\d+)\s*[°º]\s*([NS]).{0,20}?(\d{1,3}\.\d+)\s*[°º]\s*([EW])", text
    )
    if dec:
        lat = float(dec.group(1)) * (-1 if dec.group(2).upper() == "S" else 1)
        lon = float(dec.group(3)) * (-1 if dec.group(4).upper() == "W" else 1)
        return (lat, lon)

    # 3) Explicitly labelled decimal, e.g. "Latitude: -8.90  Longitude: -67.30"
    lab = re.search(
        r"lat(?:itude)?\s*[:=]\s*(-?\d{1,2}\.\d+).{0,25}?long?(?:itude)?\s*[:=]\s*(-?\d{1,3}\.\d+)",
        text,
        re.I,
    )
    if lab:
        return (float(lab.group(1)), float(lab.group(2)))

    return None


def _focus(text: str, max_chars: int = 14000) -> str:
    """Keep the title page + sections relevant to the claim fields, so a long PDD fits the LLM."""
    from ml.modality_b_nlp.extract.pdf_parser import relevant_excerpt

    if len(text) <= max_chars:
        return text
    head = text[:2500]
    body = relevant_excerpt(text, max_chars=max_chars - len(head))
    return (head + "\n...\n" + body)[:max_chars]


def _extract_with_ollama(pdd_text: str, model: str = "qwen2.5:3b") -> ClaimedFields:
    """Local LLM extraction (free tier). Requires a running Ollama server + the model pulled.

    The prompt enforces a strict JSON schema; we then normalize/validate the result so small
    formatting variations from the model don't break extraction. Long PDDs are focused to the
    relevant sections first (LLM context limit), and coordinates are backfilled by regex.
    """
    import ollama  # type: ignore  # noqa

    full_text = pdd_text
    pdd_text = _focus(pdd_text)

    prompt = (
        "You extract structured data from carbon-credit Project Design Documents.\n"
        "Return ONLY a JSON object with exactly these keys:\n"
        "  registry_ref (the registry/VCS project identifier EXACTLY as written in this document, "
        "or null if not clearly stated. Do NOT guess or use any example value),\n"
        "  project_type (one of 'REDD+','ARR','IFM'),\n"
        "  area_ha (number, hectares),\n"
        "  crediting_period_start (integer year),\n"
        "  crediting_period_years (integer number of years the crediting period runs, or null),\n"
        "  total_claimed_credits (number: the TOTAL tCO2e claimed over the whole crediting period; "
        "look for phrases like 'totalling X tCO2e over the crediting period' or 'estimated total emission reductions'),\n"
        "  estimated_annual_er_tco2 (number, average per year, or null),\n"
        "  claimed_baseline_deforestation_rate (number as a fraction per year, e.g. 0.04 for 4%/yr, or null),\n"
        "  location_centroid (the project's approximate centre as [latitude, longitude] in decimal "
        "degrees if any coordinates are stated, else null).\n"
        "Use null when a value is not stated. Do not invent values.\n\n"
        f"DOCUMENT:\n{pdd_text}\n\nJSON:"
    )
    resp = ollama.generate(model=model, prompt=prompt, format="json", options={"temperature": 0})
    raw = json.loads(resp["response"])
    norm = _normalize(raw)
    if norm.get("location_centroid") is None:
        norm["location_centroid"] = find_coordinates(full_text)  # regex fallback over full text
    return _from_dict(norm)
