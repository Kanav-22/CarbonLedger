# dApp walkthrough — the five roles, end to end

Every screenshot below was captured from a **live local stack**: a Hardhat node with the
contracts deployed and seeded, the FastAPI verification service, the relayer, and the Vite
dApp. Nothing is a mockup. The numbers on screen were read back out of contract storage.

To reproduce the state these screenshots show:

```bash
npx hardhat node
```

```bash
npm run setup:live && npm run seed:local
```

```bash
uvicorn ml.service.api:app --port 8000
```

```bash
cd frontend && npm run dev
```

The seed script registers two contrasting projects, which is the point of the demo:

| Project | Registry ref | Grade | Outcome |
|---:|---|---|---|
| 1 | `VCS-Clean` | **A** | Credits issued |
| 2 | `VCS-GreenAcres` | **Rejected** | Issuance blocked |

The auditor route needs a role the seed does not grant. To exercise it:

```bash
npx hardhat run scripts/seed/grantAuditor.ts --network localhost
```

---

## 1. Public explorer — a project whose claims hold up

![Explorer, verified project](screenshots/01-explorer-verified-project.png)

The explorer is **unauthenticated and role-free** — anyone can read any project's
provenance, because all reads go straight to the chain over HTTP RPC rather than through
a wallet.

Project 1 (`VCS-Clean`) grades **A**. Read the report as six independent claims rather
than one score:

| Metric | Value | Basis |
|---|---:|---|
| Claimed area vs. observed forest | 0% | directly observed |
| Forest present at baseline | 80% | directly observed |
| Baseline threat overstatement | 1.00× | additionality assumption |
| Credit inflation | 1.05× | additionality assumption |
| Avoided-deforestation shortfall | 0% | additionality assumption |
| Confidence (cloud-adjusted) | 90% | observation quality |

The **Basis** column is the honesty mechanism. Rows marked *directly observed* come from
satellite measurement and are as strong as the imagery. Rows marked *additionality
assumption* depend on a regional counterfactual that the literature genuinely disputes —
so the UI marks them in amber, and the grading policy never lets them force a rejection on
their own. The system bounds over-crediting; it does not pretend to have settled
additionality.

## 2. Public explorer — a project caught over-crediting

![Explorer, rejected project](screenshots/02-explorer-rejected-overcredited.png)

Project 2 (`VCS-GreenAcres`) grades **Rejected**, with the headline written in plain
language: *"Over-claim detected — credits ~999.0× the satellite-supported level; claimed
area off by 54%."*

| Metric | Value |
|---|---:|
| Claimed area vs. observed forest | **54%** |
| Forest present at baseline | 50% |
| Baseline threat overstatement | **4.00×** |
| Credit inflation | **999.00×** |
| Confidence (cloud-adjusted) | 90% |

Note what triggers the rejection: the **directly observed** row (claimed area off by 54%)
is the hard failure. The 999× inflation figure is dramatic, but it is a
counterfactual-sensitive row — it *bounds* the over-claim, it does not by itself decide
the verdict.

Expanding **Provenance & commitments** reveals the three hashes every finalized
verification is bound to on-chain:

| Commitment | What it pins |
|---|---|
| `reportHash` | The exact discrepancy report the verdict was computed from |
| `modelWeightsHash` | The model artifacts used — must be allow-listed by the oracle |
| `inputDataHash` | The PDD + boundary bundle anchored in `EvidenceRegistry` |

Together these make the verdict **reproducible and challengeable**: anyone can re-run the
pipeline against the same inputs with the same model and check they get the same report
digest.

## 3. Regulator — role administration and issuance policy

![Regulator console](screenshots/03-regulator-console.png)

The regulator holds `REGULATOR_ROLE` in `RoleManager` and is the only actor who can
onboard others (`PROJECT_DEVELOPER_ROLE`, `AUDITOR_ROLE`, `ORACLE_ROLE`, `MONITOR_ROLE`),
set the grade policy on `IssuanceGate`, and trigger issuance once a project is verified.

Issuance is previewed before it is executed: `previewIssuance` reports how many credits
the requested amount will actually mint after the satellite-supported cap is applied. When
`creditInflationX > 1.0`, the gate scales the request **down** to the level the imagery
supports rather than rejecting outright.

## 4. Developer — submit a registry ID, not your own evidence

![Developer console](screenshots/04-developer-submit-and-verify.png)

This screen encodes the project's central design rule: **the developer never supplies the
evidence used to judge them.** They submit a *registry identifier*. The service then
resolves, on its own:

- the official Project Design Document,
- the authoritative project boundary,
- the satellite observations over that boundary,
- and the resulting `pddHash`, `polygonHash`, and `inputBundleHash`.

The provider selectors expose which models will run — Modality A (satellite) can be
`gee` (Earth Engine + Hansen), `vit` (ViT over Sentinel-2 tiles), or `mock`; Modality B
(document) can be `ollama` (Qwen2.5) or `mock`. The chosen model's weights hash must
already be allow-listed on the oracle, or the attestation is rejected.

## 5. Auditor — co-signing the borderline cases

![Auditor console](screenshots/06-auditor-cosign.png)

Grade **C** means *material concern, but not a direct hard failure*. Those projects are
neither auto-approved nor auto-blocked — they require an auditor holding `AUDITOR_ROLE`
to co-sign before `IssuanceGate` will release credits. A and B pass automatically;
D and Rejected are blocked outright and no co-signature can override them.

This is deliberate: the human is inserted exactly where the evidence is genuinely
ambiguous, and kept out of the cases where it is not.

## 6. Marketplace — lifecycle after issuance

![Marketplace](screenshots/05-marketplace-credits.png)

Credits are ERC-1155 tokens, one token ID per project. Buyers can check balances,
transfer, and **retire** (permanently burn against a beneficiary). Retirement is what
makes an offset claim real — an un-retired credit is still tradeable, and double-counting
retired-versus-held credits is one of the failure modes this ledger is designed to make
visible.

`MonitoringRegistry` continues to watch issued projects; a detected reversal freezes the
affected credits, and the freeze is public history rather than a silent correction.

---

## The chain of custody, in one picture

```mermaid
sequenceDiagram
  actor Developer
  participant App as dApp
  participant Service as Verification service
  participant Evidence as EvidenceRegistry
  participant Oracle as VerificationOracle
  participant Relayer
  participant Registry as VerificationRegistry
  participant Gate as IssuanceGate
  participant Credit as CarbonCredit1155

  Developer->>App: registry project ID only
  App->>Service: resolve official PDD + authoritative boundary
  Service-->>App: pddHash, polygonHash, inputBundleHash
  App->>Evidence: anchor hashes on-chain
  App->>Oracle: requestVerification
  Oracle-->>Relayer: VerificationRequested
  Relayer->>Evidence: read anchored hashes
  Relayer->>Service: verify against inputBundleHash
  Service-->>Relayer: packed report + modelWeightsHash + inputDataHash
  Relayer->>Oracle: submitAttestation
  Note over Oracle: model must be allow-listed;<br/>input hash must match the request
  Oracle->>Registry: finalize once M-of-N attestations agree
  Registry->>Gate: latest grade + satellite-supported cap
  Gate->>Credit: mint, capped to observed support
```

The relayer is deliberately **not** trusted: it recomputes the input bundle from
`EvidenceRegistry` rather than accepting what it is handed, and the oracle independently
rejects any attestation whose model hash is not allow-listed or whose input hash does not
match the original request. Consensus is M-of-N over the deterministic report digest, so a
single misbehaving verifier cannot finalize a verdict.

---

## What these screenshots do not show

- **A live Earth Engine or Ollama run.** The seeded projects use deterministic fixtures so
  the demo is reproducible without credentials. The live providers are wired and tested
  separately (`ml/tests/test_observe_gee.py`, `ml/tests/test_extraction_ollama.py`; both
  auto-skip when the service is unavailable).
- **The satellite tile panel populated.** The explorer's Sentinel-2 panel reads from the
  verification service's snapshot cache, which is empty for fixture-seeded projects.
- **A real reversal event.** `MonitoringRegistry` freeze behaviour is covered by the
  Hardhat integration tests rather than the seeded UI state.
