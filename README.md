# Carbon Ledger

**A physically grounded verification layer for nature-based carbon credits.**

Carbon Ledger checks whether a project's official carbon-credit claims match independent satellite evidence, records the result on-chain, and gates credit issuance through transparent, field-level discrepancy reports instead of opaque trust scores.

The design rule is simple: **the project developer never supplies the evidence used to judge the project.** The service resolves the official project document, authoritative boundary, satellite observations, model commitment, and input hashes, then the on-chain layer turns that evidence into auditable issuance, transfer, retirement, and monitoring records.

[![Solidity](https://img.shields.io/badge/Solidity-0.8.24-363636?logo=solidity)](contracts/)
[![Hardhat](https://img.shields.io/badge/Hardhat-tested-f7df1e)](test/integration/)
[![React](https://img.shields.io/badge/React-Vite-61dafb?logo=react)](frontend/)
[![Python](https://img.shields.io/badge/Python-ML%20pipeline-3776ab?logo=python)](ml/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

---

## Why It Matters

Many carbon-credit workflows still rely on claims, paid validation, and registry metadata that are hard for buyers or the public to challenge. Carbon Ledger replaces that trust bottleneck with a reproducible pipeline:

1. Resolve the official Project Design Document and authoritative project boundary.
2. Extract claimed facts with a document model.
3. Measure observed forest state with satellite imagery and a vision model.
4. Reconcile claimed versus observed values field by field.
5. Anchor the report, model hash, and input hash on-chain.
6. Mint only the amount allowed by the verification grade and satellite-supported cap.

The system is intentionally scoped to directly observable nature-based evidence: forest presence, area, change, and credit-inflation signals. Additionality remains a contested counterfactual, so the system flags it, bounds it, and avoids pretending it is certain.

## At A Glance

| Layer | What it does | Main paths |
|---|---|---|
| Smart contracts | Roles, project/evidence registries, M-of-N oracle attestations, ERC-1155 credits, issuance gate, monitoring | [`contracts/`](contracts/) |
| ML verification service | PDD ingestion, claim extraction, satellite observation, reconciliation, report packing | [`ml/`](ml/) |
| Relayer | Listens for verification requests, recomputes input hashes, calls the service, submits attestations | [`relayer/`](relayer/) |
| dApp | Role-based app for developers, regulators, auditors, buyers, and the public explorer | [`frontend/`](frontend/) |
| Evaluation | West et al. REDD+ benchmark, statistical intervals, threshold sensitivity, figures | [`datasets/labels_west_et_al/`](datasets/labels_west_et_al/), [`paper/figures/`](paper/figures/) |
| Paper | IEEE-style research write-up and figure provenance | [`paper/`](paper/) |

## The dApp, Running

These are captured from a live local stack — Hardhat node, deployed contracts, the FastAPI
verification service, the relayer, and the Vite dApp. The values on screen were read back
out of contract storage, not mocked up.

| A project whose claims hold up | A project caught over-crediting |
|---|---|
| ![Explorer, Grade A](docs/screenshots/01-explorer-verified-project.png) | ![Explorer, Rejected](docs/screenshots/02-explorer-rejected-overcredited.png) |
| Grade **A** — claimed area matches observed forest, credits within 1.05× of satellite support. | Grade **Rejected** — claimed area off by **54%** (directly observed), credits **999×** the supported level. |

The **Basis** column is the honesty mechanism: rows marked *directly observed* come from
satellite measurement, rows marked *additionality assumption* depend on a contested
counterfactual and are never allowed to force a rejection on their own.

| Regulator | Developer | Auditor |
|---|---|---|
| ![Regulator](docs/screenshots/03-regulator-console.png) | ![Developer](docs/screenshots/04-developer-submit-and-verify.png) | ![Auditor](docs/screenshots/06-auditor-cosign.png) |
| Onboards roles, sets grade policy, previews and triggers capped issuance. | Submits a **registry ID only** — never their own evidence. | Co-signs grade **C** borderline cases; cannot override D/Rejected. |

**Full role-by-role walkthrough, with the numbers and the reasoning behind each verdict:
[`docs/walkthrough.md`](docs/walkthrough.md).**

## System Figures

| Satellite reality | Vision model evidence | Benchmark pressure |
|---|---|---|
| ![Sentinel-2 project snapshot](paper/figures/sentinel2_snapshot.png) | ![EuroSAT Sentinel-2 tiles](paper/figures/eurosat_tiles.png) | ![West benchmark pressure chart](paper/figures/west_pressure.png) |

Additional figures:

- [Use-case UML](docs/architecture/usecase.png)
- [Activity UML](docs/architecture/activity.png)
- [Threshold sensitivity chart](paper/figures/threshold_sensitivity.png)
- [Synthetic-control comparison](paper/figures/synth_vs_west.png)
- [Grad-CAM forest evidence](paper/figures/gradcam_forest.png)
- [Benchmark metrics chart](docs/assets/evaluation_metrics.svg)
- [Confusion matrix](docs/assets/confusion_matrix.svg)
- [Credit inflation chart](docs/assets/credit_inflation_by_project.svg)

## Architecture

```mermaid
flowchart LR
  subgraph Inputs
    PDD["Official PDD"]
    Boundary["Authoritative boundary"]
    Satellite["Satellite imagery"]
  end

  subgraph OffChain["Verification service"]
    B["Document model: claim extraction"]
    A["Vision model: forest observation"]
    R["Reconciliation: field-level discrepancy report"]
    Pack["Pack report + hashes for chain"]
  end

  subgraph Chain["On-chain protocol"]
    PR["ProjectRegistry"]
    ER["EvidenceRegistry"]
    OR["VerificationOracle"]
    VR["VerificationRegistry"]
    Gate["IssuanceGate"]
    Token["CarbonCredit1155"]
    MR["MonitoringRegistry"]
  end

  Relayer["Trust-bridge relayer"]
  App["Role-based dApp"]

  PDD --> B
  Boundary --> A
  Satellite --> A
  B --> R
  A --> R
  R --> Pack
  Pack --> Relayer
  App --> PR
  App --> ER
  PR --> OR
  ER --> OR
  OR --> Relayer
  Relayer --> OR
  OR --> VR
  VR --> Gate
  Gate --> Token
  Token --> MR
```

```mermaid
sequenceDiagram
  actor Developer
  participant App as dApp
  participant Service as Verification Service
  participant Evidence as EvidenceRegistry
  participant Oracle as VerificationOracle
  participant Relayer
  participant Registry as VerificationRegistry
  participant Gate as IssuanceGate
  participant Credit as CarbonCredit1155

  Developer->>App: Enter registry project ID
  App->>Service: Resolve official PDD and boundary
  Service-->>App: pddHash, polygonHash, inputBundleHash
  App->>Evidence: Anchor PDD and boundary hashes
  App->>Oracle: Request verification
  Oracle-->>Relayer: VerificationRequested event
  Relayer->>Evidence: Read anchored hashes
  Relayer->>Service: Verify inputBundleHash
  Service-->>Relayer: Packed report, model hash, input hash
  Relayer->>Oracle: Submit attestation
  Oracle->>Registry: Finalize verdict after quorum
  Developer->>Gate: Request issuance
  Gate->>Registry: Read latest grade and cap
  Gate->>Credit: Mint capped ERC-1155 credits
```

For a deeper view, see [`docs/architecture/README.md`](docs/architecture/README.md).

## Verification Model

Carbon Ledger reports interpretable fields instead of a single black-box score:

| Metric | Meaning | Basis |
|---|---|---|
| `areaDeltaBps` | Claimed area versus observed forest area | Direct observation |
| `baselineForestFractionBps` | Forest present at the baseline scene | Direct observation |
| `threatOverstatementX` | Claimed baseline threat versus reference rate | Counterfactual-sensitive |
| `creditInflationX` | Claimed credits versus satellite-supported level | Counterfactual-sensitive |
| `avoidedDeltaBps` | Claimed avoided deforestation shortfall | Counterfactual-sensitive |
| `confidenceBps` | Cloud/quality adjusted confidence | Observation quality |

Grades are policy-readable:

| Grade | Meaning | Issuance behavior |
|---|---|---|
| A/B | Claims broadly match observed evidence | Auto-eligible |
| C | Material concern, but not a direct hard failure | Requires auditor co-sign |
| D/Rejected | Direct shortfall or severe discrepancy | Blocked |
| Pending | No finalized verification | Blocked |

When `creditInflationX > 1.0`, the issuance gate scales requested credits down to the satellite-supported amount.

## Evaluation Snapshot

The benchmark in [`datasets/labels_west_et_al/benchmark_west_result.md`](datasets/labels_west_et_al/benchmark_west_result.md) evaluates the system against the West et al. REDD+ over-crediting labels.

![Benchmark metrics](docs/assets/evaluation_metrics.svg)

| Setting | Precision | Recall | F1 | Accuracy | Spearman |
|---|---:|---:|---:|---:|---:|
| Full system: synthetic control + PDD baseline rates | 1.00 | 0.75 | 0.86 | 0.76 | 0.70 |
| Matched-control ablation | 1.00 | 0.50 | 0.67 | - | 0.27 |
| No-ML rule baseline | 1.00 | 0.12 | 0.22 | - | - |

Confidence intervals are reported in the benchmark doc, including Wilson intervals for precision/recall and bootstrap intervals for F1, accuracy, and Spearman correlation. More detail is in [`docs/evaluation.md`](docs/evaluation.md).

| Number | Meaning |
|---:|---|
| 17 | Labeled REDD+ projects with per-project West et al. verdicts |
| 12 | True positives: over-credited projects correctly flagged |
| 0 | False positives observed in the labeled set |
| 4 | False negatives, concentrated in the least extreme over-crediting cases |
| 1 | True negative correctly passed |
| 0.70 | Spearman correlation between system severity and West et al. percent-real signal |

| Confusion matrix | Credit inflation by project |
|---|---|
| ![Full-system confusion matrix](docs/assets/confusion_matrix.svg) | ![Credit inflation by project](docs/assets/credit_inflation_by_project.svg) |

## Quickstart

### Prerequisites

- Node.js 20+
- Python 3.10+
- A local wallet such as MetaMask
- Optional live providers:
  - Ollama with `qwen2.5:3b` for document extraction
  - Google Earth Engine authentication for live satellite observations

### Install

```bash
npm install
cd relayer && npm install && cd ..
cd frontend && npm install && cd ..
pip install -r ml/requirements.txt
```

### Run The Local Stack

Terminal 1:

```bash
npx hardhat node
```

Terminal 2:

```bash
npm run setup:live
```

Terminal 3:

```bash
uvicorn ml.service.api:app --port 8000
```

Terminal 4:

```bash
cd relayer
cp .env.example .env
npm start
```

Terminal 5:

```bash
cd frontend
npm run dev
```

Then open the Vite URL, usually `http://localhost:5173`.

On Windows PowerShell, the helper launcher starts the whole local stack:

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

## Common Commands

```bash
npm run compile       # Solidity compile
npm test              # Hardhat integration tests
npm run deploy:local  # Deploy contracts to localhost
npm run setup:live    # Deploy, wire roles, allow-list model hash, export frontend ABIs

python -m pytest ml/tests
python -m ml.evaluation.benchmark_west

cd frontend && npm run build
cd relayer && npm start
```

## Repository Map

```text
contracts/
  access/          Role manager and role-aware base contract
  registry/        Project registry
  evidence/        Evidence hash registry
  oracle/          M-of-N verifier oracle and optional proof verifier
  verification/    On-chain discrepancy report registry
  issuance/        Grade policy and credit cap gate
  monitoring/      Post-issuance reversal monitoring
  token/           ERC-1155 carbon credit token

ml/
  modality_b_nlp/  PDD parsing and claim extraction
  modality_a_vision/ Satellite observation and ViT inference
  reconciliation/  Transparent grading and report generation
  service/         FastAPI transport and input store
  evaluation/      Benchmarks, bootstrap intervals, synthetic controls

frontend/          React + Vite dApp
relayer/           TypeScript trust-bridge relayer
datasets/          Registry samples, labels, PDD extracts, benchmark inputs
paper/             Research paper and figures
docs/              Product, architecture, and evaluation documentation
test/              Hardhat integration tests
```

## What Is Implemented

- Role-based protocol: regulator, developer, auditor, oracle, monitor.
- Evidence anchoring for official PDD and project boundary hashes.
- M-of-N oracle consensus over deterministic report digests.
- Model allow-listing and input-bundle hash checks.
- FastAPI verification service with registry resolution and PDF ingestion.
- Document extraction providers: mock and Ollama/Qwen2.5.
- Satellite providers: mock, Earth Engine, and ViT/Sentinel-2 path.
- Transparent reconciliation and on-chain report packing.
- ERC-1155 credit minting, transfer, retirement, and grade metadata.
- Issuance cap that scales credits down when claims exceed observed support.
- Role-based React dApp and public project explorer.
- West et al. benchmark, statistical intervals, and figure provenance.

## Limitations

- This is a research prototype, not production infrastructure.
- The local Hardhat network is for development only.
- Live Earth Engine and Ollama paths require local credentials/services.
- Some benchmark artifacts depend on large external datasets that are intentionally ignored by Git.
- Additionality is modeled as a contested counterfactual signal, not treated as ground truth.
- Production deployment would need hardened key management, decentralized data availability, verifier operations, legal registry integrations, and independent model audits.

## License

MIT. See [`LICENSE`](LICENSE).
