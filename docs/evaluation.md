# Evaluation

Carbon Ledger is evaluated against over-crediting labels from the West et al. REDD+ study and against internal unit/integration tests for the reconciliation, oracle, and issuance pipeline.

## Headline Benchmark

Source: [`datasets/labels_west_et_al/benchmark_west_result.md`](../datasets/labels_west_et_al/benchmark_west_result.md)

![Benchmark metrics](assets/evaluation_metrics.svg)

| System variant | Precision | Recall | F1 | Accuracy | Spearman |
|---|---:|---:|---:|---:|---:|
| Full system: synthetic control + PDD baseline rates | 1.00 | 0.75 | 0.86 | 0.76 | 0.70 |
| Synthetic control, PDD baseline-rate signal off | 1.00 | 0.75 | 0.86 | - | 0.70 |
| Matched-control mean | 1.00 | 0.50 | 0.67 | - | 0.27 |
| No-ML regional-rate rule | 1.00 | 0.12 | 0.22 | - | - |

## Confusion Matrix

![Full-system confusion matrix](assets/confusion_matrix.svg)

| Outcome | Count | Interpretation |
|---|---:|---|
| True positives | 12 | Over-credited projects correctly flagged |
| False positives | 0 | No clean project was incorrectly flagged in this labeled set |
| False negatives | 4 | Less extreme over-crediting cases passed because direct evidence was weaker |
| True negatives | 1 | The one labeled OK project was passed |

## Credit Inflation Signal

![Credit inflation by project](assets/credit_inflation_by_project.svg)

The strongest signal is credit inflation: claimed credits divided by satellite-supported credits. Projects with near-zero supported credits are shown as `>=999x` and clipped in the chart so the rest of the distribution remains readable.

The benchmark contains 17 projects because that is the complete set for which West et al. publish per-project over-crediting labels. The larger archive is still useful for directly observable pressure and forest-change analysis, but not for labeled precision/recall.

## Statistical Reporting

The benchmark reports uncertainty instead of treating point estimates as final truth:

| Metric | Point estimate | 95% interval method |
|---|---:|---|
| Precision | 1.00 | Wilson interval |
| Recall | 0.75 | Wilson interval |
| F1 | 0.86 | Bootstrap |
| Accuracy | 0.76 | Bootstrap |
| Spearman | 0.70 | Bootstrap |

The precision interval is intentionally conservative because the sample has only one true negative. The result is best read as "no false positives observed in this labeled set," not as proof that false positives cannot occur.

## Benchmark Flow

```mermaid
flowchart LR
  West["West et al. labels"] --> Cases["17 labeled REDD+ projects"]
  PDD["Extracted PDD claims"] --> Pipeline
  Forest["Observed forest / deforestation"] --> Pipeline
  Synth["Synthetic-control counterfactual"] --> Pipeline
  Pipeline["Carbon Ledger reconciliation"] --> Grades["Grades + over-crediting flags"]
  Grades --> Metrics["Precision, recall, F1, accuracy, Spearman"]
  Grades --> Sweep["Threshold sensitivity"]
  Metrics --> Report["benchmark_west_result.md"]
  Sweep --> Figure["threshold_sensitivity.png"]
```

## Figures

| Figure | Meaning |
|---|---|
| [`evaluation_metrics.svg`](assets/evaluation_metrics.svg) | Precision, recall, and F1 comparison across system variants |
| [`confusion_matrix.svg`](assets/confusion_matrix.svg) | Full-system TP/FP/FN/TN counts |
| [`credit_inflation_by_project.svg`](assets/credit_inflation_by_project.svg) | Per-project credit-inflation signal for benchmark projects |
| [`threshold_sensitivity.png`](../paper/figures/threshold_sensitivity.png) | F1 behavior across credit-inflation and area thresholds |
| [`synth_vs_west.png`](../paper/figures/synth_vs_west.png) | Synthetic-control comparison against West labels |
| [`west_pressure.png`](../paper/figures/west_pressure.png) | Buffer-counterfactual deforestation ratio across REDD+ projects |
| [`sentinel2_snapshot.png`](../paper/figures/sentinel2_snapshot.png) | Live Sentinel-2 project snapshot used as visual evidence |
| [`gradcam_forest.png`](../paper/figures/gradcam_forest.png) | Vision-model attribution over forest imagery |

## Reproduce

```bash
python -m ml.evaluation.benchmark_west
python -m ml.evaluation.benchmark_west --sweep
python -m pytest ml/tests
```

Some live-data tests require Earth Engine credentials or local Ollama. Mock-provider tests are deterministic and suitable for local development and CI.

## Reading The Result

The system catches most of the severely over-credited projects while avoiding false positives in the labeled set. The false negatives are the less extreme cases where West et al. found some real avoided deforestation. That is a deliberate policy posture: the prototype is designed to be assertive on observable shortfalls and cautious on additionality-dependent counterfactuals.
