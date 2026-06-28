# Carbon Ledger — Product Overview

## What the product is (in one line)

A verification layer for the carbon market: it independently checks whether a carbon project's
**official claims** match **satellite reality**, and turns the verdict into a **tradeable, auditable
carbon credit** whose entire life (claim → check → issue → trade → retire → monitor) is permanently
recorded and anyone can audit.

The end product of *using* it is twofold:
1. **A high-integrity carbon credit** — a digital token a buyer can trust, because its issuance was
   gated by an independent claim-vs-satellite check.
2. **A public verification certificate + audit trail** — for every credit, an interpretable report
   (claimed vs observed, field by field) and an immutable history that regulators, buyers, and
   watchdogs can inspect forever.

## Why it closes the "self-inspection" gap

The key design rule: **the project developer never supplies the evidence used to judge them.**
- The **document** (claim) is pulled from the **official registry** by project ID — not typed in.
- The **boundary** (where the satellite looks) comes from the **authoritative registry / boundary
  database** — not chosen by the developer.
- The **satellite data** comes from a neutral provider (Earth Engine / public missions).
- The **verdict** is bound on-chain to the exact model + exact inputs (so it is reproducible and
  contestable), and (roadmap) produced by decentralized verifiers, not one trusted party.

## The users (actors)

| Actor | Who, in real life | What they do |
|---|---|---|
| **Project Developer** | Conservation NGO / forestry company running a REDD+ project | Submits a *registry project ID*, requests verification, receives (capped) credits |
| **Regulator / Registry** | A standards body (Verra/Gold-Standard-like) | Sets issuance policy & thresholds, onboards roles, allow-lists the approved AI model, registers authoritative boundaries |
| **Auditor / Verifier** | Independent verification body (replaces today's paid VVB) | Reviews the discrepancy report, co-signs borderline cases |
| **Credit Buyer** | A corporation offsetting emissions (e.g. an airline) | Browses credits with their integrity grade, buys high-grade credits |
| **Retiree** | The buyer (or their client) "spending" the offset | Retires credits permanently against their emissions |
| **Public / Watchdog** | Journalists, NGOs, researchers | Audit any credit's claim-vs-satellite report and full history |
| **AI Verification Service + Relayer** | Automated system actor | Runs the two-transformer pipeline, posts the signed verdict on-chain |
| **External data sources** | Carbon registry, boundary DB, Earth Engine | Provide the authoritative document, boundary, and satellite imagery |

## Real-life walkthrough — an airline offsetting its emissions

1. **A conservation NGO** has a rainforest REDD+ project filed with the carbon registry as **VCS-844**.
2. In the Carbon Ledger dApp, the **developer enters only "VCS-844"** and clicks *Verify*.
3. The system **fetches the official PDD and the authoritative boundary** for VCS-844 (from the
   registry / boundary DB) — the developer cannot alter either.
4. The **AI service** runs: a document transformer extracts the *claimed* facts (area, baseline
   threat, claimed credits); a vision transformer measures the *observed* forest over the official
   boundary from satellite imagery.
5. The **reconciliation layer** compares them field by field → an **interpretable discrepancy report**
   + an integrity **grade**, anchored on-chain.
6. The **gate**: if the claim matches reality, credits are minted **capped to what reality supports**;
   if VCS-844 overstated its baseline threat (the common fraud), credits are **reduced or blocked**.
7. **An airline** opens the marketplace, sees each credit's **grade + report**, and buys only
   high-integrity credits.
8. The airline **retires** the credits against its 2026 emissions — recorded permanently.
9. **A journalist** later audits any of those credits: the claim, the satellite finding, the verdict,
   and every transfer/retirement are all immutable and public.
10. **Years later**, satellite **monitoring** detects the forest was logged → the affected credits are
    **frozen** automatically, so the airline can't keep claiming a dead offset.

## End product of usage

> A **carbon credit you can actually trust**, plus a **permanent, public proof of why** — replacing
> "trust the paid inspector" with "verify against the planet, on a ledger no one can edit."

---

## UML — Use-case diagram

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
    UC4((Issue credits - capped))
    UC5((Co-sign borderline grade))
    UC6((Set policy / allow-list model))
    UC7((Browse & buy credits))
    UC8((Retire credits))
    UC9((Audit credit history))
    UC10((Monitor & freeze on reversal))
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

## UML — Activity diagram (one verification → credit lifecycle)

```mermaid
flowchart TD
  A([Developer enters registry project ID]) --> B[System fetches official PDD + boundary]
  B --> C[Anchor evidence hashes on-chain]
  C --> D[Request verification on-chain]
  D --> E[Relayer hears event, recomputes input hash]
  E --> F[AI service: doc transformer extracts claims]
  F --> G[AI service: vision transformer measures satellite reality]
  G --> H[Reconciliation: claimed vs observed, field by field]
  H --> I{Grade?}
  I -- A/B --> J[Mint credits, capped to observed reality]
  I -- C --> K[Auditor co-sign?]
  K -- yes --> J
  K -- no --> L[Block issuance]
  I -- D/Rejected --> L
  J --> M[Buyer purchases credits]
  M --> N[Buyer retires credits = offset]
  J --> O[[Continuous satellite monitoring]]
  O --> P{Reversal detected?}
  P -- yes --> Q[Freeze affected credits]
  P -- no --> O
  N --> R([Permanent public audit trail])
  Q --> R
  L --> R
```

## Roadmap to a real product (in build order)

1. **Input trust** — developer submits only a registry ID; system fetches authoritative PDD +
   boundary. *(closes the self-inspection gap)*
2. **Real imagery + vision transformer** — Prithvi on Sentinel-2 tiles (true second transformer).
3. **Decentralized verification** — multi-relayer consensus / Chainlink Functions / zkML, so no
   single party is trusted.
4. **Real benchmark** — run on the West et al. labeled projects for real precision/recall.
