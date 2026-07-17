# Carbon Ledger Product Overview

Carbon Ledger is a verification layer for nature-based carbon credits. It checks whether a project's official claims match satellite-observed reality, then turns the verdict into a tradeable and auditable on-chain credit lifecycle.

The product outcome is twofold:

1. **A higher-integrity carbon credit** whose issuance was gated by an independent claim-versus-satellite check.
2. **A public verification certificate and audit trail** containing the claim, observed metrics, grade, report hash, model hash, input hash, transfer history, retirement history, and monitoring events.

## Core Design Rule

**The project developer never supplies the evidence used to judge the project.**

- The document claim is resolved from the official registry by project ID.
- The boundary is resolved from an authoritative registry or boundary database.
- The satellite data comes from neutral public imagery providers.
- The verdict is bound to the exact model and input hashes that produced it.
- Multiple independent relayers can be required to agree on the exact same verdict digest.

## Actors

| Actor | Real-world counterpart | Responsibility |
|---|---|---|
| Project developer | Conservation NGO or forestry project operator | Submits registry ID, requests verification, receives capped credits |
| Regulator / registry | Standards body or market authority | Sets policy, grants roles, allow-lists models, controls thresholds |
| Auditor / verifier | Independent verification body | Reviews borderline reports and co-signs grade C issuance |
| Credit buyer | Company offsetting emissions | Buys credits with visible grade and report provenance |
| Retiree | Buyer or end client | Retires credits permanently against an emissions claim |
| Public / watchdog | Journalist, NGO, researcher, buyer diligence team | Audits any project, report, transfer, retirement, or freeze |
| AI verification service + relayer | Automated system actor | Runs the pipeline and posts signed verdicts on-chain |
| External data sources | Registry, boundary database, satellite provider | Provide independent evidence |

## Example Walkthrough

1. A conservation project is registered as `VCS-844`.
2. The developer enters only `VCS-844` in the dApp.
3. The service resolves the official PDD and authoritative project boundary.
4. The PDD hash and boundary hash are anchored on-chain.
5. The verification oracle emits a request.
6. The relayer recomputes the input hash from anchored evidence.
7. The document model extracts claimed area, threat, vintage, and credit fields.
8. The satellite model measures observed forest state over the official boundary.
9. The reconciliation layer compares claimed versus observed values field by field.
10. The oracle finalizes the verdict after the configured verifier quorum agrees.
11. The issuance gate approves, caps, or blocks credit minting based on grade and policy.
12. Buyers can transfer or retire credits, while the public can inspect the full trail.
13. Later monitoring can flag or freeze credits if the underlying forest reverses.

## Use-Case Diagram

```mermaid
flowchart LR
  dev([Project Developer])
  reg([Regulator / Registry])
  aud([Auditor])
  buyer([Credit Buyer])
  pub([Public / Watchdog])
  sys[[AI Service + Relayer]]
  ext[(Registry / Boundary DB / Satellite)]

  subgraph CarbonLedger
    UC1((Submit project by ID))
    UC2((Request verification))
    UC3((Run claim-vs-satellite check))
    UC4((Issue capped credits))
    UC5((Co-sign borderline grade))
    UC6((Set policy / allow-list model))
    UC7((Browse and buy credits))
    UC8((Retire credits))
    UC9((Audit credit history))
    UC10((Monitor and freeze reversal))
  end

  dev --> UC1
  dev --> UC2
  dev --> UC4
  reg --> UC6
  aud --> UC5
  buyer --> UC7
  buyer --> UC8
  pub --> UC9
  sys --> UC3
  sys --> UC10
  UC1 -. fetches .-> ext
  UC3 -. reads .-> ext
```

## Activity Diagram

```mermaid
flowchart TD
  A([Developer enters registry project ID]) --> B[System fetches official PDD and boundary]
  B --> C[Anchor evidence hashes on-chain]
  C --> D[Request verification on-chain]
  D --> E[Relayer hears event and recomputes input hash]
  E --> F[Document model extracts claims]
  F --> G[Vision model measures satellite reality]
  G --> H[Reconciliation builds field-level report]
  H --> I{Grade}
  I -- A/B --> J[Mint credits capped to observed support]
  I -- C --> K{Auditor co-sign}
  K -- yes --> J
  K -- no --> L[Block issuance]
  I -- D/Rejected --> L
  J --> M[Buyer purchases credits]
  M --> N[Buyer retires credits]
  J --> O[[Continuous satellite monitoring]]
  O --> P{Reversal detected}
  P -- yes --> Q[Freeze affected credits]
  P -- no --> O
  N --> R([Permanent public audit trail])
  Q --> R
  L --> R
```

## Roadmap

1. Broaden authoritative registry adapters.
2. Harden live imagery ingestion and model artifact management.
3. Run multiple independent relayers with production-grade key management.
4. Replace the development proof verifier with real zkML or confidential-computing attestations.
5. Expand benchmark coverage and publish reproducible dataset manifests.
6. Add production data availability for reports and evidence bundles.
