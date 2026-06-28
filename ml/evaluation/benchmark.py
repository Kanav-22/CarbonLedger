"""Headline evaluation: does the reconciliation pipeline re-flag over-credited projects?

Runs the full claimed-vs-observed reconciliation over a labeled project set and reports
precision / recall / F1 / accuracy + confusion matrix against the ground-truth over-crediting
labels, plus the Spearman rank correlation between the pipeline's credit-inflation estimate and
the external severity (e.g. West et al. effect). Stdlib only.

Usage:
    python -m ml.evaluation.benchmark datasets/labels_west_et_al/sample_projects.json
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

from ml.common.schemas import Grade
from ml.modality_b_nlp.extract.extractor import extract_claims
from ml.modality_a_vision.infer.observe import observe
from ml.reconciliation.report import build_report

# Predict "over-credited" when the grade is C or worse.
PREDICT_THRESHOLD = Grade.C


@dataclass
class Row:
    registry_ref: str
    grade: int
    credit_inflation_x: float
    predicted_over: bool
    label_over: bool
    west_effect: float


def _box_polygon(area_ha: float) -> dict:
    # Build a square polygon near the equator with ~area_ha hectares so the geometry check is real.
    import math

    side_m = math.sqrt(area_ha * 10_000.0)
    side_deg = side_m / 111_320.0
    return {
        "type": "Polygon",
        "coordinates": [[
            [0.0, 0.0], [side_deg, 0.0], [side_deg, side_deg], [0.0, side_deg], [0.0, 0.0],
        ]],
    }


def evaluate_project(p: Dict[str, Any]) -> Row:
    claimed = extract_claims(p["claim"], provider="mock")
    polygon = _box_polygon(claimed.area_ha)
    observed = observe(polygon, claimed.crediting_period_start, provider="mock", observations=p["observations"])
    report = build_report(claimed, observed)
    predicted_over = int(report.grade) >= int(PREDICT_THRESHOLD)
    return Row(
        registry_ref=p["registry_ref"],
        grade=int(report.grade),
        credit_inflation_x=report.credit_inflation_x,
        predicted_over=predicted_over,
        label_over=bool(p["label_over_credited"]),
        west_effect=float(p.get("west_effect", 0.0)),
    )


def _prf(rows: List[Row]) -> Dict[str, float]:
    tp = sum(1 for r in rows if r.predicted_over and r.label_over)
    fp = sum(1 for r in rows if r.predicted_over and not r.label_over)
    fn = sum(1 for r in rows if not r.predicted_over and r.label_over)
    tn = sum(1 for r in rows if not r.predicted_over and not r.label_over)
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    accuracy = (tp + tn) / len(rows) if rows else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": precision, "recall": recall, "f1": f1, "accuracy": accuracy}


def _spearman(xs: List[float], ys: List[float]) -> float:
    n = len(xs)
    if n < 2:
        return 0.0

    def ranks(v: List[float]) -> List[float]:
        order = sorted(range(n), key=lambda i: v[i])
        r = [0.0] * n
        i = 0
        while i < n:
            j = i
            while j + 1 < n and v[order[j + 1]] == v[order[i]]:
                j += 1
            avg = (i + j) / 2.0 + 1.0
            for k in range(i, j + 1):
                r[order[k]] = avg
            i = j + 1
        return r

    rx, ry = ranks(xs), ranks(ys)
    mx, my = sum(rx) / n, sum(ry) / n
    cov = sum((rx[i] - mx) * (ry[i] - my) for i in range(n))
    vx = sum((rx[i] - mx) ** 2 for i in range(n)) ** 0.5
    vy = sum((ry[i] - my) ** 2 for i in range(n)) ** 0.5
    return cov / (vx * vy) if vx and vy else 0.0


def run_benchmark(projects: List[Dict[str, Any]]) -> Tuple[List[Row], Dict[str, float]]:
    rows = [evaluate_project(p) for p in projects]
    metrics = _prf(rows)
    metrics["spearman_inflation_vs_effect"] = _spearman(
        [r.credit_inflation_x for r in rows], [r.west_effect for r in rows]
    )
    return rows, metrics


def to_markdown(rows: List[Row], metrics: Dict[str, float]) -> str:
    lines = [
        "# Carbon Ledger — over-crediting re-flagging benchmark",
        "",
        f"Projects: {len(rows)} | "
        f"Precision: {metrics['precision']:.2f} | Recall: {metrics['recall']:.2f} | "
        f"F1: {metrics['f1']:.2f} | Accuracy: {metrics['accuracy']:.2f}",
        f"Confusion — TP {metrics['tp']} FP {metrics['fp']} FN {metrics['fn']} TN {metrics['tn']}",
        f"Spearman(credit_inflation, west_effect): {metrics['spearman_inflation_vs_effect']:.2f}",
        "",
        "| Project | Grade | Credit inflation | Predicted | Ground truth | Match |",
        "|---|---|---|---|---|---|",
    ]
    grade_labels = ["Pending", "A", "B", "C", "D", "Rejected"]
    for r in rows:
        match = "OK" if r.predicted_over == r.label_over else "MISS"
        lines.append(
            f"| {r.registry_ref} | {grade_labels[r.grade]} | {r.credit_inflation_x:.1f}x | "
            f"{'over' if r.predicted_over else 'ok'} | {'over' if r.label_over else 'ok'} | {match} |"
        )
    return "\n".join(lines)


def main() -> None:
    path = sys.argv[1] if len(sys.argv) > 1 else "datasets/labels_west_et_al/sample_projects.json"
    with open(path, "r", encoding="utf-8") as f:
        projects = json.load(f)
    rows, metrics = run_benchmark(projects)
    print(to_markdown(rows, metrics))


if __name__ == "__main__":
    main()
