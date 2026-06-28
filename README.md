# Carbon Ledger

A physically-grounded carbon-credit claim-verification dApp. Two transformers — a document-NLP
extractor (**B**, the *claimed* facts from a Project Design Document) and a satellite-vision model
(**A**, the *observed* reality) — feed a **reconciliation layer** that emits an interpretable,
field-by-field discrepancy report. That report is anchored on-chain to **gate credit issuance**,
with lifecycle tracking (issue/transfer/retire) and reversal monitoring.

The contribution is the reconciliation layer + interpretable on-chain report (not a black-box
fraud score). Scoped to nature-based/forestry credits; strong on over-crediting and reversal,
honest that additionality is a flagged assumption. Headline result: auto-re-flag the REDD+
projects West et al. 2023 found over-credited.

## Layout

| Path | What |
|---|---|
| `contracts/` | Solidity: roles, registries, settlement-spine ERC-1155, verification oracle (trust bridge), issuance gate, monitoring |
| `ml/reconciliation/` | The novelty — claimed-vs-observed reconciliation, transparent grading, report |
| `ml/modality_a_vision/`, `ml/modality_b_nlp/` | Satellite + document models (mock providers now; GEE/Prithvi + Ollama/Qwen later) |
| `ml/service/` | FastAPI verification service |
| `relayer/` | Trust-bridge relayer (listens → runs service → submits signed verdict) |
| `frontend/` | Role-based dApp (Phase 7, pending) |

## Test

```bash
npm install
npx hardhat test           # 10 on-chain + bridge tests
python -m pytest ml/tests  # 7 reconciliation + pipeline tests
```

## Run the local end-to-end demo

1. Start a chain and deploy:
   ```bash
   npx hardhat node                     # terminal 1
   npm run deploy:local                 # terminal 2 — prints addresses
   ```
2. Start the ML service:
   ```bash
   pip install fastapi uvicorn          # one-time
   uvicorn ml.service.api:app --port 8000   # terminal 3
   ```
3. Start the relayer (copy `relayer/.env.example` → `relayer/.env`, fill the deployed addresses):
   ```bash
   cd relayer && npm install && npm start    # terminal 4
   ```
4. A project developer registers a project, anchors evidence, and calls `requestVerification`;
   the relayer runs the pipeline and submits the verdict; the gate caps/blocks issuance by grade.

The pipeline runs offline with mock A/B providers, or with the **real models**:
- `provider_b="ollama"` — local Qwen2.5 PDD extraction (`ollama pull qwen2.5:3b`).
- `provider_a="gee"` — live Earth Engine (Hansen forest-change). Auth: `earthengine authenticate`
  then `earthengine set_project <id>` (or set `EE_PROJECT`).
- `provider_a="vit"` — a Vision Transformer (DeiT-tiny fine-tuned on EuroSAT, 97% acc) run on real
  Sentinel-2 tiles for the observed forest area, with Hansen for temporal change. Train it once:
  `python -m ml.modality_a_vision.train.eurosat_vit`.

Real end-to-end example (both models, no mocks) over an intact Borneo forest vs a PDD claiming a
4%/yr baseline threat → **Grade Rejected**: area matches (~5000 ha) but threat overstated ~13× and
credits inflated ~23× — the real West et al. over-crediting pattern.

## Status

Done & tested (20 tests): on-chain layer (0–2), reconciliation core (5), trust bridge (6),
role-based dApp (7), eval benchmark (8). **Real ML live**: modality B (Ollama/Qwen2.5) and
modality A (Earth Engine/Hansen). Optional later: Prithvi deep-model upgrade (Colab); scale the
West-et-al benchmark + PDD gold set with real downloaded data.
