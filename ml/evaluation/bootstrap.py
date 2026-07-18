"""Distribution-free uncertainty for the small-n benchmarks.

n=17 (West) is small, so every headline P/R/F1/Spearman must ship with an interval, not a
bare point estimate. This module provides two complementary, dependency-light tools:

  - Wilson score intervals for the proportions precision and recall (exact-ish, well-behaved
    at the extremes where the normal approximation fails — precision here is often 1.0);
  - percentile bootstrap intervals for F1, accuracy and Spearman, which have no closed form.

Both are stdlib-only and deterministic given a seed (reproducibility for the paper). They
operate on primitive lists so they are decoupled from the two benchmark modules (no import
cycle with benchmark_west / benchmark).
"""

from __future__ import annotations

import math
import random
from typing import Dict, List, Sequence, Tuple


# --------------------------------------------------------------------------------------
# Point metrics (mirrors benchmark_west._metrics / benchmark._prf, kept local + decoupled)
# --------------------------------------------------------------------------------------

def _confusion(pred: Sequence[bool], label: Sequence[bool]) -> Tuple[int, int, int, int]:
    tp = sum(1 for p, y in zip(pred, label) if p and y)
    fp = sum(1 for p, y in zip(pred, label) if p and not y)
    fn = sum(1 for p, y in zip(pred, label) if not p and y)
    tn = sum(1 for p, y in zip(pred, label) if not p and not y)
    return tp, fp, fn, tn


def _prf(pred: Sequence[bool], label: Sequence[bool]) -> Dict[str, float]:
    tp, fp, fn, tn = _confusion(pred, label)
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    acc = (tp + tn) / len(pred) if pred else 0.0
    return {"precision": precision, "recall": recall, "f1": f1, "accuracy": acc}


def spearman(xs: Sequence[float], ys: Sequence[float]) -> float:
    """Spearman rank correlation with average-rank tie handling (stdlib only)."""
    n = len(xs)
    if n < 2:
        return 0.0

    def ranks(v: Sequence[float]) -> List[float]:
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


# --------------------------------------------------------------------------------------
# Wilson score interval for a proportion (precision / recall)
# --------------------------------------------------------------------------------------

def wilson_interval(k: int, n: int, z: float = 1.96) -> Tuple[float, float]:
    """Wilson score interval for k successes out of n (default 95%).

    Robust at p=0 and p=1 (unlike the normal approximation), which is exactly the regime
    here — e.g. precision = TP/(TP+FP) = 1.0. Returns (0.0, 0.0) for n=0 (undefined).
    """
    if n <= 0:
        return (0.0, 0.0)
    phat = k / n
    z2 = z * z
    denom = 1.0 + z2 / n
    centre = (phat + z2 / (2 * n)) / denom
    half = (z * math.sqrt((phat * (1 - phat) + z2 / (4 * n)) / n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def precision_recall_wilson(pred: Sequence[bool], label: Sequence[bool], z: float = 1.96) -> Dict[str, Tuple[float, float]]:
    tp, fp, fn, _ = _confusion(pred, label)
    return {
        "precision": wilson_interval(tp, tp + fp, z),
        "recall": wilson_interval(tp, tp + fn, z),
    }


# --------------------------------------------------------------------------------------
# Percentile bootstrap (F1, accuracy, Spearman)
# --------------------------------------------------------------------------------------

def _percentile(sorted_vals: List[float], q: float) -> float:
    """Linear-interpolation percentile, q in [0,1]. Assumes sorted_vals is sorted."""
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = q * (len(sorted_vals) - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_vals[lo]
    frac = pos - lo
    return sorted_vals[lo] * (1 - frac) + sorted_vals[hi] * frac


def _ci(vals: List[float], alpha: float = 0.05) -> Tuple[float, float]:
    s = sorted(vals)
    return (_percentile(s, alpha / 2), _percentile(s, 1 - alpha / 2))


def bootstrap_metrics(
    pred: Sequence[bool],
    label: Sequence[bool],
    infl: Sequence[float],
    severity: Sequence[float],
    B: int = 10_000,
    seed: int = 0,
    alpha: float = 0.05,
) -> Dict[str, Dict[str, float]]:
    """Bootstrap the whole metric bundle over the project rows (resample with replacement).

    Returns, for each metric, a dict {point, lo, hi}. Precision/recall additionally carry a
    Wilson interval under keys precision_wilson / recall_wilson. `infl` and `severity` feed
    the Spearman(credit_inflation, West severity) statistic.
    """
    n = len(pred)
    rng = random.Random(seed)

    point = _prf(pred, label)
    point["spearman"] = spearman(infl, severity)

    acc: Dict[str, List[float]] = {k: [] for k in ("precision", "recall", "f1", "accuracy", "spearman")}
    for _ in range(B):
        idx = [rng.randrange(n) for _ in range(n)]
        bp = [pred[i] for i in idx]
        by = [label[i] for i in idx]
        m = _prf(bp, by)
        for k in ("precision", "recall", "f1", "accuracy"):
            acc[k].append(m[k])
        acc["spearman"].append(spearman([infl[i] for i in idx], [severity[i] for i in idx]))

    out: Dict[str, Dict[str, float]] = {}
    for k in acc:
        lo, hi = _ci(acc[k], alpha)
        out[k] = {"point": point[k], "lo": lo, "hi": hi}

    wil = precision_recall_wilson(pred, label)
    out["precision"]["wilson_lo"], out["precision"]["wilson_hi"] = wil["precision"]
    out["recall"]["wilson_lo"], out["recall"]["wilson_hi"] = wil["recall"]
    return out


def format_ci(m: Dict[str, float], pct: bool = False) -> str:
    """Render a {point, lo, hi} bundle as 'point [lo, hi]' for tables/markdown."""
    scale = 100.0 if pct else 1.0
    suffix = "%" if pct else ""
    return f"{m['point'] * scale:.2f}{suffix} [{m['lo'] * scale:.2f}, {m['hi'] * scale:.2f}]"


# --------------------------------------------------------------------------------------
# Leave-one-out stability (jackknife over the n project rows)
# --------------------------------------------------------------------------------------

def leave_one_out(
    pred: Sequence[bool],
    label: Sequence[bool],
    infl: Sequence[float],
    severity: Sequence[float],
) -> Dict[str, Dict[str, float]]:
    """Recompute every headline metric with each project dropped in turn.

    At n=17 the worry is that one project carries the result; this shows the full range of
    each metric across the n leave-one-out folds. Returns, per metric,
    {point, min, max, worst_project} where worst_project is the dropped index whose removal
    moves the metric furthest from the full-sample point estimate.
    """
    n = len(pred)
    point = _prf(pred, label)
    point["spearman"] = spearman(infl, severity)

    folds: Dict[str, List[float]] = {k: [] for k in ("precision", "recall", "f1", "accuracy", "spearman")}
    for drop in range(n):
        keep = [i for i in range(n) if i != drop]
        bp = [pred[i] for i in keep]
        by = [label[i] for i in keep]
        m = _prf(bp, by)
        for k in ("precision", "recall", "f1", "accuracy"):
            folds[k].append(m[k])
        folds["spearman"].append(spearman([infl[i] for i in keep], [severity[i] for i in keep]))

    out: Dict[str, Dict[str, float]] = {}
    for k, vals in folds.items():
        worst_idx = max(range(n), key=lambda i: abs(vals[i] - point[k]))
        out[k] = {"point": point[k], "min": min(vals), "max": max(vals),
                  "worst_project": worst_idx, "worst_value": vals[worst_idx]}
    return out


# --------------------------------------------------------------------------------------
# Permutation test for the ranking correlation (Spearman)
# --------------------------------------------------------------------------------------

def permutation_test_spearman(
    infl: Sequence[float],
    severity: Sequence[float],
    B: int = 10_000,
    seed: int = 0,
) -> Dict[str, float]:
    """Two-sided permutation p-value for Spearman(credit_inflation, West severity).

    Shuffles the severity labels B times and counts how often |rho_perm| >= |rho_obs|. At
    n=17 the analytic t-approximation is unreliable, so we test the null 'the ranking is no
    better than chance' directly. Deterministic given seed. Uses the (B+1) small-sample
    correction so p is never exactly 0.
    """
    rho_obs = spearman(infl, severity)
    rng = random.Random(seed)
    perm = list(severity)
    count = 0
    for _ in range(B):
        rng.shuffle(perm)
        if abs(spearman(infl, perm)) >= abs(rho_obs) - 1e-12:
            count += 1
    p = (count + 1) / (B + 1)
    return {"rho": rho_obs, "p_value": p, "B": B, "count_ge": count}
