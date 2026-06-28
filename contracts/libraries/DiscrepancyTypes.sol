// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/**
 * @title DiscrepancyTypes
 * @notice Shared enums and structs for the Carbon Ledger verification pipeline.
 *
 * Design notes:
 *  - All ratios/deltas are stored as signed fixed-point integers scaled by 1e4 (BPS-style),
 *    so a value of 10000 == 1.0 (i.e. "1.0x" or "100%"). This keeps the interpretable
 *    discrepancy metrics fully on-chain without floating point.
 *  - The full human-readable report lives off-chain on IPFS (reportCid); its sha256
 *    (reportHash) is anchored here so the on-chain numbers are tamper-evident and bound
 *    to a specific document.
 *  - modelWeightsHash / inputDataHash bind every verdict to the exact model + exact
 *    evidence that produced it (the trust-bridge provenance commitment).
 */
library DiscrepancyTypes {
    /// Overall integrity grade derived from the field-level deltas via transparent thresholds.
    /// Pending = not yet verified. A best, D worst, Rejected = issuance blocked.
    enum Grade {
        Pending,
        A,
        B,
        C,
        D,
        Rejected
    }

    /// Lifecycle status of a project as it moves through the pipeline.
    enum ProjectStatus {
        Registered,
        EvidenceSubmitted,
        VerificationRequested,
        Verified,
        Issued,
        Flagged,
        Rejected
    }

    /// Kinds of content-addressed evidence anchored on-chain.
    enum EvidenceType {
        PDD, // Project Design Document (the claim)
        Polygon, // GeoJSON project boundary
        SatelliteManifest, // list of satellite scenes used by modality A
        MonitoringScene // post-issuance monitoring imagery
    }

    /// Fixed-point scale: 10000 == 1.0 (100% / 1.0x).
    int256 internal constant SCALE = 10000;

    /**
     * @notice The interpretable, field-by-field discrepancy report (claimed vs observed).
     * @dev Each numeric field is scaled by SCALE. The intent is that a regulator can read
     *      these on-chain numbers directly — there is deliberately no single opaque score.
     */
    struct DiscrepancyReport {
        // (claimed_area - observed_forest) / claimed_area, scaled. Positive => over-claim.
        int256 areaDeltaBps;
        // claimed_baseline_deforestation_rate / regional_reference_rate, scaled. >SCALE => overstated threat.
        int256 threatOverstatementX;
        // claimed_tCO2 / observed_tCO2_high, scaled. >SCALE => over-crediting.
        int256 creditInflationX;
        // (claimed_avoided - observed_avoided) / claimed_avoided, scaled.
        int256 avoidedDeltaBps;
        // forest fraction present at the baseline scene, scaled (0..SCALE).
        int256 baselineForestFractionBps;
        // overall confidence modifier (e.g. reduced by cloud cover), scaled (0..SCALE).
        int256 confidenceBps;
        // resulting transparent grade
        Grade grade;
        // IPFS CID of the full machine + human readable report
        string reportCid;
        // sha256 of the off-chain report bytes
        bytes32 reportHash;
        // sha256 of the concatenated model weights (modality A + B) that produced this verdict
        bytes32 modelWeightsHash;
        // sha256 binding to the exact anchored evidence bundle consumed
        bytes32 inputDataHash;
        // block timestamp when recorded
        uint64 timestamp;
    }

    /// A single post-issuance monitoring observation used for reversal detection.
    struct MonitoringRecord {
        // observed forest cover at monitoring time, scaled fraction (0..SCALE)
        int256 observedCoverBps;
        // forest-cover loss vs the issuance baseline, scaled fraction
        int256 lossBps;
        // sha256 of the monitoring scene manifest
        bytes32 sceneHash;
        // IPFS CID of the monitoring evidence
        string cid;
        uint64 timestamp;
    }
}
