"""Targeted extraction of the claimed baseline deforestation RATE from a PDD.

The baseline rate is the hardest field: PDDs bury it in tables/figures as ha/yr or %/yr,
so the generic claim-field extractor (extractor.py) usually misses it. This module locates
the densest baseline-rate region of the document, then runs a narrow LLM prompt over just
that window, and normalises the answer to a fraction-per-year (e.g. 0.04 == 4%/yr), using
the project area to convert a ha/yr figure when only that is given.

Used by datasets/pdds/extract_west_claims.py; returns None when nothing defensible is found.
"""

from __future__ import annotations

import json
import re
from typing import List, Optional, Tuple

_KEYS = [
    "baseline deforestation rate", "reference region deforestation",
    "projected deforestation rate", "annual deforestation rate",
    "rate of deforestation", "baseline rate", "deforestation rate",
]
_RATE_TOKEN = re.compile(r"\d[\d,\.]*\s*(?:%|percent|ha)\s*(?:/|per\s+)?\s*(?:yr|year|annum)", re.I)


def _windows(text: str, half: int = 1400) -> List[Tuple[int, str]]:
    """Return (score, window) candidates ranked by density of rate-like tokens."""
    low = text.lower()
    spots: List[int] = []
    for k in _KEYS:
        start = 0
        while True:
            i = low.find(k, start)
            if i < 0:
                break
            spots.append(i)
            start = i + len(k)
    out: List[Tuple[int, str]] = []
    seen: List[int] = []
    for i in sorted(spots):
        if any(abs(i - s) < half for s in seen):
            continue
        seen.append(i)
        w = text[max(0, i - 250): i + half]
        score = len(_RATE_TOKEN.findall(w))
        if score:
            out.append((score, w))
    out.sort(key=lambda t: -t[0])
    return out[:3]


# Plausibility bound: real REDD+ baseline deforestation rates are well under ~15%/yr even
# when inflated; values above this are almost always extraction errors (a stray percentage
# or a cumulative/total figure), so we reject rather than inject them.
_MAX_PLAUSIBLE = 0.15


def _norm_rate(pct_per_year: Optional[float], ha_per_year: Optional[float],
               area_ha: Optional[float]) -> Optional[float]:
    if pct_per_year is not None and pct_per_year > 0:
        r = pct_per_year / 100.0
        return r if 0 < r <= _MAX_PLAUSIBLE else None
    if ha_per_year is not None and ha_per_year > 0 and area_ha and area_ha > 0:
        r = ha_per_year / area_ha
        return r if 0 < r <= _MAX_PLAUSIBLE else None
    return None


def extract_baseline_rate(text: str, area_ha: Optional[float] = None,
                          model: str = "qwen2.5:3b") -> Optional[float]:
    """Return the claimed baseline deforestation rate as a fraction/yr, or None."""
    cands = _windows(text)
    if not cands:
        return None
    import ollama  # type: ignore

    excerpt = "\n---\n".join(w for _, w in cands)[:6000]
    prompt = (
        "From this excerpt of a REDD+ Project Design Document, extract the project's "
        "BASELINE (counterfactual / business-as-usual) annual deforestation rate.\n"
        "Return ONLY JSON with keys: rate_pct_per_year (number, e.g. 4.0 for 4%/yr, or null), "
        "rate_ha_per_year (number of hectares deforested per year in the baseline, or null). "
        "Use the baseline/reference-region rate, NOT the with-project rate. Null if not stated.\n\n"
        f"EXCERPT:\n{excerpt}\n\nJSON:"
    )
    try:
        resp = ollama.generate(model=model, prompt=prompt, format="json",
                               options={"temperature": 0})
        d = json.loads(resp["response"])
    except Exception:
        return None

    def _num(v):
        if isinstance(v, (int, float)):
            return float(v)
        if isinstance(v, str):
            m = re.search(r"-?\d[\d,]*\.?\d*", v.replace(",", ""))
            return float(m.group()) if m else None
        return None

    return _norm_rate(_num(d.get("rate_pct_per_year")), _num(d.get("rate_ha_per_year")), area_ha)
