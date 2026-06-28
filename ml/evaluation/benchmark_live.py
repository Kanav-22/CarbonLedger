"""Live benchmark: run the REAL pipeline (Earth Engine + Ollama) over real REDD+ project
boundaries and score the resulting grades against over-crediting labels.

Unlike benchmark.py (illustrative staged numbers), this drives the actual two-transformer pipeline
on authoritative inputs resolved from the registry. It is the real-pipeline evaluation; scale it by
adding more registry entries + labels (see datasets/registry/labels.json and the West et al. notes
in datasets/labels_west_et_al/README.md).

Usage:  EE_PROJECT=<id> python -m ml.evaluation.benchmark_live
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List

from ml.common.registry import resolve_project
from ml.service.pipeline import run_verification
from ml.evaluation.benchmark import _prf  # reuse precision/recall/F1

LABELS_PATH = os.path.join("datasets", "registry", "labels.json")
PREDICT_OVER_GRADE = 3  # C or worse => predicted over-credited


def _load_labels() -> List[Dict[str, Any]]:
    with open(LABELS_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


class _R:
    """Lightweight row compatible with benchmark._prf."""

    def __init__(self, predicted_over: bool, label_over: bool):
        self.predicted_over = predicted_over
        self.label_over = label_over


def run(provider_a: str = "gee", provider_b: str = "ollama") -> Dict[str, Any]:
    labels = _load_labels()
    rows = []
    detail = []
    for i, item in enumerate(labels):
        ref = item["registry_ref"]
        rec = resolve_project(ref)
        res = run_verification(
            project_id=i + 1,
            pdd_hash=rec["pdd_hash"],
            polygon_hash=rec["polygon_hash"],
            polygon_geojson=rec["polygon_geojson"],
            claim_source=rec["pdd_text"],
            provider_a=provider_a,
            provider_b=provider_b,
        )
        predicted_over = res.grade >= PREDICT_OVER_GRADE
        rows.append(_R(predicted_over, bool(item["label_over_credited"])))
        detail.append({
            "registry_ref": ref,
            "grade": res.grade,
            "predicted_over": predicted_over,
            "label_over": bool(item["label_over_credited"]),
            "match": predicted_over == bool(item["label_over_credited"]),
        })
    metrics = _prf(rows)
    return {"metrics": metrics, "detail": detail}


def main():
    provider_a = os.environ.get("CL_BENCH_A", "gee")
    provider_b = os.environ.get("CL_BENCH_B", "ollama")
    out = run(provider_a, provider_b)
    m = out["metrics"]
    print(f"# Live pipeline benchmark (A={provider_a}, B={provider_b})")
    print(f"Projects: {len(out['detail'])} | Precision {m['precision']:.2f} | "
          f"Recall {m['recall']:.2f} | F1 {m['f1']:.2f} | Accuracy {m['accuracy']:.2f}")
    print(f"Confusion: TP {m['tp']} FP {m['fp']} FN {m['fn']} TN {m['tn']}")
    grade_labels = ["Pending", "A", "B", "C", "D", "Rejected"]
    for d in out["detail"]:
        print(f"  {d['registry_ref']:12s} grade={grade_labels[d['grade']]:9s} "
              f"pred={'over' if d['predicted_over'] else 'ok':4s} "
              f"truth={'over' if d['label_over'] else 'ok':4s} {'OK' if d['match'] else 'MISS'}")


if __name__ == "__main__":
    main()
