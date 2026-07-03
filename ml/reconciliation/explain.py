"""Counterfactual explanations for a grade (XAI that fits an interpretable system).

The reconciliation layer is deliberately closed-form, so we do not need SHAP/attribution to
open a black box — there is none. What an auditor *does* want is the *minimal change* that
would move the verdict: "if the claimed area were within 30% of the observed forest, this would
grade B instead of C." Because grading is a deterministic function of the field deltas
(`grade_report`), we compute these exactly by nudging one field to the far side of its
threshold and re-grading — no approximation.
"""

from __future__ import annotations

from dataclasses import replace
from typing import List, Optional

from ml.common.schemas import DiscrepancyReport, FieldDiscrepancy, Grade
from ml.reconciliation.grading import Thresholds, grade_report

_EPS = 1e-4


def _with_field(fields: List[FieldDiscrepancy], name: str, delta: float) -> List[FieldDiscrepancy]:
    """Return a copy of `fields` with the named field's delta replaced (others untouched)."""
    return [replace(f, delta=delta) if f.field == name else f for f in fields]


def counterfactuals(report: DiscrepancyReport, thresholds: Optional[Thresholds] = None) -> List[str]:
    """Minimal-change statements that would improve the grade, each verified by re-grading.

    Returns human-readable strings for the auditor view. Empty for Grade A (nothing to change).
    """
    t = thresholds or Thresholds()
    base = grade_report(report.fields, t)
    if base == Grade.A:
        return []

    # (field name in report.fields, counterfactual delta just on the 'ok' side, phrase)
    candidates = [
        ("area_vs_observed_forest", t.area_concern - _EPS,
         f"the claimed area were within {t.area_concern*100:.0f}% of the observed forest "
         f"(area shortfall below {t.area_concern*100:.0f}%)"),
        ("area_vs_observed_forest", t.area_reject - _EPS,
         f"the claimed area were within {t.area_reject*100:.0f}% of the observed forest"),
        ("credit_inflation", t.inflation_concern - _EPS,
         f"credit inflation were below {t.inflation_concern:.1f}x"),
        ("threat_overstatement", t.threat_concern - _EPS,
         f"baseline-threat overstatement were below {t.threat_concern:.1f}x"),
        ("baseline_forest_fraction", t.min_baseline_forest + _EPS,
         f"at least {t.min_baseline_forest*100:.0f}% of the area had been forested at baseline"),
    ]

    seen = set()
    out: List[str] = []
    for name, target, phrase in candidates:
        if not any(f.field == name for f in report.fields):
            continue
        new_grade = grade_report(_with_field(report.fields, name, target), t)
        if int(new_grade) < int(base) and (phrase, new_grade) not in seen:
            seen.add((phrase, new_grade))
            out.append(f"If {phrase}, this would grade {new_grade.name} instead of {base.name}.")
    return out
