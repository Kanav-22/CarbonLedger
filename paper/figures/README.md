# Figure provenance

All figures are artifacts of the CarbonLedger system or its evaluation, not stock
mock-ups.

| File | What it is | How it was produced |
|---|---|---|
| `usecase.png` | UML use-case diagram | Authored in `docs/architecture/` and exported for the paper. |
| `activity.png` | UML activity diagram for verification through lifecycle | Authored in `docs/architecture/` and exported for the paper. |
| `eurosat_tiles.png` | Montage of real EuroSAT Sentinel-2 RGB tiles | First tile of 6 classes from `datasets/eurosat/.../2750/` via matplotlib/PIL. |
| `sentinel2_snapshot.png` | Live Sentinel-2 true-colour composite over VCS-844 with project boundary in red | Earth Engine `COPERNICUS/S2_SR_HARMONIZED` median 2023-2024, polygon from `datasets/registry/authoritative_projects.json`, via `ml/modality_a_vision/infer/observe.py::snapshot_url` logic. |
| `gradcam_forest.png` | Grad-CAM saliency over a real EuroSAT forest tile for modality A | Produced by `ml/modality_a_vision/infer/gradcam.py`; hooks encoder layer -4, gradients the Forest logit, and renders the 14x14 patch map. |
| `threshold_sensitivity.png` | Precision/recall/F1 versus credit-inflation and area-concern thresholds | Produced by `python -m ml.evaluation.benchmark_west --sweep`. |
| `synth_vs_west.png` | Per-project synthetic-control avoided-deforestation versus West et al.'s published values | Produced by the West benchmark over the 17 labeled projects. |
| `west_pressure.png` | Buffer-counterfactual deforestation ratio for 34 REDD+ projects | Computed from West et al. (2023) replication CSVs in `datasets/labels_west_et_al/raw/ext/.../Main datasets/`. |
| `report_ui.png` | Public dApp report view | Captured from the running local dApp after seeding an on-chain report; `paper.tex` includes it with `\includegraphics`. |

The generated analytical figures should be regenerated only when the underlying
data or benchmark code changes. The Sentinel-2 snapshot requires an authenticated
Earth Engine project (`earthengine authenticate`).

## Capturing the dApp screenshot

`report_ui.png` is the report card rendered by `frontend/src/components/ReportView.tsx`
with the provenance panel expanded. To refresh it:

1. Start a local Hardhat node.
2. Run `npm run seed:local` to deploy and seed a clean project plus an over-credited
   project with finalized on-chain reports.
3. Start the frontend with `cd frontend && npm run dev`.
4. Open the Explorer at Project ID `2`, expand **Provenance & commitments**, and
   capture the report card.
5. Save the screenshot as `paper/figures/report_ui.png`.

The paper uses:

```tex
\includegraphics[width=0.95\columnwidth]{report_ui.png}
```
