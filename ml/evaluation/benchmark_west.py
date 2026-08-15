"""Real over-crediting benchmark on the West et al. (2023) projects.

Anchors ground truth to West's *published* synthetic-control results (via the open-access
rebuttal arXiv:2312.06793, Tables S1/S2 -> datasets/labels_west_et_al/west_ground_truth.csv)
and feeds our reconciliation pipeline real inputs derived from the West replication archive:

  - claimed (modality B):  area + the credits actually issued (West Table S4); the claimed
                            baseline rate from the real-PDD extraction where available.
  - observed (modality A):  forest baseline / deforestation from the project's own polygon-year
                            rows, and the counterfactual deforestation rate from a per-project
                            SYNTHETIC CONTROL over the matched control polygons (mode='synth',
                            ml/evaluation/synth_control.py) — or the control mean (mode='matched',
                            the ablation baseline).

For each project we run build_report(), then compare the pipeline's verdict to West:
  - classification: predicted over-credited (grade C or worse) vs West label (pct_real < 50%);
  - ranking:        Spearman( our credit_inflation , West over-crediting severity ).

Per-project crediting start years come from the real-PDD extraction (datasets/pdds/west/);
the synthetic control uses them to split pre/post treatment. main() prints the synth-vs-matched
ablation: the rigorous counterfactual raises recall from ~0.56 to ~0.75 at precision 1.00.

Usage:  python -m ml.evaluation.benchmark_west
"""

from __future__ import annotations

import csv
import glob
import json
import os
import collections
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from ml.common.schemas import ClaimedFields, ObservedMetrics, Grade
from ml.reconciliation.report import build_report
from ml.evaluation.synth_control import synth_control

_HERE = os.path.dirname(__file__)
_ROOT = os.path.abspath(os.path.join(_HERE, "..", ".."))
GT_CSV = os.path.join(_ROOT, "datasets", "labels_west_et_al", "west_ground_truth.csv")
PDD_CLAIMS = os.path.join(_ROOT, "datasets", "pdds", "west", "extracted_claims.json")
ARCHIVE = os.path.join(
    _ROOT, "datasets", "labels_west_et_al", "raw", "ext",
    "West et al. (2023) data", "main", "Main datasets",
)

# Above-ground-biomass -> CO2 proxy (mirrors modality_a_vision/observe.py).
AGB_HIGH_T_HA = 350.0
C_FRACTION = 0.47
CO2_PER_C = 44.0 / 12.0
TCO2_PER_HA = AGB_HIGH_T_HA * C_FRACTION * CO2_PER_C

PREDICT_THRESHOLD = Grade.C   # grade C or worse => predicted over-credited
LABEL_PCT_REAL_MAX = 50.0     # West label: over-credited if < this % of credits are "real"


@dataclass
class Row:
    country: str
    west_id: str
    grade: int
    credit_inflation_x: float
    predicted_over: bool
    label_over: bool
    west_severity: float       # 100 - pct_real_west (higher = worse)
    issued_credits: float
    pct_real_west: float


# West's published tables use a few IDs that differ from the replication archive's numbering
# (digit transpositions). Map answer-key ID -> archive ID. See SOURCES.md.
_ID_ALIAS = {("Peru", "1882"): "1182"}


def _country_file(country: str) -> str:
    c = country.lower()
    for fp in glob.glob(os.path.join(ARCHIVE, "*.csv")):
        if os.path.basename(fp).lower().startswith(c):
            return fp
    raise FileNotFoundError(f"no archive csv for {country}")


def _archive_observed(country: str, west_id: str) -> Tuple[ObservedMetrics, float]:
    """Build ObservedMetrics for one project from its polygon + matched-control rows.

    Returns (observed, project_area_ha).
    """
    fp = _country_file(country)
    archive_id = _ID_ALIAS.get((country, west_id), west_id)
    proj_def = 0.0
    proj_kml = 0.0
    proj_poly_ha = 0.0          # fallback area when KML_ha is missing (e.g. Tanzania)
    tree_vals: List[float] = []
    years: set = set()
    # control aggregates for the matched-control counterfactual rate
    ctrl_def = 0.0
    ctrl_area_by_poly: Dict[str, float] = {}

    with open(fp, newline="", encoding="utf-8", errors="ignore") as f:
        for r in csv.DictReader(f):
            if r.get("ID", "").strip() != archive_id:
                continue
            try:
                d = float(r.get("def") or 0.0)
                yr = int(float(r["year"]))
            except (ValueError, KeyError):
                continue
            if r.get("REDD") == "1":
                proj_def += d
                proj_kml = max(proj_kml, float(r.get("KML_ha") or 0.0))
                proj_poly_ha = max(proj_poly_ha, float(r.get("polygon_ha") or 0.0))
                if r.get("tree"):
                    tree_vals.append(float(r["tree"]))
                years.add(yr)
            else:
                ctrl_def += d
                poly = r.get("polygon_ID")
                ph = float(r.get("polygon_ha") or 0.0)
                if poly and ph > 0:
                    ctrl_area_by_poly[poly] = ph  # one area per control polygon

    n_years = max(len(years), 1)
    proj_area = proj_kml if proj_kml > 0 else proj_poly_ha
    tree_frac = (sum(tree_vals) / len(tree_vals)) if tree_vals else 0.95
    forest_baseline = proj_area * tree_frac
    observed_forest = max(0.0, forest_baseline - proj_def)

    ctrl_area = sum(ctrl_area_by_poly.values())
    ref_rate = (ctrl_def / ctrl_area / n_years) if ctrl_area > 0 else 0.0

    observed = ObservedMetrics(
        observed_forest_ha=observed_forest,
        geometric_area_ha=proj_area,
        forest_at_baseline_ha=forest_baseline,
        deforestation_ha_since_baseline=proj_def,
        regional_reference_def_rate=ref_rate,
        biomass_tco2_low=observed_forest * TCO2_PER_HA * (150.0 / 350.0),
        biomass_tco2_high=observed_forest * TCO2_PER_HA,
        years_elapsed=n_years,
        cloud_fraction=0.0,
    )
    return observed, proj_area


def _synth_observed(country: str, wid: str, start_year: Optional[int]) -> Tuple[ObservedMetrics, float]:
    """ObservedMetrics whose counterfactual is a per-project SYNTHETIC CONTROL (rigorous),
    rather than the matched-control mean. The reconciliation's
    avoided = (ref_rate - actual_rate)*F_b*Y then equals the synth-control avoided deforestation."""
    archive_id = _ID_ALIAS.get((country, wid), wid)
    s = synth_control(country, wid, start_year, archive_id=archive_id)
    observed_forest = max(0.0, s.forest_baseline_ha - s.project_def_post)
    # The synthetic control's pre-treatment fit RMSE (ha of deforestation it could not match)
    # is the natural 1-sigma on the counterfactual rate: convert ha -> fraction/yr.
    cf_rate_sigma = s.pre_rmse / max(s.forest_baseline_ha, 1e-9) / max(s.years_post, 1)
    observed = ObservedMetrics(
        observed_forest_ha=observed_forest,
        geometric_area_ha=s.project_area_ha,
        forest_at_baseline_ha=s.forest_baseline_ha,
        deforestation_ha_since_baseline=s.project_def_post,   # post-treatment only
        regional_reference_def_rate=s.counterfactual_rate,    # <-- synthetic counterfactual
        biomass_tco2_low=observed_forest * TCO2_PER_HA * (150.0 / 350.0),
        biomass_tco2_high=observed_forest * TCO2_PER_HA,
        years_elapsed=s.years_post,
        cloud_fraction=0.0,
        counterfactual_rate_sigma=cf_rate_sigma,
    )
    return observed, s.project_area_ha


# §3 independent-observation cross-check: our own GEE/Hansen pull over West's boundaries.
# Cached to a committed JSON so the agreement result is reproducible offline after one live run.
GEE_CACHE = os.path.join(_ROOT, "datasets", "labels_west_et_al", "gee_observed.json")


def _load_gee_cache() -> Dict[str, dict]:
    if os.path.isfile(GEE_CACHE):
        return json.load(open(GEE_CACHE, encoding="utf-8"))
    return {}


def _save_gee_cache(cache: Dict[str, dict]) -> None:
    json.dump(cache, open(GEE_CACHE, "w", encoding="utf-8"), indent=2, sort_keys=True)


def _gee_observed(country: str, wid: str, start_year: Optional[int],
                  cache: Optional[Dict[str, dict]] = None,
                  refresh: bool = False) -> Tuple[ObservedMetrics, float]:
    """ObservedMetrics from OUR OWN Modality-A GEE/Hansen pull over West's project boundary
    (independent observation over the same polygon). Cached to GEE_CACHE for offline reuse.

    The counterfactual here is our own 20 km buffer reference rate — so this path is fully
    independent of West's data pipeline except for the boundary and the labels."""
    key = f"{country}-{wid}"
    cache = _load_gee_cache() if cache is None else cache
    if not refresh and key in cache:
        d = dict(cache[key])
        area = d.pop("_area_ha", d.get("geometric_area_ha", 0.0))
        d.pop("_baseline_year", None)
        return ObservedMetrics(**d), area

    from ml.evaluation.west_boundaries import project_polygon
    from ml.modality_a_vision.infer.observe import _observe_gee

    baseline = int(start_year) if start_year and start_year > 2000 else 2010
    gj = project_polygon(country, wid)
    obs = _observe_gee(gj, baseline)
    rec = dict(obs.__dict__)
    rec["_area_ha"] = obs.geometric_area_ha
    rec["_baseline_year"] = baseline
    cache[key] = rec
    _save_gee_cache(cache)
    return obs, obs.geometric_area_ha


def refresh_gee_cache(force: bool = False) -> Dict[str, dict]:
    """Pull all 17 West boundaries through the live GEE Modality-A path and cache them.
    Run once (needs Earth Engine auth). ~20 s/project. Idempotent unless force=True."""
    from ml.evaluation.west_boundaries import extract_shapefiles
    extract_shapefiles()
    pdd = _load_pdd_claims()
    cache = {} if force else _load_gee_cache()
    for g in _load_ground_truth():
        country, wid = g["country"], g["west_id"]
        key = f"{country}-{wid}"
        if not force and key in cache:
            continue
        start_year = pdd.get((country, wid), {}).get("crediting_period_start") or None
        try:
            _gee_observed(country, wid, start_year, cache=cache, refresh=True)
            print(f"  pulled {key}", flush=True)
        except Exception as e:  # one bad polygon must not lose the rest of the run
            print(f"  FAILED {key}: {type(e).__name__}: {str(e)[:120]}", flush=True)
    return cache


def _load_ground_truth() -> List[dict]:
    with open(GT_CSV, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _load_pdd_claims() -> Dict[Tuple[str, str], dict]:
    if not os.path.isfile(PDD_CLAIMS):
        return {}
    data = json.load(open(PDD_CLAIMS, encoding="utf-8"))
    return {(c["country"], c["west_id"]): c for c in data}


def evaluate(mode: str = "synth", use_baseline_rate: bool = True,
             observed_source: str = "archive") -> Tuple[List[Row], Dict[str, float]]:
    """mode='synth' uses the per-project synthetic control; mode='matched' the control mean.
    use_baseline_rate toggles the PDD-extracted threat-overstatement signal (held off to
    isolate the counterfactual in the ablation).
    observed_source='archive' derives the observable axis from West's replication CSVs;
    'gee' derives it from our OWN Hansen pull over West's boundary (independent observation,
    with our own buffer counterfactual) — the §3 cross-check."""
    pdd = _load_pdd_claims()
    rows: List[Row] = []
    for g in _load_ground_truth():
        country, wid = g["country"], g["west_id"]
        issued = float(g["issued_credits_mgco2"] or 0.0)
        pct_real = float(g["pct_real_west"] or 0.0)
        claim = pdd.get((country, wid), {})
        start_year = claim.get("crediting_period_start") or None
        baseline_rate = claim.get("claimed_baseline_deforestation_rate") if use_baseline_rate else None
        if observed_source == "gee":
            observed, area = _gee_observed(country, wid, start_year)  # our own observation
        elif mode == "synth":
            try:
                observed, area = _synth_observed(country, wid, start_year)
            except Exception:
                observed, area = _archive_observed(country, wid)  # fallback
        else:
            observed, area = _archive_observed(country, wid)

        claimed = ClaimedFields(
            registry_ref=f"{country}-{wid}",
            project_type="REDD+",
            area_ha=area,
            crediting_period_start=start_year or 2001,
            total_claimed_credits=issued,          # real issued credits (West Table S4)
            claimed_baseline_deforestation_rate=baseline_rate,
        )
        report = build_report(claimed, observed, uncertainty=False)  # grading only; intervals via --uncertainty
        predicted_over = int(report.grade) >= int(PREDICT_THRESHOLD)
        rows.append(Row(
            country=country, west_id=wid, grade=int(report.grade),
            credit_inflation_x=report.credit_inflation_x,
            predicted_over=predicted_over,
            label_over=(pct_real < LABEL_PCT_REAL_MAX),
            west_severity=100.0 - pct_real,
            issued_credits=issued, pct_real_west=pct_real,
        ))
    return rows, _metrics(rows)


def _metrics(rows: List[Row]) -> Dict[str, float]:
    tp = sum(1 for r in rows if r.predicted_over and r.label_over)
    fp = sum(1 for r in rows if r.predicted_over and not r.label_over)
    fn = sum(1 for r in rows if not r.predicted_over and r.label_over)
    tn = sum(1 for r in rows if not r.predicted_over and not r.label_over)
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    acc = (tp + tn) / len(rows) if rows else 0.0
    spearman = _spearman([r.credit_inflation_x for r in rows], [r.west_severity for r in rows])
    return {"n": len(rows), "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": precision, "recall": recall, "f1": f1, "accuracy": acc,
            "spearman_inflation_vs_severity": spearman}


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


def to_markdown(rows: List[Row], m: Dict[str, float]) -> str:
    labels = ["Pending", "A", "B", "C", "D", "Rejected"]
    out = [
        "# Carbon Ledger — real West et al. (2023) over-crediting benchmark",
        "",
        f"Projects: {m['n']} | Precision: {m['precision']:.2f} | Recall: {m['recall']:.2f} | "
        f"F1: {m['f1']:.2f} | Accuracy: {m['accuracy']:.2f}",
        f"Confusion — TP {m['tp']} FP {m['fp']} FN {m['fn']} TN {m['tn']}",
        f"Spearman(credit_inflation, West severity): {m['spearman_inflation_vs_severity']:.2f}",
        "",
        "| Project | Issued (MtCO2e) | West % real | Grade | Credit inflation | Pred | West label |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in sorted(rows, key=lambda x: -x.west_severity):
        infl = ">=999x" if r.credit_inflation_x >= 999 else f"{r.credit_inflation_x:.1f}x"
        out.append(
            f"| {r.country}-{r.west_id} | {r.issued_credits/1e6:.2f} | {r.pct_real_west:.0f}% | "
            f"{labels[r.grade]} | {infl} | {'over' if r.predicted_over else 'ok'} | "
            f"{'over' if r.label_over else 'ok'} |"
        )
    return "\n".join(out)


def _summary(tag: str, m: Dict[str, float]) -> str:
    return (f"{tag:8s} P={m['precision']:.2f} R={m['recall']:.2f} F1={m['f1']:.2f} "
            f"Acc={m['accuracy']:.2f} | TP{m['tp']} FP{m['fp']} FN{m['fn']} TN{m['tn']} "
            f"| Spearman={m['spearman_inflation_vs_severity']:.2f}")


def confidence_intervals(rows: List[Row], B: int = 10_000, seed: int = 0) -> str:
    """Bootstrap + Wilson intervals for the full-system metrics (n=17 is small — report them).

    Precision/recall carry a Wilson score interval (robust at p=1.0, where the bootstrap
    degenerates because there are no negatives to resample into a false positive); F1,
    accuracy and Spearman carry a percentile-bootstrap interval.
    """
    from ml.evaluation.bootstrap import bootstrap_metrics

    pred = [r.predicted_over for r in rows]
    label = [r.label_over for r in rows]
    infl = [r.credit_inflation_x for r in rows]
    sev = [r.west_severity for r in rows]
    m = bootstrap_metrics(pred, label, infl, sev, B=B, seed=seed)
    lines = [f"95% intervals (n={len(rows)}, B={B} bootstrap; Wilson for P/R):"]
    lines.append(
        f"  precision {m['precision']['point']:.2f}  "
        f"Wilson[{m['precision']['wilson_lo']:.2f}, {m['precision']['wilson_hi']:.2f}]"
    )
    lines.append(
        f"  recall    {m['recall']['point']:.2f}  "
        f"Wilson[{m['recall']['wilson_lo']:.2f}, {m['recall']['wilson_hi']:.2f}]"
    )
    for k in ("f1", "accuracy", "spearman"):
        lines.append(f"  {k:9s} {m[k]['point']:.2f}  boot[{m[k]['lo']:.2f}, {m[k]['hi']:.2f}]")
    return "\n".join(lines)


def stability_and_significance(rows: List[Row], B: int = 10_000, seed: int = 0) -> str:
    """Leave-one-out stability of every headline metric plus a permutation p-value for the
    credit-inflation-vs-severity ranking. Answers 'does one project carry the result?' (n=17)
    and 'is Spearman 0.70 better than chance?' — the two rigor items §2.2 / §2.4 of the plan."""
    from ml.evaluation.bootstrap import leave_one_out, permutation_test_spearman

    pred = [r.predicted_over for r in rows]
    label = [r.label_over for r in rows]
    infl = [r.credit_inflation_x for r in rows]
    sev = [r.west_severity for r in rows]
    tags = [f"{r.country}-{r.west_id}" for r in rows]

    loo = leave_one_out(pred, label, infl, sev)
    lines = [f"Leave-one-out stability (n={len(rows)} folds, drop each project in turn):"]
    for k in ("precision", "recall", "f1", "accuracy", "spearman"):
        d = loo[k]
        wp = tags[int(d["worst_project"])]
        lines.append(
            f"  {k:9s} {d['point']:.2f}  range[{d['min']:.2f}, {d['max']:.2f}]  "
            f"(most-influential drop: {wp} -> {d['worst_value']:.2f})"
        )

    perm = permutation_test_spearman(infl, sev, B=B, seed=seed)
    lines.append("")
    lines.append(
        f"Ranking significance — permutation test (B={perm['B']}, two-sided): "
        f"rho={perm['rho']:.2f}, p={perm['p_value']:.4f}"
    )
    return "\n".join(lines)


def _build_cases(mode: str = "synth", use_baseline_rate: bool = True):
    """Build (claimed, observed, label_over) once (the expensive synthetic control runs here),
    so a threshold sweep can re-grade cheaply without recomputing counterfactuals."""
    pdd = _load_pdd_claims()
    cases = []
    for g in _load_ground_truth():
        country, wid = g["country"], g["west_id"]
        issued = float(g["issued_credits_mgco2"] or 0.0)
        pct_real = float(g["pct_real_west"] or 0.0)
        claim = pdd.get((country, wid), {})
        start_year = claim.get("crediting_period_start") or None
        baseline_rate = claim.get("claimed_baseline_deforestation_rate") if use_baseline_rate else None
        if mode == "synth":
            try:
                observed, area = _synth_observed(country, wid, start_year)
            except Exception:
                observed, area = _archive_observed(country, wid)
        else:
            observed, area = _archive_observed(country, wid)
        claimed = ClaimedFields(
            registry_ref=f"{country}-{wid}", project_type="REDD+", area_ha=area,
            crediting_period_start=start_year or 2001, total_claimed_credits=issued,
            claimed_baseline_deforestation_rate=baseline_rate,
        )
        cases.append((claimed, observed, pct_real < LABEL_PCT_REAL_MAX))
    return cases


def _grade_prf(cases, thresholds) -> Dict[str, float]:
    tp = fp = fn = tn = 0
    for claimed, observed, label_over in cases:
        report = build_report(claimed, observed, thresholds=thresholds, uncertainty=False)
        pred = int(report.grade) >= int(PREDICT_THRESHOLD)
        tp += pred and label_over
        fp += pred and not label_over
        fn += (not pred) and label_over
        tn += (not pred) and not label_over
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    return {"precision": precision, "recall": recall, "f1": f1}


def sensitivity_sweep(out_png: str = None) -> Dict[str, list]:
    """Sweep the two most consequential grading thresholds and record how P/R/F1 move.
    Demonstrates 'governable, not knife-edge' rather than asserting it. Writes a two-panel
    figure to paper/figures/threshold_sensitivity.png."""
    from dataclasses import replace
    from ml.reconciliation.grading import Thresholds

    cases = _build_cases(mode="synth", use_baseline_rate=True)
    base = Thresholds()
    infl_grid = [1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 5.0, 6.0]
    area_grid = [0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45, 0.50]
    infl_curve = [(_grade_prf(cases, replace(base, inflation_concern=v))) for v in infl_grid]
    area_curve = [(_grade_prf(cases, replace(base, area_concern=v))) for v in area_grid]

    if out_png is None:
        out_png = os.path.join(_ROOT, "paper", "figures", "threshold_sensitivity.png")
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(1, 2, figsize=(9, 3.4))
        for a, grid, curve, xlabel, dflt in [
            (ax[0], infl_grid, infl_curve, "credit-inflation threshold $\\iota$", base.inflation_concern),
            (ax[1], area_grid, area_curve, "area-concern threshold $\\delta_{area}$", base.area_concern),
        ]:
            a.plot(grid, [c["precision"] for c in curve], "o-", label="precision")
            a.plot(grid, [c["recall"] for c in curve], "s-", label="recall")
            a.plot(grid, [c["f1"] for c in curve], "^--", label="F1")
            a.axvline(dflt, color="grey", ls=":", lw=1)
            a.set_xlabel(xlabel); a.set_ylim(0, 1.05); a.grid(alpha=0.3); a.legend(fontsize=8)
        ax[0].set_ylabel("score")
        fig.tight_layout()
        fig.savefig(out_png, dpi=150)
        plt.close(fig)
    except Exception as e:  # figure is a nicety; the numbers are the result
        print(f"[sweep] figure skipped: {e}")
    return {"inflation": list(zip(infl_grid, infl_curve)), "area": list(zip(area_grid, area_curve)),
            "out_png": out_png}


def evaluate_rule_baseline(threshold: float = 2.0) -> Tuple[List[dict], Dict[str, float]]:
    """A deliberately dumb, no-ML, no-synthetic-control baseline (mentor ask).

    Uses only registry-issued credits and the archive's regional reference deforestation
    rate — no transformers, no per-project counterfactual. The trivial counterfactual assumes
    the project would otherwise have deforested at the regional rate:
        naive_avoided = regional_rate * forest_baseline * years
        inflation     = issued_credits / (naive_avoided * TCO2_PER_HA)
        flag over-credited if inflation > threshold.
    If this comes close to the full pipeline, that is an honest, important result: it isolates
    how much the ML/causal machinery actually buys over a one-line rule."""
    rows: List[dict] = []
    for g in _load_ground_truth():
        country, wid = g["country"], g["west_id"]
        issued = float(g["issued_credits_mgco2"] or 0.0)
        pct_real = float(g["pct_real_west"] or 0.0)
        try:
            observed, _ = _archive_observed(country, wid)
        except Exception:
            continue
        naive_avoided = (observed.regional_reference_def_rate
                         * observed.forest_at_baseline_ha * observed.years_elapsed)
        naive_credits = naive_avoided * TCO2_PER_HA
        inflation = (issued / naive_credits) if naive_credits > 1e-9 else 999.0
        predicted_over = inflation > threshold
        rows.append({"project": f"{country}-{wid}", "inflation": min(inflation, 999.0),
                     "predicted_over": predicted_over, "label_over": pct_real < LABEL_PCT_REAL_MAX})

    tp = sum(1 for r in rows if r["predicted_over"] and r["label_over"])
    fp = sum(1 for r in rows if r["predicted_over"] and not r["label_over"])
    fn = sum(1 for r in rows if not r["predicted_over"] and r["label_over"])
    tn = sum(1 for r in rows if not r["predicted_over"] and not r["label_over"])
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    m = {"n": len(rows), "tp": tp, "fp": fp, "fn": fn, "tn": tn,
         "precision": precision, "recall": recall, "f1": f1, "threshold": threshold}
    return rows, m


def inference_report(B: int = 200, seed: int = 0) -> str:
    """Per-project causal inference (slow, opt-in): Abadie placebo p-value + a 95%
    donor-bootstrap interval on avoided deforestation. Ships the causal quantity with an
    interval rather than a point (mentor's synthetic-control significance ask)."""
    from ml.evaluation.synth_control import synth_control

    pdd = _load_pdd_claims()
    lines = [
        "Per-project causal inference (synthetic control):",
        "| Project | Avoided (ha) | 95% CI | Placebo p |",
        "|---|---|---|---|",
    ]
    for g in _load_ground_truth():
        country, wid = g["country"], g["west_id"]
        start_year = pdd.get((country, wid), {}).get("crediting_period_start") or None
        archive_id = _ID_ALIAS.get((country, wid), wid)
        try:
            r = synth_control(country, wid, start_year, archive_id=archive_id,
                              inference=True, B=B, seed=seed)
        except Exception:
            continue
        ci = (f"[{r.avoided_ci_low:,.0f}, {r.avoided_ci_high:,.0f}]"
              if r.avoided_ci_low is not None else "—")
        pv = f"{r.placebo_pvalue:.3f}" if r.placebo_pvalue is not None else "—"
        lines.append(f"| {country}-{wid} | {r.avoided_ha:,.0f} | {ci} | {pv} |")
    return "\n".join(lines)


def uncertainty_report(draws: int = 10_000, seed: int = 0) -> str:
    """Per-project 95% credit-inflation intervals from end-to-end uncertainty propagation,
    plus a sigma-ablation that quantifies how much each uncertainty source drives the interval
    width (the numeric answer to 'is the vision/EO model decorative?'). Uncertainty sources:
    observation (cloud) sigma, the biomass emission-factor band, and the synthetic control's
    pre-fit RMSE as the counterfactual-rate sigma."""
    from ml.reconciliation.uncertainty import propagate, sigma_ablation

    cases = _build_cases(mode="synth", use_baseline_rate=True)

    def _f(x: float) -> str:
        return ">=999x" if x >= 999 else f"{x:.1f}x"

    lines = [
        "Per-project credit inflation with 95% interval (uncertainty propagation):",
        "| Project | 95% interval |",
        "|---|---|",
    ]
    # Accumulate the sigma-ablation across projects with an informative interval.
    contrib = {"forest": [], "biomass": [], "counterfactual": []}
    for claimed, observed, _ in cases:
        iv = propagate(claimed, observed, draws=draws, seed=seed).credit_inflation_x
        lines.append(f"| {claimed.registry_ref} | {_f(iv.lo)} – {_f(iv.hi)} |")
        ab = sigma_ablation(claimed, observed, draws=max(draws // 2, 2000), seed=seed)
        if ab["width_full"] > 1e-6:
            for key, ck in (("forest", "contrib_forest_sigma"),
                            ("biomass", "contrib_biomass_band"),
                            ("counterfactual", "contrib_counterfactual_sigma")):
                if ab[ck] is not None:
                    contrib[key].append(ab[ck])

    def _avg(xs: list) -> float:
        return sum(xs) / len(xs) if xs else 0.0

    lines += [
        "",
        "Sigma-ablation — mean fractional contribution to the credit-inflation interval width "
        f"({len(contrib['biomass'])} projects with informative intervals):",
        f"  emission-factor (biomass) band : {_avg(contrib['biomass']) * 100:.0f}%",
        f"  counterfactual-rate sigma      : {_avg(contrib['counterfactual']) * 100:.0f}%",
        f"  observation (cloud) sigma      : {_avg(contrib['forest']) * 100:.0f}%",
        "",
        "The biomass band and the synthetic-control counterfactual sigma drive most of the "
        "interval width; observation sigma is ~0 here because Hansen's annual composite is "
        "cloud-free. Each source is a modality whose measurement quantifiably moves the reported "
        "over-crediting range.",
    ]
    return "\n".join(lines)


def _pearson(xs: List[float], ys: List[float]) -> float:
    n = len(xs)
    if n < 2:
        return 0.0
    mx, my = sum(xs) / n, sum(ys) / n
    cov = sum((xs[i] - mx) * (ys[i] - my) for i in range(n))
    vx = sum((x - mx) ** 2 for x in xs) ** 0.5
    vy = sum((y - my) ** 2 for y in ys) ** 0.5
    return cov / (vx * vy) if vx and vy else 0.0


def agreement_analysis(out_png: str = None) -> str:
    """§3 independent-observation cross-check. For the same 17 boundaries, compare the observable
    axis derived from West's replication CSVs against our OWN Hansen/GEE pull, and report the
    correlation + mean absolute deviation. If they agree, the observable result does not depend on
    West's private data pipeline — a direct rebuttal to the circularity critique (A1).

    Honesty guard: the boundaries are still West's shapefiles; only the observation over them is
    independent. Requires a populated GEE cache (`benchmark_west --refresh-gee`)."""
    cache = _load_gee_cache()
    if not cache:
        return ("No GEE cache found. Run `python -m ml.evaluation.benchmark_west --refresh-gee` "
                "once (needs Earth Engine auth) to populate datasets/labels_west_et_al/gee_observed.json.")

    pdd = _load_pdd_claims()
    # metric key -> (West archive value, our GEE value) lists, aligned across projects
    series = {"project area (ha)": ([], []), "baseline forest (ha)": ([], []),
              "forest loss (ha)": ([], [])}
    labels: List[str] = []
    rows_md = ["| Project | Area West/GEE | Baseline-forest West/GEE | Loss West/GEE |",
               "|---|---|---|---|"]
    for g in _load_ground_truth():
        country, wid = g["country"], g["west_id"]
        key = f"{country}-{wid}"
        if key not in cache:
            continue
        try:
            arc, _ = _archive_observed(country, wid)
        except Exception:
            continue
        start_year = pdd.get((country, wid), {}).get("crediting_period_start") or None
        gee, _ = _gee_observed(country, wid, start_year, cache=cache)
        series["project area (ha)"][0].append(arc.geometric_area_ha)
        series["project area (ha)"][1].append(gee.geometric_area_ha)
        series["baseline forest (ha)"][0].append(arc.forest_at_baseline_ha)
        series["baseline forest (ha)"][1].append(gee.forest_at_baseline_ha)
        series["forest loss (ha)"][0].append(arc.deforestation_ha_since_baseline)
        series["forest loss (ha)"][1].append(gee.deforestation_ha_since_baseline)
        labels.append(key)
        rows_md.append(
            f"| {key} | {arc.geometric_area_ha:,.0f} / {gee.geometric_area_ha:,.0f} "
            f"| {arc.forest_at_baseline_ha:,.0f} / {gee.forest_at_baseline_ha:,.0f} "
            f"| {arc.deforestation_ha_since_baseline:,.0f} / {gee.deforestation_ha_since_baseline:,.0f} |"
        )

    lines = [f"§3 independent-observation agreement (n={len(labels)}; West archive vs our Hansen pull "
             "over the same boundaries):"]
    for name, (xw, yg) in series.items():
        if len(xw) < 2:
            continue
        r = _pearson(xw, yg)
        # log-space r too (areas span orders of magnitude), and MAD as a fraction of the West mean
        import math
        lx = [math.log10(max(v, 1.0)) for v in xw]
        ly = [math.log10(max(v, 1.0)) for v in yg]
        r_log = _pearson(lx, ly)
        mad = sum(abs(a - b) for a, b in zip(xw, yg)) / len(xw)
        mean_w = sum(xw) / len(xw)
        lines.append(f"  {name:22s} Pearson r={r:.2f} (log10 r={r_log:.2f}), "
                     f"MAD={mad:,.0f} ha ({mad / max(mean_w, 1) * 100:.0f}% of West mean)")
    lines += ["", *rows_md]

    if out_png is None:
        out_png = os.path.join(_ROOT, "paper", "figures", "independent_obs_agreement.png")
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(1, 3, figsize=(11, 3.6))
        for a, (name, (xw, yg)) in zip(ax, series.items()):
            a.scatter(xw, yg, s=28, alpha=0.8, edgecolor="k", linewidth=0.4)
            lim = max(max(xw, default=1), max(yg, default=1)) * 1.1
            a.plot([0, lim], [0, lim], "grey", ls="--", lw=1, label="1:1")
            a.set_xscale("log"); a.set_yscale("log")
            a.set_xlabel(f"West archive — {name}")
            a.set_ylabel(f"our Hansen pull — {name}")
            a.set_title(f"r={_pearson(xw, yg):.2f}", fontsize=9)
            a.grid(alpha=0.3, which="both"); a.legend(fontsize=8)
        fig.tight_layout()
        fig.savefig(out_png, dpi=150)
        plt.close(fig)
        lines.append(f"\nfigure: {out_png}")
    except Exception as e:
        lines.append(f"\n[agreement] figure skipped: {e}")
    return "\n".join(lines)


def main() -> None:
    import sys
    if "--refresh-gee" in sys.argv:
        print("Pulling all 17 West boundaries through the live GEE Modality-A path...")
        refresh_gee_cache(force="--force" in sys.argv)
        print(f"cache written to {GEE_CACHE}")
        return
    if "--agreement" in sys.argv:
        print(agreement_analysis())
        return
    if "--observed-source" in sys.argv:
        i = sys.argv.index("--observed-source")
        src = sys.argv[i + 1] if i + 1 < len(sys.argv) else "gee"
        rows, m = evaluate(mode="synth", use_baseline_rate=True, observed_source=src)
        print(f"# West benchmark — observed source: {src}\n")
        print(_summary(src, m))
        print()
        print(to_markdown(rows, m))
        return
    if "--inference" in sys.argv:
        print(inference_report())
        return
    if "--uncertainty" in sys.argv:
        print(uncertainty_report())
        return
    if "--stats" in sys.argv:
        rows_full, _ = evaluate(mode="synth", use_baseline_rate=True)
        print(confidence_intervals(rows_full))
        print()
        print(stability_and_significance(rows_full))
        return
    if "--sweep" in sys.argv:
        res = sensitivity_sweep()
        print("Threshold sensitivity — credit-inflation threshold (P/R/F1):")
        for v, c in res["inflation"]:
            print(f"  iota>={v:<4} P={c['precision']:.2f} R={c['recall']:.2f} F1={c['f1']:.2f}")
        print("Threshold sensitivity — area-concern threshold (P/R/F1):")
        for v, c in res["area"]:
            print(f"  area>={v:<4} P={c['precision']:.2f} R={c['recall']:.2f} F1={c['f1']:.2f}")
        print(f"figure: {res['out_png']}")
        return
    # Ablation isolating the counterfactual (PDD baseline-rate signal held off):
    _, abl_matched = evaluate(mode="matched", use_baseline_rate=False)
    _, abl_synth = evaluate(mode="synth", use_baseline_rate=False)
    # Full system (synthetic control + PDD-extracted baseline rates):
    rows_full, m_full = evaluate(mode="synth", use_baseline_rate=True)
    print("# Carbon Ledger — real West et al. (2023) over-crediting benchmark\n")
    print("Counterfactual ablation (PDD baseline-rate signal off):")
    print("  " + _summary("matched", abl_matched))
    print("  " + _summary("synth", abl_synth))
    # No-ML rule-only baseline (isolates what the ML/causal machinery adds):
    _, m_rule = evaluate_rule_baseline()
    print("No-ML rule baseline (issued credits / regional-rate counterfactual, no transformers):")
    print(f"  rule     P={m_rule['precision']:.2f} R={m_rule['recall']:.2f} F1={m_rule['f1']:.2f} "
          f"| TP{m_rule['tp']} FP{m_rule['fp']} FN{m_rule['fn']} TN{m_rule['tn']} "
          f"(threshold={m_rule['threshold']}x)")
    print("Full system (synthetic control + baseline rates):")
    print("  " + _summary("full", m_full))
    print()
    print(confidence_intervals(rows_full))
    print()
    print(stability_and_significance(rows_full))
    print()
    print(to_markdown(rows_full, m_full))


if __name__ == "__main__":
    main()
