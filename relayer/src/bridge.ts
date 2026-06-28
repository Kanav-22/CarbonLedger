/**
 * Pure helpers for the trust bridge — no network side effects, so they are unit-testable.
 *
 *  - inputBundleHash: MUST match ml/common/hashing.py::input_bundle_hash, i.e.
 *    sha256(pddHash || polygonHash) over raw bytes.
 *  - toReportStruct: convert the ML service's `packed` JSON into the tuple the
 *    VerificationOracle.fulfillVerification expects.
 */
import { sha256, concat } from "ethers";

export function inputBundleHash(pddHash: string, polygonHash: string): string {
  return sha256(concat([pddHash, polygonHash]));
}

export interface PackedReport {
  areaDeltaBps: number | string | bigint;
  threatOverstatementX: number | string | bigint;
  creditInflationX: number | string | bigint;
  avoidedDeltaBps: number | string | bigint;
  baselineForestFractionBps: number | string | bigint;
  confidenceBps: number | string | bigint;
  grade: number;
  reportCid: string;
  reportHash: string;
  modelWeightsHash: string;
  inputDataHash: string;
  timestamp: number | string | bigint;
}

export function toReportStruct(packed: PackedReport) {
  return {
    areaDeltaBps: BigInt(packed.areaDeltaBps),
    threatOverstatementX: BigInt(packed.threatOverstatementX),
    creditInflationX: BigInt(packed.creditInflationX),
    avoidedDeltaBps: BigInt(packed.avoidedDeltaBps),
    baselineForestFractionBps: BigInt(packed.baselineForestFractionBps),
    confidenceBps: BigInt(packed.confidenceBps),
    grade: Number(packed.grade),
    reportCid: packed.reportCid,
    reportHash: packed.reportHash,
    modelWeightsHash: packed.modelWeightsHash,
    inputDataHash: packed.inputDataHash,
    timestamp: BigInt(packed.timestamp),
  };
}
