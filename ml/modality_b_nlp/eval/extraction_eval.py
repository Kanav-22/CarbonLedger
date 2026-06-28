"""Gold-set evaluation for the document extractor (modality B).

Runs the real extractor over each PDD in the gold set and reports per-field accuracy. Add more
entries to ml/modality_b_nlp/eval/gold_set/ (one JSON per hand-labeled Verra PDD) to grow the
benchmark toward the thesis's ~20-50 PDD gold set.

Usage:  python -m ml.modality_b_nlp.eval.extraction_eval
"""

from __future__ import annotations

import glob
import json
import os
from dataclasses import asdict
from typing import Any, Dict, List

from ml.modality_b_nlp.extract.extractor import extract_claims

GOLD_DIR = os.path.join("ml", "modality_b_nlp", "eval", "gold_set")

# (field, comparison) — "exact" or relative-tolerance float.
FIELDS = {
    "registry_ref": "exact",
    "project_type": "exact",
    "area_ha": "num",
    "crediting_period_start": "exact",
    "total_claimed_credits": "num",
    "claimed_baseline_deforestation_rate": "num",
}
REL_TOL = 0.05


def _match(field: str, expected: Any, got: Any) -> bool:
    if got is None:
        return False
    if FIELDS[field] == "num":
        try:
            return abs(float(got) - float(expected)) <= REL_TOL * abs(float(expected))
        except (TypeError, ValueError):
            return False
    return str(got) == str(expected)


def evaluate(provider: str = "ollama") -> Dict[str, Any]:
    gold_files = sorted(glob.glob(os.path.join(GOLD_DIR, "*.json")))
    per_field_hits = {f: 0 for f in FIELDS}
    rows: List[Dict[str, Any]] = []
    n = 0

    for gf in gold_files:
        with open(gf, encoding="utf-8") as f:
            gold = json.load(f)
        with open(gold["pdd_file"], encoding="utf-8") as f:
            text = f.read()
        got = asdict(extract_claims(text, provider=provider))
        n += 1
        row = {"pdd": os.path.basename(gold["pdd_file"])}
        for field in FIELDS:
            ok = _match(field, gold["expected"][field], got.get(field))
            per_field_hits[field] += int(ok)
            row[field] = "OK" if ok else f"MISS({got.get(field)})"
        rows.append(row)

    accuracy = {f: (per_field_hits[f] / n if n else 0.0) for f in FIELDS}
    overall = sum(accuracy.values()) / len(FIELDS) if FIELDS else 0.0
    return {"n": n, "per_field_accuracy": accuracy, "overall_accuracy": overall, "rows": rows}


def main() -> None:
    res = evaluate()
    print(f"Gold PDDs: {res['n']} | overall field accuracy: {res['overall_accuracy']:.2f}")
    for field, acc in res["per_field_accuracy"].items():
        print(f"  {field:38s} {acc:.2f}")
    for row in res["rows"]:
        print(row)


if __name__ == "__main__":
    main()
