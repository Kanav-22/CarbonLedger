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
