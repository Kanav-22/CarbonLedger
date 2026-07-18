"""Uncertainty-aware reconciliation — propagate measurement, emission-factor, and
counterfactual uncertainty end-to-end into the reported over-crediting quantities.

The point reconciliation (`reconcile.py`) collapses three genuinely uncertain inputs to
single numbers. This module keeps the *same* closed-form relationships but draws the three
inputs from their uncertainty distributions and reads a 95% interval off the resulting
headline scalars (area delta, credit inflation, avoided-deforestation delta):

  1. observed forest area   — 1-sigma fractional error from cloud/observation quality
                              (`forest_obs_sigma_frac`, or `cloud_fraction` if unset);
  2. emission factor tCO2/ha — uniform across the reported biomass band
                              (`biomass_tco2_low` .. `biomass_tco2_high`);
  3. counterfactual rate     — 1-sigma error from the synthetic control's pre-fit RMSE
                              (`counterfactual_rate_sigma`).

The grade is still computed on the point (mean) values; the interval is additive and is
anchored on-chain via the report hash. Deliberately dependency-free (stdlib `random` only),
so the reconciliation core stays importable without the heavy ML stack. Seeded for
determinism, so independent verifiers computing the same draws get identical intervals.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import List, Optional, Tuple

from ml.common.schemas import ClaimedFields, ObservedMetrics

_EPS = 1e-9
RATIO_CAP = 999.0  # mirrors reconcile.RATIO_CAP
DEFAULT_DRAWS = 10_000


@dataclass
class Interval:
    lo: float
    hi: float

    @property
    def width(self) -> float:
        return self.hi - self.lo


@dataclass
class UncertaintyResult:
    area_delta: Interval
    credit_inflation_x: Interval
    avoided_delta: Interval


def _percentile(sorted_vals: List[float], q: float) -> float:
    if not sorted_vals:
        return 0.0
    pos = q * (len(sorted_vals) - 1)
    lo_i = int(pos)
    hi_i = min(lo_i + 1, len(sorted_vals) - 1)
    frac = pos - lo_i
    return sorted_vals[lo_i] * (1 - frac) + sorted_vals[hi_i] * frac


def _forest_sigma_frac(observed: ObservedMetrics) -> float:
    if observed.forest_obs_sigma_frac is not None:
        return max(0.0, observed.forest_obs_sigma_frac)
    return max(0.0, observed.cloud_fraction)


def _draw_scalars(
    claimed: ClaimedFields,
    observed: ObservedMetrics,
    rng: random.Random,
    *,
    use_forest_sigma: bool = True,
    use_biomass_band: bool = True,
    use_counterfactual_sigma: bool = True,
) -> Tuple[float, float, float]:
    """One Monte-Carlo draw of (area_delta, credit_inflation_x, avoided_delta).

    The `use_*` switches let the caller ablate a single uncertainty source to zero so its
    contribution to interval width can be quantified (answers the "is the ML decorative?"
    critique with a number rather than a claim).
    """
    years = max(observed.years_elapsed, 1)
    claimed_area = max(claimed.area_ha, _EPS)

    # 1. Observed forest area (cloud/observation sigma).
    forest = observed.observed_forest_ha
    sigma_frac = _forest_sigma_frac(observed) if use_forest_sigma else 0.0
    if sigma_frac > 0.0:
        forest = max(0.0, forest * (1.0 + rng.gauss(0.0, sigma_frac)))

    # 2. Emission factor tCO2/ha (uniform across the biomass band).
    fref = max(observed.observed_forest_ha, _EPS)
    low_per_ha = observed.biomass_tco2_low / fref
    high_per_ha = observed.biomass_tco2_high / fref
    if use_biomass_band and high_per_ha > low_per_ha:
        tco2_per_ha = rng.uniform(low_per_ha, high_per_ha)
    else:
        tco2_per_ha = high_per_ha  # point behaviour uses the high band

    # 3. Counterfactual deforestation rate (synthetic-control pre-fit RMSE).
    ref_rate = observed.regional_reference_def_rate
    if use_counterfactual_sigma and observed.counterfactual_rate_sigma > 0.0:
        ref_rate = max(0.0, ref_rate + rng.gauss(0.0, observed.counterfactual_rate_sigma))

    # --- Same closed-form relationships as reconcile.py, on the drawn inputs ---
    area_delta = (claimed.area_ha - forest) / claimed_area

    observed_actual_def_rate = (
        observed.deforestation_ha_since_baseline / max(observed.forest_at_baseline_ha, _EPS) / years
    )
    avoided_rate = max(0.0, ref_rate - observed_actual_def_rate)
    avoided_ha = avoided_rate * observed.forest_at_baseline_ha * years
    implied_credits = avoided_ha * tco2_per_ha

    if implied_credits <= _EPS:
        inflation = RATIO_CAP
    else:
        inflation = min(claimed.total_claimed_credits / implied_credits, RATIO_CAP)

    claimed_avoided_ha = claimed.total_claimed_credits / tco2_per_ha if tco2_per_ha > _EPS else 0.0
    avoided_delta = (claimed_avoided_ha - avoided_ha) / max(claimed_avoided_ha, _EPS)

    return area_delta, inflation, avoided_delta


def propagate(
    claimed: ClaimedFields,
    observed: ObservedMetrics,
    draws: int = DEFAULT_DRAWS,
    seed: int = 0,
    alpha: float = 0.05,
    *,
    use_forest_sigma: bool = True,
    use_biomass_band: bool = True,
    use_counterfactual_sigma: bool = True,
) -> UncertaintyResult:
    """Monte-Carlo 95% intervals on the three headline scalars.

    Runs in milliseconds for the default 10k draws. If every uncertainty source is zero the
    intervals collapse onto the point estimates (honest: a cloud-free scene with a point
    counterfactual has no propagated spread on those axes)."""
    rng = random.Random(seed)
    ad: List[float] = []
    ci: List[float] = []
    av: List[float] = []
    for _ in range(draws):
        a, c, v = _draw_scalars(
            claimed, observed, rng,
            use_forest_sigma=use_forest_sigma,
            use_biomass_band=use_biomass_band,
            use_counterfactual_sigma=use_counterfactual_sigma,
        )
        ad.append(a)
        ci.append(c)
        av.append(v)
    ad.sort(); ci.sort(); av.sort()
    qlo, qhi = alpha / 2, 1 - alpha / 2
    return UncertaintyResult(
        area_delta=Interval(_percentile(ad, qlo), _percentile(ad, qhi)),
        credit_inflation_x=Interval(_percentile(ci, qlo), _percentile(ci, qhi)),
        avoided_delta=Interval(_percentile(av, qlo), _percentile(av, qhi)),
    )


def sigma_ablation(
    claimed: ClaimedFields,
    observed: ObservedMetrics,
    draws: int = DEFAULT_DRAWS,
    seed: int = 0,
) -> dict:
    """Quantify each uncertainty source's contribution to the credit-inflation interval width.

    For each source, recompute the interval with *that source alone* switched off and report
    how much the width shrinks. A source that drives most of the width is a modality whose
    measurement materially matters — the quantified answer to "is the vision/EO model
    decorative?" Returns fractional width contributions plus the raw widths.
    """
    full = propagate(claimed, observed, draws=draws, seed=seed).credit_inflation_x.width

    def _width_without(**off) -> float:
        return propagate(claimed, observed, draws=draws, seed=seed, **off).credit_inflation_x.width

    w_no_forest = _width_without(use_forest_sigma=False)
    w_no_biomass = _width_without(use_biomass_band=False)
    w_no_counterfactual = _width_without(use_counterfactual_sigma=False)

    def _contrib(w_without: float) -> Optional[float]:
        if full <= _EPS:
            return None
        return max(0.0, (full - w_without) / full)

    return {
        "width_full": full,
        "width_no_forest_sigma": w_no_forest,
        "width_no_biomass_band": w_no_biomass,
        "width_no_counterfactual_sigma": w_no_counterfactual,
        "contrib_forest_sigma": _contrib(w_no_forest),
        "contrib_biomass_band": _contrib(w_no_biomass),
        "contrib_counterfactual_sigma": _contrib(w_no_counterfactual),
    }
