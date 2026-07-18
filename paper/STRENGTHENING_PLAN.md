# CarbonLedger — Strengthening Plan (journal-grade, same design)

**Decision (2026-07-02):** keep the current thesis, contracts, and two modalities.
Do **not** pivot to a new core. Instead, harden the existing system into a defensible
journal submission and add novelty *additively* — as a new layer on top of the
reconciliation core, not a replacement for it.

This document is the review-before-code plan: what to change, why, where in the code it
lands, and how each change answers a specific reviewer attack. Nothing here throws away
existing work; every item either (a) makes a claim more defensible, or (b) uses a value
you already compute but currently discard.

---

## 0. The four attacks a journal reviewer will make, and our answer

| # | Attack on the current draft | Answer in this plan |
|---|---|---|
| A1 | **Circularity.** Observed inputs, counterfactual, and labels all come from West's own archive/method — the benchmark largely re-derives West. | §3 Independent-observation cross-check: recompute the *observable* axis from **our own** GEE/Hansen pull over the 17 polygons and show agreement, so the result no longer depends solely on West's replication rows. |
| A2 | **n=17, no error bars.** P=1.00/R=0.75 on 17 points with tuned thresholds is a point estimate that could be noise. | §2 Statistical rigor: bootstrap CIs on every headline metric, leave-one-out stability, permutation test for the ranking, threshold-sensitivity surface. |
| A3 | **Tuned magic constants.** `Thresholds` (0.20/0.50/0.30/…, 3.0×, 1.5×) look hand-fit to 17 points. | §2.3 Sensitivity + §4 the additive **uncertainty band**: grades become robust to a range of thresholds, and the report carries a confidence interval so a single cutpoint is no longer load-bearing. |
| A4 | **ML is decorative / blockchain is textbook.** DeiT + Qwen contribute little to the numeric result; the chain is standard. | §4 novelty (uncertainty-aware reconciliation makes the modalities *measurably* contribute via σ-ablation) + §6 reposition the chain as enforcement of an interval, and scope its novelty claim honestly. |

---

## 1. Scope & invariants (what does NOT change)

- The reconciliation framing ("claim vs satellite, field-by-field, interpretable, not a
  fraud score") stays — it is the contribution.
- `ClaimedFields` / `ObservedMetrics` / `FieldDiscrepancy` / `DiscrepancyReport` schemas
  stay; we **extend** them with optional fields (backward compatible).
- Grades A–D/Rejected stay; the "assertive on observable, caution on additionality"
  policy stays.
- Contracts stay; we add fields to the packed tuple, we do not restructure the oracle.
- The West-17 benchmark stays as the headline; we surround it with rigor rather than
  replace it.

---

## 2. Statistical rigor for the West-17 benchmark  (answers A2, A3)

**File:** extend `ml/evaluation/benchmark_west.py`; new helpers in a small
`ml/evaluation/stats.py`.

### 2.1 Bootstrap confidence intervals
Resample the 17 projects with replacement (B = 10,000). For each resample recompute
precision, recall, F1, accuracy, and Spearman. Report **percentile 95% CIs** alongside
every point estimate. This is the single most important addition — it converts
"P=1.00" into "P=1.00 [0.78, 1.00]", which is honest and reviewer-proof.

- Add `bootstrap_metrics(rows, B=10000, seed=0) -> Dict[str, (lo, hi)]`.
- Fixed seed (pass via arg — remember `Math.random`/`Date.now` are unavailable in
  workflow scripts, but this is plain Python, so `random.Random(seed)` is fine).

### 2.2 Leave-one-out stability
Drop each project in turn, recompute metrics. Report the range. Shows no single project
carries the result (a real risk at n=17).

### 2.3 Threshold-sensitivity surface
Sweep the two decision knobs that actually move the confusion matrix
(`area_reject`, `inflation_concern`, and the `PREDICT_THRESHOLD` grade cut) over a grid;
plot P/R/F1 as a function of the cut. The claim to make in the paper: *the perfect
precision is stable across a broad band of thresholds, not a knife-edge.* If it is
**not** stable, we learn that now, privately, instead of from a reviewer.

- New figure `paper/figures/threshold_sensitivity.png`.

### 2.4 Ranking significance
The Spearman 0.70 between credit-inflation and West severity needs a p-value at n=17.
Add a **permutation test** (shuffle severity labels, B=10,000, two-sided). Report
`ρ=0.70, p=…`. Cheap, and closes an obvious hole.

**Deliverable:** `benchmark_west.py --stats` prints a rigor block; results written to
`datasets/labels_west_et_al/benchmark_west_result.md` (extend the existing file).

---

## 3. Break the circularity: independent-observation cross-check  (answers A1)

This is the highest-value scientific addition, and it is fully compatible with keeping
the design.

**Problem today:** `_archive_observed` / `_synth_observed` read forest, deforestation,
and area from *West's replication CSVs*. So the "observed" side is West's, not ours.

**Fix:** for the same 17 polygons, compute `ObservedMetrics` from **our own live
Modality-A pull** (`_observe_gee` in `ml/modality_a_vision/infer/observe.py`, Hansen
2024 + a buffer reference rate) and run the identical reconciliation. Then:

1. **Agreement analysis** — scatter our forest-loss / area vs West's archive rows;
   report correlation and mean absolute deviation. If they agree, the benchmark result
   is shown to *not* depend on West's private data pipeline — a strong rebuttal to A1.
2. **Provenance separation** in the paper: state explicitly which inputs are ours
   (Hansen pull, boundary geometry) vs West's (synthetic-control counterfactual, labels).
   The counterfactual and labels remaining West's is *fine and correct* — that is the
   ground truth. The observable axis being independently reproduced is the point.

**File:** new mode in `benchmark_west.py`, e.g. `--observed-source={archive,gee}`;
reuse `_observe_gee`. Cache the GEE pulls to `cache/` (already exists) so the benchmark
stays reproducible offline after one live run.

**Honesty guard:** the polygons themselves still come from West's archive KMLs. Say so.
The claim is "independent *observation* over the same boundaries," not "independent
boundaries."

---

## 4. Additive novelty: uncertainty-aware reconciliation  (answers A3, A4)  — ✅ DONE (2026-07-18)

**Implemented.** `ml/reconciliation/uncertainty.py` (stdlib-only seeded 10k-draw Monte Carlo)
propagates the three sources below into 95% intervals on area delta / credit inflation /
avoided delta; `build_report(..., uncertainty=True)` attaches them additively (grade still on
the mean). Schemas extended (`ObservedMetrics.forest_obs_sigma_frac` +
`counterfactual_rate_sigma`; `FieldDiscrepancy.delta_lo/hi`; report-level lo/hi). Markdown gains
a "95% range" column. `benchmark_west --uncertainty` prints per-project intervals + a
sigma-ablation: **biomass band 71% / counterfactual sigma 26% / cloud sigma ~0%** of interval
width. Intervals ride in the report dict, so they are anchored on-chain via `reportHash`.
Paper §Uncertainty propagation + contribution bullet updated; builds clean (12pp, 0 undefined).
Tests: `test_reconciliation.py` (intervals bracket point, sigma-ablation, determinism). Headline
P/R/F1/Spearman verified unchanged. Deferred (scoped follow-up): dedicated int256 interval
fields in the on-chain struct for interval *enforcement* (today the interval is anchored, not
enforced) — touches the digest + relayer + 12 files, left out to keep the green contract suite
stable.

This is the journal-level novelty that *does not* pivot the design. It upgrades the
reconciliation layer from point estimates to interval estimates, using three uncertainty
sources **you already compute and currently discard**:

| Unused value today | Location | Becomes |
|---|---|---|
| `FieldDiscrepancy.confidence` (only cloud-based, unused downstream) | `reconcile.py` | area-observation σ |
| `biomass_tco2_low` / `_high` (only `_high` is used, line 138) | `reconcile.py:138` | emission-factor σ |
| `SynthResult.pre_rmse` (computed, never returned upstream) | `synth_control.py:146` | counterfactual-rate σ |

### 4.1 What changes
- `reconcile.py`: each headline scalar (area delta, credit inflation, avoided delta)
  gains a `(value, lo, hi)` via a light Monte-Carlo (10k draws; milliseconds) that
  perturbs forest area by the cloud/observation σ, the emission factor across the
  biomass band, and the counterfactual rate by `pre_rmse`. **Additive:** the existing
  point `delta` stays as the mean; we add `delta_lo`, `delta_hi` (optional fields).
- `report.py` / markdown: the report table gains a "range" column. The regulator-facing
  story becomes "credits inflated ~8.8× (5.1–14.2×)" — visibly more credible.
- Grade: unchanged rule, but computed on the **mean**; the interval is reported so the
  single threshold is no longer the whole story (softens A3 without new math risk).

### 4.2 Why this is novel *and* safe
- Novel: no prior carbon-verification system propagates measurement + extraction +
  counterfactual uncertainty end-to-end into the reported over-crediting quantities.
  It's a real methodological contribution and it is *entirely additive*.
- Safe: it cannot lower your current metrics — grades still use the mean. Worst case the
  intervals are wide and you report them honestly. There is no distribution-free
  guarantee to prove (that was the risky Pillar-1 path you declined); this is
  straightforward uncertainty propagation, which reviewers respect and which is hard to
  attack.
- Makes the ML measurable (A4): ablate each σ to 0 and show how the interval width
  responds — now the vision model and the extractor have a *quantified* role
  ("removing the biomass band narrows the credit-inflation CI by X%").

### 4.3 On-chain (optional, low effort)
Add `creditInflationLo`/`creditInflationHi` (bps) to `pack_for_chain` and the
`DiscrepancyReport` tuple. Reposition the chain honestly (see §6): it records and
enforces an **interval-annotated** verdict, which is a modest but real upgrade over a
point scalar. Do not over-claim a theorem here.

---

## 5. Broaden the evaluation without new labels  (answers A2)

- **Directly-observable axis on all 35 archive projects** (you already have
  `west_pressure.png`): make it a first-class results subsection with the buffer-ratio
  pressure metric, so the paper has a 35-project result *and* a 17-project labelled
  result. n effectively doubles for the observable claim.
- **Berkeley VROD cross-check** (`issued_credits_vrod.csv`, already in repo): use it as
  an independent source of issued volumes for the projects where the join is clean
  (`match_ok`), and report agreement with West's Table S4 numbers. Strengthens the
  "claimed" side's provenance.
- **Case studies** (Alto Mayo, Madre de Dios, Kariba-style): keep/expand 2–3 narrative
  walk-throughs — reviewers in this space like a concrete "here's the report it
  produced" story.

---

## 6. Reposition, don't overclaim (answers A4)

- **Blockchain:** frame it precisely as an *enforcement + provenance* mechanism, not a
  research contribution. One honest paragraph: "the ledger is not novel cryptography; its
  role is to make the reconciliation verdict binding, neutral (M-of-N), and
  tamper-evident. We claim the reconciliation method as the contribution and the ledger
  as the deployment substrate." This pre-empts the "textbook chain" reviewer by agreeing
  with them first.
- **Modalities:** state the division of labour honestly (already done in Discussion:
  Hansen carries the temporal signal). With §4.2's σ-ablation, add the *quantified*
  contribution so "decorative" is no longer fair.
- **Title:** keep the current softened title; optionally add "Uncertainty-Aware" to
  signal §4: *"CarbonLedger: An Uncertainty-Aware, Claim-versus-Satellite Reconciliation
  Layer for Verifiable On-Chain Carbon Credits."*

---

## 7. Paper change-map (section by section)

- **Abstract:** add CIs to the headline numbers; add one clause on uncertainty-aware
  reconciliation and the independent-observation cross-check.
- **§ Reconciliation Layer:** new subsection "Uncertainty propagation" (§4).
- **§ Evaluation:**
  - add "Statistical rigor" paragraph (bootstrap CIs, LOO, permutation p, sensitivity);
  - add "Independent observation" subsection (§3) with the agreement scatter;
  - promote the 35-project observable axis to its own subsection;
  - add the σ-ablation table.
- **§ Discussion:** fold in the honest blockchain repositioning (§6).
- **§ Future Work:** the risky guarantee (conformal / anytime-valid) becomes a
  *forward-looking* item — you get to name it as the next step without having to prove it
  now. This is a nice way to bank the ambitious idea as future work.
- **New figures:** `threshold_sensitivity.png`, `independent_obs_agreement.png`,
  `sigma_ablation.png` (or table).

---

## 8. Work plan & risk

**Order (each independently shippable):**
1. §2 statistical rigor — ~1 day, pure Python, zero risk, biggest credibility gain per hour.
2. §3 independent-observation cross-check — ~1–2 days (one live GEE run + cache), highest
   scientific value, moderate risk (GEE quotas / polygon quirks — cache results).
3. §4 uncertainty propagation — ~2–3 days, additive, the novelty; risk is only "intervals
   come out wide," which is still a reportable result.
4. §5 broadened eval + §6 repositioning — ~1 day, mostly writing.

**Total:** roughly a week of focused work, no thesis pivot, no throwaway.

**Risk register:**
- GEE numbers may diverge from West's archive → that is itself a *finding* to report
  (discuss why: different forest definitions, canopy thresholds). Do not hide it.
- Bootstrap CIs on P=1.00 will have a lower bound well below 1.0 at n=17 → expected and
  honest; frame as "precision high with the expected small-sample uncertainty."
- σ-ablation might show a modality contributes little → report it; honesty about the
  vision model's supporting role is already your stance.

---

## 9. What we explicitly are NOT doing (declined this round)

- No conformal / distribution-free issuance guarantee (Pillar 1).
- No anytime-valid sequential permanence monitoring (Pillar 2).
- No replacement of the grade thresholds with a learned or guaranteed rule.

These are recorded in **Future Work** as the ambitious next step, so the idea is banked
without taking on its proof burden now.
