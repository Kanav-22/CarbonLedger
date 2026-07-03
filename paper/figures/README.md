# Figure provenance

All figures are real artifacts of the Carbon Ledger system, not mock-ups (one
screenshot placeholder excepted, see below).

| File | What it is | How it was produced |
|---|---|---|
| `usecase.png` | UML use-case diagram | Authored in `docs/architecture/` (project source). |
| `activity.png` | UML activity diagram (verification → lifecycle) | Authored in `docs/architecture/`. |
| `eurosat_tiles.png` | Montage of real EuroSAT Sentinel-2 RGB tiles | First tile of 6 classes from `datasets/eurosat/.../2750/` via matplotlib/PIL. |
| `sentinel2_snapshot.png` | Live Sentinel-2 true-colour composite over VCS-844 (Kalimantan) with the project boundary in red | Earth Engine `COPERNICUS/S2_SR_HARMONIZED` median 2023–2024, polygon from `datasets/registry/authoritative_projects.json` (VCS-844), via `ml/modality_a_vision/infer/observe.py::snapshot_url` logic. |
| `west_pressure.png` | Buffer-counterfactual deforestation ratio for 34 REDD+ projects | Computed from the West et al. (2023) replication CSVs in `datasets/labels_west_et_al/raw/ext/.../Main datasets/` (652,300 polygon-year rows). |

The two generated figures were produced by the script in
`<scratchpad>/make_figs.py` (matplotlib + PIL); re-run it after changing the
underlying data to regenerate `eurosat_tiles.png` and `west_pressure.png`. The
Sentinel-2 snapshot requires an authenticated Earth Engine project
(`earthengine authenticate`).

## Capturing the dApp screenshot (Fig. "Public report view")

`Fig. ui` in `paper.tex` is currently a framed placeholder. To replace it with a
real screenshot:

1. Start the local stack (see repo `README.md`): `npx hardhat node`,
   `npm run deploy:local`, `uvicorn ml.service.api:app --port 8000`, then the relayer.
2. `cd frontend && npm install && npm run dev` and open the dApp.
3. Drive a verification for a seeded over-credited project, open the **Public** view,
   and screenshot the report card rendered by `frontend/src/components/ReportView.tsx`.
4. Save it as `figures/report_ui.png` and replace the `\fbox{...}` block in `paper.tex`
   with `\includegraphics[width=0.95\columnwidth]{report_ui.png}`.
