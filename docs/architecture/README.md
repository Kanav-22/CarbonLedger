# Carbon Ledger Architecture

Carbon Ledger is a full-stack verification prototype for nature-based carbon credits. It combines an off-chain claim-versus-satellite pipeline with on-chain registries, oracle attestations, issuance policy, and ERC-1155 credit lifecycle tracking.

## Component View

```mermaid
flowchart TB
  subgraph UserLayer["Users and interfaces"]
    Dev["Project developer"]
    Reg["Regulator"]
    Aud["Auditor"]
    Buyer["Buyer / retiree"]
    Public["Public watchdog"]
    Dapp["React dApp"]
  end

  subgraph DataLayer["Independent evidence"]
    Registry["Official registry PDD"]
    Boundary["Authoritative boundary database"]
    EO["Earth Engine / Sentinel-2 / Hansen"]
  end

  subgraph ServiceLayer["Off-chain verification"]
    Resolver["Registry resolver"]
    NLP["Document model (B)"]
    Vision["Satellite model (A)"]
    Recon["Reconciliation + grading"]
    Store["Input hash store"]
    API["FastAPI service"]
  end

  subgraph Bridge["Trust bridge"]
    Relayer["Relayer"]
    Consensus["M-of-N matching verdict digest"]
  end

  subgraph Chain["Smart contracts"]
    Roles["RoleManager"]
    Projects["ProjectRegistry"]
    Evidence["EvidenceRegistry"]
    Oracle["VerificationOracle"]
    Reports["VerificationRegistry"]
    Gate["IssuanceGate"]
    Token["CarbonCredit1155"]
    Monitor["MonitoringRegistry"]
  end

  Dev --> Dapp
  Reg --> Dapp
  Aud --> Dapp
  Buyer --> Dapp
  Public --> Dapp
  Dapp --> API
  Dapp --> Projects
  Dapp --> Evidence
  Dapp --> Oracle
  Dapp --> Gate
  Dapp --> Token

  Registry --> Resolver
  Boundary --> Resolver
  EO --> Vision
  Resolver --> Store
  Resolver --> NLP
  NLP --> Recon
  Vision --> Recon
  Recon --> API
  Oracle --> Relayer
  Relayer --> API
  Relayer --> Oracle
  Oracle --> Consensus
  Consensus --> Reports
  Reports --> Gate
  Gate --> Token
  Token --> Monitor
  Roles --> Projects
  Roles --> Evidence
  Roles --> Oracle
  Roles --> Gate
```

## Smart-Contract Model

```mermaid
classDiagram
  class RoleManager {
    +REGULATOR_ROLE
    +PROJECT_DEVELOPER_ROLE
    +AUDITOR_ROLE
    +ORACLE_ROLE
    +MONITOR_ROLE
    +grantRole()
  }

  class ProjectRegistry {
    +registerProject()
    +setStatus()
    +developerOf()
    +getProject()
  }

  class EvidenceRegistry {
    +addEvidence()
    +latestHashOf()
  }

  class VerificationOracle {
    +requestVerification()
    +submitAttestation()
    +setModelAllowed()
    +setQuorum()
  }

  class VerificationRegistry {
    +recordVerification()
    +getLatest()
    +hasVerification()
  }

  class IssuanceGate {
    +setPolicy()
    +auditorApprove()
    +previewIssuance()
    +requestIssuance()
  }

  class CarbonCredit1155 {
    +mint()
    +retire()
    +safeTransferFrom()
  }

  class MonitoringRegistry {
    +recordMonitoring()
    +freezeAffectedCredits()
  }

  RoleManager <.. ProjectRegistry
  RoleManager <.. EvidenceRegistry
  RoleManager <.. VerificationOracle
  RoleManager <.. IssuanceGate
  ProjectRegistry --> EvidenceRegistry
  ProjectRegistry --> VerificationOracle
  VerificationOracle --> VerificationRegistry
  VerificationRegistry --> IssuanceGate
  IssuanceGate --> CarbonCredit1155
  CarbonCredit1155 --> MonitoringRegistry
```

## Verification Lifecycle

```mermaid
stateDiagram-v2
  [*] --> Registered: Developer registers project
  Registered --> EvidenceSubmitted: PDD + boundary hashes anchored
  EvidenceSubmitted --> VerificationRequested: Oracle request emitted
  VerificationRequested --> Verified: Quorum attestations match
  Verified --> Issued: Issuance gate approves and caps amount
  Verified --> Rejected: Grade policy blocks issuance
  Issued --> Flagged: Monitoring detects reversal
  Issued --> [*]: Credits transferred or retired
  Flagged --> [*]: Frozen / remediated credit history remains public
  Rejected --> [*]
```

## Data Commitments

Every finalized verification is bound to three commitments:

| Commitment | Purpose |
|---|---|
| `reportHash` | Hash of the human-readable discrepancy report |
| `modelWeightsHash` | Hash commitment to the model artifacts used for the verdict |
| `inputDataHash` | Hash of the PDD and boundary evidence bundle anchored on-chain |

The relayer recomputes the input bundle from `EvidenceRegistry` before calling the service. The oracle rejects attestations whose model hash is not allow-listed or whose input hash does not match the original request.

## Existing UML Images

The repository also contains PNG exports used by the paper:

- [`usecase.png`](usecase.png)
- [`activity.png`](activity.png)

Their source concepts are mirrored in [`product-overview.md`](product-overview.md).
