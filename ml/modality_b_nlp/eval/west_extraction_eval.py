"""Extraction ACCURACY vs COVERAGE on the 17 real West PDDs (mentor ask).

Coverage alone ("a value was returned for 12/17 projects") does not say whether the value
is *right*. This script separates three outcomes per field:

  - correct : a value was returned and it agrees with an independent reference,
  - wrong   : a value was returned but disagrees with the reference (a plausible-looking
              hallucination) — the dangerous case coverage hides,
  - missing : no value was returned (a coverage miss, at least it is honest).

References are independent of the extractor:
  - area_ha           -> the archive polygon area (KML_ha) from West's replication archive,
  - total_claimed_credits -> the registry issued-credit volume (West Table S4). NOTE these are
              *projected total* vs *issued*; they are usually the same order of magnitude but
              not identical, so we score credits with a loose 2x band and flag it as a proxy.

Reads the already-extracted `datasets/pdds/west/extracted_claims.json` (Qwen2.5 output), so it
is fast and reproducible; re-run the extractor to refresh that file.
"""

from __future__ import annotations

import json
import os
from typing import Dict, List, Optional

from ml.evaluation.benchmark_west import _archive_observed, _load_ground_truth

_HERE = os.path.dirname(__file__)
_ROOT = os.path.abspath(os.path.join(_HERE, "..", "..", ".."))
EXTRACTED = os.path.join(_ROOT, "datasets", "pdds", "west", "extracted_claims.json")

AREA_TOL = 0.25   # extracted area within 25% of the archive polygon => "correct"
CREDIT_BAND = 2.0  # issued vs projected differ; accept within a 2x band (proxy)


def _issued_by_project() -> Dict[tuple, float]:
    out = {}
    for g in _load_ground_truth():
        out[(g["country"], g["west_id"])] = float(g["issued_credits_mgco2"] or 0.0) * 1e6
    return out


def _classify(value: Optional[float], reference: Optional[float], rel_tol: float,
              band: Optional[float] = None) -> str:
    """correct | wrong | missing (given an independent reference)."""
    if value is None or value == 0:
        return "missing"
    if reference is None or reference <= 0:
        return "no-ref"
    if band is not None:  # multiplicative band (for credits proxy)
        ratio = value / reference
        return "correct" if (1 / band) <= ratio <= band else "wrong"
    return "correct" if abs(value - reference) <= rel_tol * reference else "wrong"


def evaluate() -> Dict[str, object]:
    data = json.load(open(EXTRACTED, encoding="utf-8"))
    issued = _issued_by_project()
    rows: List[dict] = []
    for e in data:
        country, wid = e["country"], e["west_id"]
        try:
            _, kml_area = _archive_observed(country, wid)
        except Exception:
            kml_area = None
        area = float(e.get("area_ha") or 0.0)
        credits = float(e.get("total_claimed_credits") or 0.0)
        start = int(e.get("crediting_period_start") or 0)
        rate = e.get("claimed_baseline_deforestation_rate")
        rows.append({
            "project": f"{country}-{wid}",
            "area_outcome": _classify(area or None, kml_area, AREA_TOL),
            "area": area, "kml": kml_area,
            "credit_outcome": _classify(credits or None, issued.get((country, wid)), 0.0, band=CREDIT_BAND),
            "start_present": start > 2000,
            "rate_present": rate is not None,
        })

    n = len(rows)
    def frac(key, val):
        return sum(1 for r in rows if r[key] == val) / n if n else 0.0

    summary = {
        "n": n,
        # area (has an independent reference -> full accuracy breakdown)
        "area_correct": frac("area_outcome", "correct"),
        "area_wrong": frac("area_outcome", "wrong"),
        "area_missing": frac("area_outcome", "missing"),
        # credits (proxy reference -> loose band)
        "credit_correct": frac("credit_outcome", "correct"),
        "credit_wrong": frac("credit_outcome", "wrong"),
        "credit_missing": frac("credit_outcome", "missing"),
        # coverage-only fields (no independent truth for the value)
        "start_coverage": sum(1 for r in rows if r["start_present"]) / n if n else 0.0,
        "rate_coverage": sum(1 for r in rows if r["rate_present"]) / n if n else 0.0,
    }
    return {"rows": rows, "summary": summary}


def main() -> None:
    res = evaluate()
    s = res["summary"]
    print(f"# Modality-B extraction: accuracy vs coverage on {s['n']} real West PDDs\n")
    print("Area (vs archive KML_ha, 25% tol):   "
          f"correct {s['area_correct']:.0%} | wrong {s['area_wrong']:.0%} | missing {s['area_missing']:.0%}")
    print("Credits (vs issued, 2x band, proxy): "
          f"correct {s['credit_correct']:.0%} | wrong {s['credit_wrong']:.0%} | missing {s['credit_missing']:.0%}")
    print(f"Start-year coverage: {s['start_coverage']:.0%}   Baseline-rate coverage: {s['rate_coverage']:.0%}")
    print("\n| Project | area | KML_ha | area | credits |")
    print("|---|---|---|---|---|")
    for r in res["rows"]:
        kml = f"{r['kml']:,.0f}" if r["kml"] else "—"
        print(f"| {r['project']} | {r['area']:,.0f} | {kml} | {r['area_outcome']} | {r['credit_outcome']} |")


if __name__ == "__main__":
    main()
