"""Transparent grading: map the reconciliation field deltas to an integrity Grade.

Grading philosophy (matches the project's stated stance):
  - The grade is driven by what the satellite *directly observes*: does the claimed forest actually
    exist, does its area match, is the area still forested? These are the strong, defensible signals.
  - The additionality-dependent metrics (threat overstatement, credit inflation, avoided-deforestation)
    rest on a *contested counterfactual baseline*. They are reported and can lower the grade to a
    caution (C), but they never by themselves force a hard rejection — because we cannot observe the
    counterfactual. This avoids reflexively rejecting every avoided-deforestation project.

Thresholds are explicit and governable; there is no learned black box.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List

from ml.common.schemas import Grade, FieldDiscrepancy


@dataclass
class Thresholds:
    # Directly observable (can drive rejection)
    min_baseline_forest: float = 0.20  # < this => almost no forest in the area => Rejected
    area_reject: float = 0.50          # claimed area >= 2x observed forest => gross over-claim (D)
    area_concern: float = 0.30         # material area shortfall => C
    area_minor: float = 0.12           # small shortfall => B
    # Additionality-dependent (caution only, never auto-reject)
    inflation_concern: float = 3.0
    inflation_minor: float = 1.5
    threat_concern: float = 3.0
    threat_minor: float = 1.5


def _get(fields: List[FieldDiscrepancy], name: str) -> FieldDiscrepancy | None:
    for f in fields:
        if f.field == name:
            return f
    return None


def grade_report(fields: List[FieldDiscrepancy], t: Thresholds | None = None) -> Grade:
    t = t or Thresholds()

    area = _get(fields, "area_vs_observed_forest")
    baseline = _get(fields, "baseline_forest_fraction")
    threat = _get(fields, "threat_overstatement")
    inflation = _get(fields, "credit_inflation")

    area_delta = abs(area.delta) if area else 0.0
    baseline_frac = baseline.delta if baseline else 1.0
    threat_x = threat.delta if threat else 1.0
    inflation_x = inflation.delta if inflation else 1.0

    # --- Directly observable: can the claim physically be true? (these can reject) ---
    if baseline_frac < t.min_baseline_forest:
        return Grade.Rejected  # essentially no forest in the project area
    if area_delta >= t.area_reject:
        return Grade.D  # claimed area roughly double the observed forest: gross over-claim

    # --- Additionality-dependent signals (contested) -> caution only ---
    additionality_concern = inflation_x >= t.inflation_concern or threat_x >= t.threat_concern
    if area_delta >= t.area_concern or additionality_concern:
        return Grade.C
    if (
        area_delta > t.area_minor
        or inflation_x >= t.inflation_minor
        or threat_x >= t.threat_minor
    ):
        return Grade.B

    return Grade.A
