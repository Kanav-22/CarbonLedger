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

The pipeline runs fully offline with mock A/B providers (staged "satellite reality"). Swap
`provider_a="gee"` / `provider_b="ollama"` once Earth Engine auth and Ollama are configured.

## Status

Done & tested: on-chain layer (Phases 0–2), reconciliation core (Phase 5), trust bridge
(Phase 6, incl. mock A/B providers + FastAPI + relayer). Pending: real ML models (Phases 3–4),
dApp (Phase 7), West-et-al benchmark (Phase 8).
