import { keccak256, toBytes } from "viem";
import addresses from "../generated/addresses.json";
import {
  RoleManagerABI,
  ProjectRegistryABI,
  EvidenceRegistryABI,
  CarbonCredit1155ABI,
  VerificationRegistryABI,
  VerificationOracleABI,
  IssuanceGateABI,
  MonitoringRegistryABI,
} from "../generated/abis";

type Addr = `0x${string}`;
const addr = (k: keyof typeof addresses): Addr => (addresses[k] || "0x0000000000000000000000000000000000000000") as Addr;

export const CONTRACTS = {
  RoleManager: { address: addr("RoleManager"), abi: RoleManagerABI },
  ProjectRegistry: { address: addr("ProjectRegistry"), abi: ProjectRegistryABI },
  EvidenceRegistry: { address: addr("EvidenceRegistry"), abi: EvidenceRegistryABI },
  CarbonCredit1155: { address: addr("CarbonCredit1155"), abi: CarbonCredit1155ABI },
  VerificationRegistry: { address: addr("VerificationRegistry"), abi: VerificationRegistryABI },
  VerificationOracle: { address: addr("VerificationOracle"), abi: VerificationOracleABI },
  IssuanceGate: { address: addr("IssuanceGate"), abi: IssuanceGateABI },
  MonitoringRegistry: { address: addr("MonitoringRegistry"), abi: MonitoringRegistryABI },
} as const;

export const ROLE_IDS = {
  REGULATOR_ROLE: keccak256(toBytes("REGULATOR_ROLE")),
  PROJECT_DEVELOPER_ROLE: keccak256(toBytes("PROJECT_DEVELOPER_ROLE")),
  AUDITOR_ROLE: keccak256(toBytes("AUDITOR_ROLE")),
  ORACLE_ROLE: keccak256(toBytes("ORACLE_ROLE")),
  MONITOR_ROLE: keccak256(toBytes("MONITOR_ROLE")),
} as const;

export const SCALE = 10000;
export const CHAIN_ID = 31337 as const; // local Hardhat — reads pinned here regardless of wallet network

export const GRADE_LABELS = ["Pending", "A", "B", "C", "D", "Rejected"] as const;
export const STATUS_LABELS = [
  "Registered",
  "EvidenceSubmitted",
  "VerificationRequested",
  "Verified",
  "Issued",
  "Flagged",
  "Rejected",
] as const;

export function gradeColor(grade: number): string {
  return ["#888", "#1a9850", "#91cf60", "#fee08b", "#fc8d59", "#d73027"][grade] || "#888";
}

/** Scale a fixed-point on-chain int (1e4) back to a float. */
export function unscale(v: bigint | number): number {
  return Number(v) / SCALE;
}
