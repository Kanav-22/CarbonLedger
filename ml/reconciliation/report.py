"""Assemble the full DiscrepancyReport, render it for humans, and pack it for the chain.

Pipeline entry point: `build_report(claimed, observed)` -> DiscrepancyReport.
`to_markdown` renders the regulator-facing table. `pack_for_chain` produces the integer-scaled
tuple matching contracts/libraries/DiscrepancyTypes.sol::DiscrepancyReport.
"""

from __future__ import annotations

import hashlib
import json
from typing import Dict, Any, List

from ml.common.schemas import (
    ClaimedFields,
    ObservedMetrics,
    DiscrepancyReport,
    FieldDiscrepancy,
    Grade,
)
from ml.reconciliation.reconcile import reconcile
from ml.reconciliation.grading import grade_report, Thresholds
from ml.reconciliation.uncertainty import propagate

SCALE = 10_000  # mirrors DiscrepancyTypes.SCALE


def _find(fields: List[FieldDiscrepancy], name: str, default: float = 0.0) -> float:
    for f in fields:
        if f.field == name:
            return f.delta
    return default


def _summary(grade: Grade, inflation_x: float, threat_x: float, area_delta: float) -> str:
    if grade in (Grade.A,):
        return "Claims are consistent with satellite observations within tolerance."
    parts = []
    if inflation_x > 1.15:
        parts.append(f"credits inflated ~{inflation_x:.1f}x")
    if threat_x > 1.25:
        parts.append(f"baseline threat overstated ~{threat_x:.1f}x")
    if abs(area_delta) > 0.10:
        parts.append(f"claimed area off by {area_delta * 100:.0f}%")
    detail = "; ".join(parts) if parts else "minor discrepancies"
    return f"Grade {grade.name}: {detail}."


def build_report(
    claimed: ClaimedFields,
    observed: ObservedMetrics,
    thresholds: Thresholds | None = None,
    uncertainty: bool = True,
    draws: int = 10_000,
    seed: int = 0,
) -> DiscrepancyReport:
    fields = reconcile(claimed, observed)
    grade = grade_report(fields, thresholds)  # grade is computed on the point (mean) values

    area_delta = _find(fields, "area_vs_observed_forest")
    threat_x = _find(fields, "threat_overstatement", 1.0)
    inflation_x = _find(fields, "credit_inflation", 1.0)
    avoided_delta = _find(fields, "avoided_deforestation")
    baseline_fraction = _find(fields, "baseline_forest_fraction")
    confidence = max(0.0, min(1.0, 1.0 - observed.cloud_fraction))

    report = DiscrepancyReport(
        registry_ref=claimed.registry_ref,
        grade=grade,
        fields=fields,
        summary=_summary(grade, inflation_x, threat_x, area_delta),
        area_delta=area_delta,
        threat_overstatement_x=threat_x,
        credit_inflation_x=inflation_x,
        avoided_delta=avoided_delta,
        baseline_forest_fraction=baseline_fraction,
        confidence=confidence,
    )

    if uncertainty:
        _attach_intervals(report, claimed, observed, draws=draws, seed=seed)
    return report


def _attach_intervals(
    report: DiscrepancyReport,
    claimed: ClaimedFields,
    observed: ObservedMetrics,
    draws: int = 10_000,
    seed: int = 0,
) -> None:
    """Propagate input uncertainty into 95% intervals on the headline scalars and mirror them
    onto the corresponding report fields. Additive: the point estimates and grade are untouched."""
    u = propagate(claimed, observed, draws=draws, seed=seed)
    report.area_delta_lo, report.area_delta_hi = u.area_delta.lo, u.area_delta.hi
    report.credit_inflation_lo, report.credit_inflation_hi = u.credit_inflation_x.lo, u.credit_inflation_x.hi
    report.avoided_delta_lo, report.avoided_delta_hi = u.avoided_delta.lo, u.avoided_delta.hi

    interval_by_field = {
        "area_vs_observed_forest": u.area_delta,
        "credit_inflation": u.credit_inflation_x,
        "avoided_deforestation": u.avoided_delta,
    }
    for f in report.fields:
        iv = interval_by_field.get(f.field)
        if iv is not None:
            f.delta_lo, f.delta_hi = iv.lo, iv.hi


def to_markdown(report: DiscrepancyReport) -> str:
    lines = [
        f"# Carbon Ledger verification — {report.registry_ref}",
        "",
        f"**Grade: {report.grade.name}** — {report.summary}",
    ]
    if (
        report.credit_inflation_lo is not None
        and report.credit_inflation_hi is not None
        and report.credit_inflation_x > 1.15
    ):
        lines += [
            "",
            f"Credit inflation **{report.credit_inflation_x:.1f}× "
            f"(95% {report.credit_inflation_lo:.1f}–{report.credit_inflation_hi:.1f}×)** — "
            "propagating observation, emission-factor, and counterfactual uncertainty.",
        ]
    lines += [
        "",
        "| Field | Claimed | Observed | Δ | 95% range | Direction | Confidence | Note |",
        "|---|---|---|---|---|---|---|---|",
    ]

    def _fmt(v: float, metric: str) -> str:
        return f"{v:.2f}x" if metric == "ratio" else f"{v * 100:.0f}%"

    for f in report.fields:
        claimed = "—" if f.claimed is None else f"{f.claimed:,.2f}"
        observed = "—" if f.observed is None else f"{f.observed:,.2f}"
        delta = _fmt(f.delta, f.metric)
        if f.delta_lo is not None and f.delta_hi is not None:
            rng = f"{_fmt(f.delta_lo, f.metric)} – {_fmt(f.delta_hi, f.metric)}"
        else:
            rng = "—"
        note = "assumption" if f.assumption else ""
        lines.append(
            f"| {f.field} | {claimed} | {observed} | {delta} | {rng} | {f.direction} "
            f"| {f.confidence:.0%} | {note} |"
        )
    lines += [
        "",
        "_Assumption-flagged rows depend on a regional counterfactual (additionality), which is "
        "contested in the literature (cf. West et al. 2023 and its rebuttal). They bound "
        "over-crediting, not additionality per se._",
    ]

    from ml.reconciliation.explain import counterfactuals
    cfs = counterfactuals(report)
    if cfs:
        lines += ["", "**What would change the grade:**"] + [f"- {c}" for c in cfs]

    return "\n".join(lines)


def _to_scaled_int(x: float) -> int:
    return int(round(x * SCALE))


def report_hash(report: DiscrepancyReport) -> str:
    payload = json.dumps(report.to_dict(), sort_keys=True).encode()
    return "0x" + hashlib.sha256(payload).hexdigest()


def pack_for_chain(report: DiscrepancyReport, report_cid: str) -> Dict[str, Any]:
    """Produce the struct fields for VerificationOracle.submitAttestation.

    modelWeightsHash / inputDataHash / timestamp are filled by the relayer + oracle.
    """
    return {
        "areaDeltaBps": _to_scaled_int(report.area_delta),
        "threatOverstatementX": _to_scaled_int(report.threat_overstatement_x),
        "creditInflationX": _to_scaled_int(report.credit_inflation_x),
        "avoidedDeltaBps": _to_scaled_int(report.avoided_delta),
        "baselineForestFractionBps": _to_scaled_int(report.baseline_forest_fraction),
        "confidenceBps": _to_scaled_int(report.confidence),
        "grade": int(report.grade),
        "reportCid": report_cid,
        "reportHash": report_hash(report),
        "modelWeightsHash": "0x" + "00" * 32,
        "inputDataHash": "0x" + "00" * 32,
        "timestamp": 0,
    }
