# West et al. (2023) REDD+ over-crediting benchmark

The headline evaluation re-flags the REDD+ projects that academic analysis found to be
over-credited, **automatically and reproducibly**, using the Carbon Ledger reconciliation pipeline.

## Ground truth (download separately — not redistributed here)

- **West, T.A.P. et al. (2023)** "Action needed to make carbon offsets from tropical forest
  conservation work for climate change mitigation." *Science*.
  - Replication data: **DataverseNL DOI [10.34894/IQC9LM](https://doi.org/10.34894/IQC9LM)** —
    project IDs, baseline vs observed deforestation, effect estimates (the over/under-crediting labels).
- **Project polygons:** *Nature Scientific Data* (2025) open DB of 575 carbon-project boundaries
  (https://www.nature.com/articles/s41597-025-04868-2).
- **PDDs:** Verra registry (https://registry.verra.org) per project ID.
- **Satellite:** Hansen Global Forest Change + Sentinel-2 via Google Earth Engine.

## How the benchmark consumes it

`ml/evaluation/benchmark.py` expects a JSON list of projects, each with:
- `registry_ref`, `claim` (modality-B fields), `observations` (modality-A staged metrics),
- `label_over_credited` (bool ground truth), `west_effect` (numeric severity for rank correlation).

Build that JSON by joining the DOI labels + polygons + PDD-extracted claims + GEE observations.
Until then, `sample_projects.json` here is a small **illustrative** set (synthetic numbers in the
shape of the real data) so the benchmark machinery is runnable and tested end to end.

## Two benchmarks

- `ml/evaluation/benchmark.py` — runs over a staged JSON (illustrative numbers). Fast, no services.
- `ml/evaluation/benchmark_live.py` — runs the **real pipeline** (live Earth Engine + Ollama) over
  authoritative project boundaries resolved from the registry, scored against
  `datasets/registry/labels.json`. This is the real-pipeline evaluation; currently 2 real-boundary
  projects (an over-credited and a conservative one), P/R/F1 = 1.0.

## Scaling to the full West et al. set (the remaining data step)

1. Download the DOI replication data → per-project over/under-crediting effect → `label_over_credited`.
2. Pull each project's boundary from the Nature Scientific Data DB (keyed by registry id).
3. Pull each project's PDD PDF from the Verra registry.
4. Add each as an entry in `datasets/registry/authoritative_projects.json` (+ a row in `labels.json`).
5. Run `python -m ml.evaluation.benchmark_live` → real precision/recall over the full set.

The harness already does steps 4→5; steps 1–3 are a one-time ingestion (external downloads).
