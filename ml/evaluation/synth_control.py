"""Per-project synthetic control over the West et al. (2023) replication archive.

This is the rigorous counterfactual the reconciliation layer needs to reason about
additionality: instead of a naive matched-control *mean* deforestation rate (which
over-estimates avoided deforestation for intact-forest projects), we build, for each
project, a donor-weighted synthetic control whose pre-treatment deforestation trajectory
matches the project, then read avoided deforestation off the post-treatment gap.

Method (Abadie-style, simplified):
  1. donor pool = the project's matched control polygons (REDD==0) in its country file;
  2. screen to the K donors closest to the project on pre-treatment annual `def` + buffer
     deforestation risk (avoids over-fitting a 900-donor pool);
  3. solve convex weights w >= 0, sum(w)=1 minimising pre-treatment outcome MSE (SLSQP);
  4. counterfactual_t = sum_i w_i * donor_def_{i,t};  avoided_ha = sum_post(cf - project).

Stdlib + numpy + scipy only.
"""

from __future__ import annotations

import csv
import glob
import os
from dataclasses import dataclass
from typing import Dict, List, Optional

import numpy as np
from scipy.optimize import minimize

_HERE = os.path.dirname(__file__)
_ROOT = os.path.abspath(os.path.join(_HERE, "..", ".."))
ARCHIVE = os.path.join(
    _ROOT, "datasets", "labels_west_et_al", "raw", "ext",
    "West et al. (2023) data", "main", "Main datasets",
)

DEFAULT_K = 25          # donors kept after screening
DEFAULT_START = 2010    # fallback treatment year when the PDD start year is unknown


@dataclass
class SynthResult:
    country: str
    west_id: str
    start_year: int
    n_donors: int
    pre_rmse: float
    project_def_post: float        # observed project deforestation, post-treatment (ha)
    counterfactual_def_post: float  # synthetic-control deforestation, post-treatment (ha)
    avoided_ha: float               # max(0, cf - project)
    counterfactual_rate: float      # cf_def_post / forest_baseline / years  (frac/yr)
    project_area_ha: float
    forest_baseline_ha: float
    years_post: int
    # Optional inference (populated only when synth_control(..., inference=True)):
    placebo_pvalue: Optional[float] = None   # Abadie placebo rank test on the RMSE ratio
    avoided_ci_low: Optional[float] = None   # 95% donor-bootstrap interval on avoided_ha
    avoided_ci_high: Optional[float] = None


def _solve_weights(Y0_pre: np.ndarray, p_pre: np.ndarray) -> np.ndarray:
    """Convex donor weights (w>=0, sum=1) minimising pre-treatment outcome MSE (SLSQP)."""
    n = Y0_pre.shape[1]
    if n == 0:
        return np.zeros(0)

    def loss(w):
        r = Y0_pre @ w - p_pre
        return float(r @ r)

    w0 = np.full(n, 1.0 / n)
    cons = [{"type": "eq", "fun": lambda w: w.sum() - 1.0}]
    bnds = [(0.0, 1.0)] * n
    res = minimize(loss, w0, method="SLSQP", bounds=bnds, constraints=cons,
                   options={"maxiter": 500, "ftol": 1e-10})
    w = np.clip(res.x, 0, None)
    return w / w.sum() if w.sum() > 0 else np.full(n, 1.0 / n)


def _rmse_ratio(pre_gap: np.ndarray, post_gap: np.ndarray) -> float:
    """Post/pre RMSE ratio (Abadie placebo statistic): a large treatment effect => large ratio."""
    pre = float(np.sqrt(np.mean(pre_gap ** 2))) if pre_gap.size else 0.0
    post = float(np.sqrt(np.mean(post_gap ** 2))) if post_gap.size else 0.0
    return post / pre if pre > 1e-9 else 0.0


def _country_file(country: str) -> str:
    c = country.lower()
    for fp in glob.glob(os.path.join(ARCHIVE, "*.csv")):
        if os.path.basename(fp).lower().startswith(c):
            return fp
    raise FileNotFoundError(f"no archive csv for {country}")


def _load(country: str, archive_id: str):
    """Return (years sorted, project def-by-year, {donor_id: def-by-year}, area, tree_frac,
    project buffer-risk series)."""
    fp = _country_file(country)
    proj: Dict[int, float] = {}
    proj_buf: Dict[int, float] = {}
    donors: Dict[str, Dict[int, float]] = {}
    donor_buf: Dict[str, Dict[int, float]] = {}
    area = 0.0
    poly_ha = 0.0
    tree_vals: List[float] = []
    with open(fp, newline="", encoding="utf-8", errors="ignore") as f:
        for r in csv.DictReader(f):
            if r.get("ID", "").strip() != archive_id:
                continue
            try:
                yr = int(float(r["year"]))
                d = float(r.get("def") or 0.0)
                buf = float(r.get("buf10k_def") or 0.0)
            except (ValueError, KeyError):
                continue
            if r.get("REDD") == "1":
                proj[yr] = proj.get(yr, 0.0) + d
                proj_buf[yr] = buf
                area = max(area, float(r.get("KML_ha") or 0.0))
                poly_ha = max(poly_ha, float(r.get("polygon_ha") or 0.0))
                if r.get("tree"):
                    tree_vals.append(float(r["tree"]))
            else:
                pid = r.get("polygon_ID")
                if not pid:
                    continue
                donors.setdefault(pid, {})[yr] = d
                donor_buf.setdefault(pid, {})[yr] = buf
    area = area if area > 0 else poly_ha
    tree_frac = (sum(tree_vals) / len(tree_vals)) if tree_vals else 0.95
    return (sorted(proj), proj, proj_buf, donors, donor_buf, area, tree_frac)


def synth_control(country: str, west_id: str, start_year: Optional[int],
                  archive_id: Optional[str] = None, k: int = DEFAULT_K,
                  inference: bool = False, B: int = 300, seed: int = 0) -> SynthResult:
    archive_id = archive_id or west_id
    years, proj, proj_buf, donors, donor_buf, area, tree_frac = _load(country, archive_id)
    if not years:
        raise ValueError(f"no project rows for {country}-{west_id} (archive {archive_id})")
    start = start_year if start_year and start_year > 2000 else DEFAULT_START
    start = min(max(start, years[0] + 1), years[-1] - 1)  # keep >=1 pre and post year
    pre = [y for y in years if y <= start]
    post = [y for y in years if y > start]

    p_pre = np.array([proj.get(y, 0.0) for y in pre])
    p_post = np.array([proj.get(y, 0.0) for y in post])

    # --- donor screening: closest on pre-treatment def trajectory + buffer risk ---
    don_ids = [d for d in donors if any(donors[d].get(y) is not None for y in pre)]
    pbuf_pre = np.array([proj_buf.get(y, 0.0) for y in pre])
    feats = []
    for d in don_ids:
        v = np.array([donors[d].get(y, 0.0) for y in pre])
        b = np.array([donor_buf.get(d, {}).get(y, 0.0) for y in pre])
        dist = np.linalg.norm(v - p_pre) + 0.5 * np.linalg.norm(b - pbuf_pre)
        feats.append((dist, d))
    feats.sort()
    keep = [d for _, d in feats[:max(k, 2)]]

    Y0_pre = np.array([[donors[d].get(y, 0.0) for d in keep] for y in pre])   # (npre, K)
    Y0_post = np.array([[donors[d].get(y, 0.0) for d in keep] for y in post])  # (npost, K)
    n = len(keep)

    w = _solve_weights(Y0_pre, p_pre)

    pre_rmse = float(np.sqrt(np.mean((Y0_pre @ w - p_pre) ** 2)))
    cf_post = float((Y0_post @ w).sum())
    proj_post = float(p_post.sum())
    avoided = max(0.0, cf_post - proj_post)
    forest_baseline = area * tree_frac
    years_post = max(len(post), 1)
    cf_rate = cf_post / max(forest_baseline, 1e-9) / years_post

    result = SynthResult(
        country=country, west_id=west_id, start_year=start, n_donors=n,
        pre_rmse=pre_rmse, project_def_post=proj_post, counterfactual_def_post=cf_post,
        avoided_ha=avoided, counterfactual_rate=cf_rate, project_area_ha=area,
        forest_baseline_ha=forest_baseline, years_post=years_post,
    )

    if inference and n >= 3:
        result.placebo_pvalue = _placebo_pvalue(Y0_pre, Y0_post, p_pre, p_post, keep)
        lo, hi = _avoided_bootstrap_ci(Y0_pre, Y0_post, p_pre, proj_post, B=B, seed=seed)
        result.avoided_ci_low, result.avoided_ci_high = lo, hi

    return result


def _placebo_pvalue(Y0_pre: np.ndarray, Y0_post: np.ndarray,
                    p_pre: np.ndarray, p_post: np.ndarray, keep: List[str]) -> float:
    """Abadie placebo test: treat each donor as if it were the project, fit a synthetic
    control from the *other* donors, and rank the real project's post/pre RMSE ratio against
    the placebo distribution. p = (1 + #placebos with ratio >= project) / (1 + n_placebos).
    A small p means the project's post-treatment divergence is unusual vs. control units."""
    proj_ratio = _rmse_ratio(Y0_pre @ _solve_weights(Y0_pre, p_pre) - p_pre,
                             Y0_post @ _solve_weights(Y0_pre, p_pre) - p_post)
    n = Y0_pre.shape[1]
    ge = 0
    total = 0
    for j in range(n):
        idx = [c for c in range(n) if c != j]
        Xpre, Xpost = Y0_pre[:, idx], Y0_post[:, idx]
        d_pre, d_post = Y0_pre[:, j], Y0_post[:, j]
        wj = _solve_weights(Xpre, d_pre)
        ratio = _rmse_ratio(Xpre @ wj - d_pre, Xpost @ wj - d_post)
        total += 1
        if ratio >= proj_ratio:
            ge += 1
    return (1 + ge) / (1 + total) if total else 1.0


def _avoided_bootstrap_ci(Y0_pre: np.ndarray, Y0_post: np.ndarray, p_pre: np.ndarray,
                          proj_post: float, B: int = 300, seed: int = 0,
                          alpha: float = 0.05) -> tuple:
    """Percentile CI on avoided deforestation by resampling the donor pool (with replacement)
    and refitting the synthetic control each time."""
    n = Y0_pre.shape[1]
    rng = np.random.default_rng(seed)
    vals: List[float] = []
    for _ in range(B):
        cols = rng.integers(0, n, size=n)
        Xpre, Xpost = Y0_pre[:, cols], Y0_post[:, cols]
        wj = _solve_weights(Xpre, p_pre)
        cf = float((Xpost @ wj).sum())
        vals.append(max(0.0, cf - proj_post))
    vals.sort()

    def pct(q: float) -> float:
        if not vals:
            return 0.0
        pos = q * (len(vals) - 1)
        lo_i, hi_i = int(np.floor(pos)), int(np.ceil(pos))
        if lo_i == hi_i:
            return vals[lo_i]
        return vals[lo_i] * (hi_i - pos) + vals[hi_i] * (pos - lo_i)

    return (pct(alpha / 2), pct(1 - alpha / 2))
