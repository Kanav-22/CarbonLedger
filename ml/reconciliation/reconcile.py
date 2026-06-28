"""The reconciliation core — claimed (modality B) vs observed (modality A), field by field.

This is the intellectual contribution of Carbon Ledger: instead of emitting a single black-box
fraud score, it produces an interpretable, per-field discrepancy report whose headline scalars
(area delta, threat overstatement, credit inflation, avoided delta) are exactly the quantities the
carbon-market literature (e.g. West et al. 2023) uses to expose over-crediting.

All metrics are computed transparently from the two model outputs; nothing here is learned.
"""

from __future__ import annotations

from typing import List

from ml.common.schemas import (
    ClaimedFields,
    ObservedMetrics,
    FieldDiscrepancy,
)

_EPS = 1e-9
RATIO_CAP = 999.0  # clamp ratios so "no measurable benefit" doesn't render as 1e15x


def _direction_ratio(x: float, tol: float = 0.05) -> str:
    if x > 1.0 + tol:
        return "over"
    if x < 1.0 - tol:
        return "under"
    return "match"


def _direction_fraction(x: float, tol: float = 0.05) -> str:
    if x > tol:
        return "over"
    if x < -tol:
        return "under"
    return "match"


def reconcile(claimed: ClaimedFields, observed: ObservedMetrics) -> List[FieldDiscrepancy]:
    """Compute the list of interpretable field discrepancies."""
    fields: List[FieldDiscrepancy] = []
    base_conf = max(0.0, min(1.0, 1.0 - observed.cloud_fraction))

    # 1. Claimed area vs polygon geometry (pure consistency check).
    if observed.geometric_area_ha > _EPS:
        geom_delta = (claimed.area_ha - observed.geometric_area_ha) / max(claimed.area_ha, _EPS)
        fields.append(
            FieldDiscrepancy(
                field="area_vs_geometry",
                claimed=claimed.area_ha,
                observed=observed.geometric_area_ha,
                delta=geom_delta,
                metric="fraction",
                direction=_direction_fraction(geom_delta),
                confidence=1.0,  # geometry is exact, not cloud-affected
                explanation=(
                    f"PDD states {claimed.area_ha:,.0f} ha; the project boundary geometry covers "
                    f"{observed.geometric_area_ha:,.0f} ha."
                ),
            )
        )

    # 2. Claimed area vs actually-observed forest (reality check) -> areaDeltaBps on-chain.
    area_delta = (claimed.area_ha - observed.observed_forest_ha) / max(claimed.area_ha, _EPS)
    fields.append(
        FieldDiscrepancy(
            field="area_vs_observed_forest",
            claimed=claimed.area_ha,
            observed=observed.observed_forest_ha,
            delta=area_delta,
            metric="fraction",
            direction=_direction_fraction(area_delta),
            confidence=base_conf,
            explanation=(
                f"PDD claims {claimed.area_ha:,.0f} ha of forest; satellite observes "
                f"{observed.observed_forest_ha:,.0f} ha of forest cover."
            ),
        )
    )

    # 3. Baseline forest presence (was there forest to protect at the start?).
    baseline_fraction = (
        observed.forest_at_baseline_ha / max(observed.geometric_area_ha, _EPS)
        if observed.geometric_area_ha > _EPS
        else 0.0
    )
    fields.append(
        FieldDiscrepancy(
            field="baseline_forest_fraction",
            claimed=None,
            observed=baseline_fraction,
            delta=baseline_fraction,
            metric="fraction",
            direction="match" if baseline_fraction > 0.5 else "under",
            confidence=base_conf,
            explanation=(
                f"At the baseline year {claimed.crediting_period_start}, "
                f"{baseline_fraction * 100:,.0f}% of the area was forested."
            ),
        )
    )

    # 4. Threat overstatement (additionality-sensitive ASSUMPTION).
    threat_x = 1.0
    if claimed.claimed_baseline_deforestation_rate is not None and observed.regional_reference_def_rate > _EPS:
        threat_x = min(
            claimed.claimed_baseline_deforestation_rate / observed.regional_reference_def_rate,
            RATIO_CAP,
        )
        fields.append(
            FieldDiscrepancy(
                field="threat_overstatement",
                claimed=claimed.claimed_baseline_deforestation_rate,
                observed=observed.regional_reference_def_rate,
                delta=threat_x,
                metric="ratio",
                direction=_direction_ratio(threat_x),
                confidence=base_conf * 0.7,  # counterfactual is uncertain
                explanation=(
                    f"PDD assumes a baseline deforestation rate of "
                    f"{claimed.claimed_baseline_deforestation_rate * 100:.2f}%/yr; the regional "
                    f"reference rate is {observed.regional_reference_def_rate * 100:.2f}%/yr "
                    f"({threat_x:.1f}x overstated)."
                ),
                assumption=True,
            )
        )

    # 5. Observed avoided deforestation vs claimed, and credit inflation.
    years = max(observed.years_elapsed, 1)
    observed_actual_def_rate = (
        observed.deforestation_ha_since_baseline / max(observed.forest_at_baseline_ha, _EPS) / years
    )
    avoided_rate_observed = max(0.0, observed.regional_reference_def_rate - observed_actual_def_rate)
    avoided_ha_observed = avoided_rate_observed * observed.forest_at_baseline_ha * years
    tco2_per_ha = observed.biomass_tco2_high / max(observed.observed_forest_ha, _EPS)
    observed_implied_credits = avoided_ha_observed * tco2_per_ha

    no_benefit = observed_implied_credits <= _EPS
    if no_benefit:
        credit_inflation_x = RATIO_CAP
        inflation_expl = (
            f"PDD claims {claimed.total_claimed_credits:,.0f} tCO2e, but the project lost forest "
            f"at or above the regional rate, so observed avoided deforestation implies ~0 tCO2e — "
            f"the claimed credits have no measurable basis."
        )
    else:
        credit_inflation_x = min(claimed.total_claimed_credits / observed_implied_credits, RATIO_CAP)
        inflation_expl = (
            f"PDD claims {claimed.total_claimed_credits:,.0f} tCO2e; observed avoided "
            f"deforestation implies ~{observed_implied_credits:,.0f} tCO2e "
            f"({credit_inflation_x:.1f}x inflation)."
        )
    fields.append(
        FieldDiscrepancy(
            field="credit_inflation",
            claimed=claimed.total_claimed_credits,
            observed=observed_implied_credits,
            delta=credit_inflation_x,
            metric="ratio",
            direction=_direction_ratio(credit_inflation_x),
            confidence=base_conf * 0.7,
            explanation=inflation_expl,
            assumption=True,
        )
    )

    # 6. Avoided-deforestation area delta.
    claimed_avoided_ha = (
        claimed.total_claimed_credits / tco2_per_ha if tco2_per_ha > _EPS else 0.0
    )
    avoided_delta = (claimed_avoided_ha - avoided_ha_observed) / max(claimed_avoided_ha, _EPS)
    fields.append(
        FieldDiscrepancy(
            field="avoided_deforestation",
            claimed=claimed_avoided_ha,
            observed=avoided_ha_observed,
            delta=avoided_delta,
            metric="fraction",
            direction=_direction_fraction(avoided_delta),
            confidence=base_conf * 0.7,
            explanation=(
                f"Implied claimed avoided area {claimed_avoided_ha:,.0f} ha vs observed "
                f"{avoided_ha_observed:,.0f} ha."
            ),
            assumption=True,
        )
    )

    return fields
