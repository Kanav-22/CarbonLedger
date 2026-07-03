# Carbon Ledger

**A physically-grounded, claim-versus-satellite verification layer for carbon credits.**

Carbon Ledger independently checks whether a carbon project's *official claims* match
*satellite reality*, and turns the verdict into a tradeable, auditable on-chain credit
whose entire life — claim → check → issue → trade → retire → monitor — is permanently
recorded and publicly auditable.

Two transformer-based models — a document model (**B**) that extracts the *claimed*
facts from the official Project Design Document, and a satellite-vision model (**A**)
that measures the *observed* forest over the authoritative boundary — feed a
**reconciliation layer** that emits an interpretable, field-by-field discrepancy report
(not a black-box fraud score). That report is anchored on-chain to **gate credit
issuance** — credits are minted only when reality permits and are automatically capped
to the satellite-supported level — with lifecycle tracking and reversal monitoring.

The core design rule: **the project developer never supplies the evidence used to judge
them.** The document is pulled from the official registry by project ID; the boundary
comes from the authoritative boundary database; the satellite data comes from a neutral
provider; and every verdict is bound on-chain to the exact model weights and exact
inputs that produced it, so it is reproducible and contestable.

Scoped to nature-based / forestry credits; assertive on directly-observable evidence
(does the claimed forest exist? does its area match? is it still standing?) and honest
that additionality rests on a contested counterfactual — flagged, never the sole basis
for rejection. Headline result: it automatically re-flags the over-credited REDD+
projects identified by West et al. (2023).

## Architecture

| Path | What |
|---|---|
| `contracts/` | Solidity: roles, project/evidence registries, ERC-1155 settlement spine, verification oracle (M-of-N trust bridge), issuance gate, monitoring/reversal |
| `ml/reconciliation/` | The core — claimed-vs-observed reconciliation, transparent grading, interpretable report |
| `ml/modality_a_vision/` | Satellite model — Earth Engine/Hansen + a Vision Transformer (DeiT) on Sentinel-2 tiles |
| `ml/modality_b_nlp/` | Document model — PDD extraction (Qwen2.5 via Ollama) |
| `ml/service/` | FastAPI verification service |
| `relayer/` | Trust-bridge relayer (listens on-chain → runs the service → submits the signed verdict) |
| `frontend/` | Role-based dApp (Developer, Regulator, Auditor, Buyer, Public) |
| `paper/` | IEEE research paper describing the system |

The pipeline runs **live by default** (Earth Engine for modality A, Ollama/Qwen2.5 for
modality B). Deterministic mock providers remain available as an offline/CI fallback by
passing `provider_a="mock"` / `provider_b="mock"`.

## Quickstart (local end-to-end)

```bash
npm install
pip install -r ml/requirements.txt

# 1. chain + deploy
npx hardhat node                       # terminal 1
npm run deploy:local                   # terminal 2 — prints contract addresses

# 2. verification service
uvicorn ml.service.api:app --port 8000 # terminal 3

# 3. relayer (copy relayer/.env.example -> relayer/.env, fill the deployed addresses)
cd relayer && npm install && npm start  # terminal 4

# 4. dApp
cd frontend && npm install && npm run dev
```

A developer registers a project by registry ID, anchors the authoritative evidence, and
requests verification; the relayer runs the two-transformer pipeline and submits the
verdict; the issuance gate caps or blocks credits by grade.

### Live models

- **Modality B** — `provider_b="ollama"`: local Qwen2.5 PDD extraction (`ollama pull qwen2.5:3b`).
- **Modality A** — `provider_a="gee"`: live Earth Engine (Hansen forest change). Auth:
  `earthengine authenticate`, then `earthengine set_project <id>` (or set `EE_PROJECT`).
- **Modality A (ViT)** — `provider_a="vit"`: a DeiT-tiny fine-tuned on EuroSAT (97.5% acc)
  run on real Sentinel-2 tiles for the observed forest area, with Hansen for temporal
  change. Train once: `python -m ml.modality_a_vision.train.eurosat_vit`.

Example (both models, no mocks): an intact Borneo forest vs a PDD claiming a 4%/yr
baseline threat → **Grade C (caution)** — the observable side matches (~5000 ha, forest
intact), but threat is overstated ~13× and credits ~36×. Because those are
additionality-dependent (contested counterfactual), they cap the grade at caution and
never force a rejection on their own; a directly-observable shortfall (e.g. claimed forest
not present) is what drives a hard D/Rejected. See `ml/evaluation/benchmark_west.py` for
the real 17-project benchmark against West et al. (2023).

## Tests

```bash
npx hardhat test           # on-chain layer + trust bridge
python -m pytest ml/tests  # reconciliation, pipeline, service, ingestion, benchmarks
```

## Paper

A full IEEE-format research paper describing the system, method, and evaluation is in
[`paper/`](paper/) (`paper/paper.tex`); build instructions are in `paper/README.md`.
