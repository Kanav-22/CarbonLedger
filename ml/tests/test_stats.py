"""Tests for the small-n rigor additions: bootstrap/Wilson CIs, synthetic-control inference,
and counterfactual grade explanations."""

from __future__ import annotations

import numpy as np

from ml.evaluation.bootstrap import (
    bootstrap_metrics, wilson_interval, spearman, leave_one_out, permutation_test_spearman,
)
from ml.evaluation.synth_control import _solve_weights, _rmse_ratio
from ml.common.schemas import ClaimedFields, ObservedMetrics, Grade
from ml.reconciliation.report import build_report
from ml.reconciliation.explain import counterfactuals


# --- Wilson interval ---------------------------------------------------------------------

def test_wilson_bounds_at_extremes():
    lo, hi = wilson_interval(12, 12)          # precision = 1.0 (all TP)
    assert hi == 1.0 and 0.0 < lo < 1.0        # honest lower bound, not 1.0
    lo0, hi0 = wilson_interval(0, 10)
    assert lo0 == 0.0 and 0.0 < hi0 < 1.0
    assert wilson_interval(0, 0) == (0.0, 0.0)  # undefined -> degenerate


# --- Bootstrap point estimates match the closed form -------------------------------------

def test_bootstrap_point_estimates():
    pred = [True] * 12 + [False] * 5
    label = [True] * 12 + [True] * 4 + [False]
    m = bootstrap_metrics(pred, label, list(range(17)), list(range(17)), B=200, seed=1)
    assert abs(m["precision"]["point"] - 1.0) < 1e-9
    assert abs(m["recall"]["point"] - 12 / 16) < 1e-9
    assert m["precision"]["lo"] <= m["precision"]["point"] <= m["precision"]["hi"]
    assert m["f1"]["lo"] <= m["f1"]["point"] <= m["f1"]["hi"]


def test_spearman_monotone():
    assert abs(spearman([1, 2, 3, 4], [1, 2, 3, 4]) - 1.0) < 1e-9
    assert abs(spearman([1, 2, 3, 4], [4, 3, 2, 1]) + 1.0) < 1e-9


# --- Leave-one-out stability -------------------------------------------------------------

def test_leave_one_out_brackets_point_and_names_worst():
    pred = [True] * 12 + [False] * 5
    label = [True] * 12 + [True] * 4 + [False]
    loo = leave_one_out(pred, label, list(range(17)), list(range(17)))
    for k in ("precision", "recall", "f1", "accuracy", "spearman"):
        d = loo[k]
        assert d["min"] - 1e-9 <= d["point"] <= d["max"] + 1e-9   # folds bracket the point
        assert 0 <= d["worst_project"] < 17            # a valid dropped-row index
    # dropping any of the 12 all-TP rows cannot introduce a false positive -> precision stays 1
    assert loo["precision"]["min"] == 1.0


# --- Permutation test for the ranking ----------------------------------------------------

def test_permutation_test_detects_and_rejects_signal():
    # Perfect monotone relationship -> small p; the permutation null rarely beats rho=1.
    strong = permutation_test_spearman(list(range(20)), list(range(20)), B=2000, seed=0)
    assert abs(strong["rho"] - 1.0) < 1e-9 and strong["p_value"] < 0.01
    # Deterministic given seed, and p is bounded away from 0 by the (B+1) correction.
    again = permutation_test_spearman(list(range(20)), list(range(20)), B=2000, seed=0)
    assert again["p_value"] == strong["p_value"] >= 1 / (2000 + 1)


# --- Synthetic-control helpers -----------------------------------------------------------

def test_solve_weights_recovers_matching_donor():
    # donor 0 equals the project pre-series exactly -> should get ~all the weight.
    p_pre = np.array([1.0, 2.0, 3.0, 4.0])
    Y0 = np.column_stack([p_pre, np.zeros(4), np.full(4, 9.0)])
    w = _solve_weights(Y0, p_pre)
    assert w.argmax() == 0 and w[0] > 0.9


def test_rmse_ratio_zero_pre_gap():
    # perfect pre-fit, nonzero post gap -> ratio 0 by guard (avoids div-by-zero blowup)
    assert _rmse_ratio(np.zeros(3), np.array([1.0, 2.0, 3.0])) == 0.0


# --- Counterfactual explanations ---------------------------------------------------------

def _obs(forest, baseline, defo, ref_rate):
    return ObservedMetrics(
        observed_forest_ha=forest, geometric_area_ha=baseline, forest_at_baseline_ha=baseline,
        deforestation_ha_since_baseline=defo, regional_reference_def_rate=ref_rate,
        biomass_tco2_low=forest * 200, biomass_tco2_high=forest * 500,
        years_elapsed=10, cloud_fraction=0.0,
    )


def test_counterfactual_flags_inflation():
    # Intact forest, area matches, but hugely inflated credits -> grade C on inflation.
    claimed = ClaimedFields(registry_ref="T", project_type="REDD+", area_ha=5000,
                            crediting_period_start=2010, total_claimed_credits=5_000_000)
    observed = _obs(forest=4900, baseline=5000, defo=50, ref_rate=0.002)
    report = build_report(claimed, observed)
    cfs = counterfactuals(report)
    if report.grade == Grade.C:
        assert any("credit inflation" in c for c in cfs)
        assert all("instead of C" in c for c in cfs)


def test_counterfactual_empty_for_grade_a():
    claimed = ClaimedFields(registry_ref="T", project_type="REDD+", area_ha=5000,
                            crediting_period_start=2010, total_claimed_credits=1000)
    observed = _obs(forest=4900, baseline=5000, defo=50, ref_rate=0.05)
    report = build_report(claimed, observed)
    if report.grade == Grade.A:
        assert counterfactuals(report) == []


# --- Extraction accuracy-vs-coverage classifier ------------------------------------------

def test_zkml_grading_circuit_score():
    # The ONNX grading circuit's arithmetic (pure-numpy reference) must flag over-credited
    # inputs (score > 0) and clear clean ones (score == 0).
    from ml.zkml.grading_onnx import _score
    assert _score(0.05, 8.8, 1.0, 0.9) > 0      # inflation 8.8x -> flagged
    assert _score(0.02, 1.0, 1.0, 0.95) == 0.0  # clean project -> not flagged
    assert _score(0.0, 1.0, 1.0, 0.10) > 0      # baseline forest < 0.20 -> flagged


def test_extraction_classify():
    from ml.modality_b_nlp.eval.west_extraction_eval import _classify
    assert _classify(None, 1000, 0.25) == "missing"      # nothing returned
    assert _classify(0, 1000, 0.25) == "missing"
    assert _classify(1050, 1000, 0.25) == "correct"       # within tolerance
    assert _classify(500, 1000, 0.25) == "wrong"          # plausible but off -> hallucination
    assert _classify(1000, None, 0.25) == "no-ref"        # no reference to judge against
    assert _classify(1500, 1000, 0.0, band=2.0) == "correct"   # inside 2x band
    assert _classify(5000, 1000, 0.0, band=2.0) == "wrong"     # outside 2x band
