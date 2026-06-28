"""Transparent grading: map the reconciliation field deltas to an integrity Grade.

Thresholds are explicit and governable (mirrored by the on-chain policy in IssuanceGate).
There is deliberately no learned black box here — a regulator can audit every cutoff. The
threshold values are motivated by the West et al. 2023 distributions of over-crediting.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List

from ml.common.schemas import Grade, FieldDiscrepancy


@dataclass
class Thresholds:
    area_tol: float = 0.10  # |area delta| acceptable
    threat_a: float = 1.25  # <= => grade A on threat
    threat_c: float = 2.0  # >= => at least C
    threat_d: float = 4.0  # >= => D
    inflation_a: float = 1.15
    inflation_b: float = 1.5
    inflation_c: float = 3.0  # >= => D
    # observed actual deforestation inside the polygon that is itself disqualifying
    severe_area_loss: float = 0.50  # area_vs_observed_forest delta >= => severe over-claim


def _get(fields: List[FieldDiscrepancy], name: str) -> FieldDiscrepancy | None:
    for f in fields:
        if f.field == name:
            return f
    return None


def grade_report(fields: List[FieldDiscrepancy], t: Thresholds | None = None) -> Grade:
    t = t or Thresholds()

    area = _get(fields, "area_vs_observed_forest")
    threat = _get(fields, "threat_overstatement")
    inflation = _get(fields, "credit_inflation")

    area_delta = abs(area.delta) if area else 0.0
    threat_x = threat.delta if threat else 1.0
    inflation_x = inflation.delta if inflation else 1.0

    # Severe / Rejected
    if inflation_x >= t.inflation_c or threat_x >= t.threat_d or area_delta >= t.severe_area_loss:
        return Grade.Rejected if inflation_x >= 2 * t.inflation_c else Grade.D

    # Material -> C
    if inflation_x >= t.inflation_b or threat_x >= t.threat_c:
        return Grade.C

    # Minor -> B
    if inflation_x > t.inflation_a or threat_x > t.threat_a or area_delta > t.area_tol:
        return Grade.B

    # All within tolerance -> A
    return Grade.A
