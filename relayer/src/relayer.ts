/**
 * Carbon Ledger trust-bridge relayer.
 *
 * Flow per VerificationRequested event:
 *   1. read the project's anchored PDD + polygon hashes from EvidenceRegistry,
 *   2. independently recompute inputBundleHash and assert it matches the request,
 *   3. call the off-chain ML service (/verify) to run modality B + A + reconciliation,
 *   4. submit submitAttestation(report, modelWeightsHash, inputDataHash, proof) as ORACLE
 *      (recorded once `quorum` independent verifiers agree).
 *
 * Run: set env (see .env.example) then `npm start`. Requires the ML service (uvicorn) and a
 * chain RPC. ABIs are loaded from the compiled Hardhat artifacts.
 */
import { ethers } from "ethers";
import * as dotenv from "dotenv";
import { inputBundleHash, toReportStruct, PackedReport } from "./bridge";

dotenv.config();

const ART = "../../artifacts/contracts";
/* eslint-disable @typescript-eslint/no-var-requires */
const oracleAbi = require(`${ART}/oracle/VerificationOracle.sol/VerificationOracle.json`).abi;
const evidenceAbi = require(`${ART}/evidence/EvidenceRegistry.sol/EvidenceRegistry.json`).abi;
const projectAbi = require(`${ART}/registry/ProjectRegistry.sol/ProjectRegistry.json`).abi;

// EvidenceType enum (DiscrepancyTypes.EvidenceType)
const EvidenceType = { PDD: 0, Polygon: 1, SatelliteManifest: 2, MonitoringScene: 3 };

interface Config {
  rpcUrl: string;
  oraclePk: string;
  oracleAddr: string;
  evidenceAddr: string;
  projectAddr: string;
  serviceUrl: string;
}

function loadConfig(): Config {
  const need = (k: string) => {
    const v = process.env[k];
    if (!v) throw new Error(`Missing env ${k}`);
    return v;
  };
  return {
    rpcUrl: process.env.RPC_URL || "http://127.0.0.1:8545",
    oraclePk: need("ORACLE_PRIVATE_KEY"),
    oracleAddr: need("VERIFICATION_ORACLE_ADDRESS"),
    evidenceAddr: need("EVIDENCE_REGISTRY_ADDRESS"),
    projectAddr: need("PROJECT_REGISTRY_ADDRESS"),
    serviceUrl: process.env.SERVICE_URL || "http://127.0.0.1:8000",
  };
}

async function handleRequest(
  cfg: Config,
  oracle: ethers.Contract,
  evidence: ethers.Contract,
  project: ethers.Contract,
  requestId: string,
  projectId: bigint,
  expectedInputHash: string
) {
  // 1-2. Recompute input hash from anchored evidence.
  const pddHash: string = await evidence.latestHashOf(projectId, EvidenceType.PDD);
  const polygonHash: string = await evidence.latestHashOf(projectId, EvidenceType.Polygon);
  const recomputed = inputBundleHash(pddHash, polygonHash);
  if (recomputed.toLowerCase() !== expectedInputHash.toLowerCase()) {
    console.error(`[${requestId}] input hash mismatch; refusing to fulfill`);
    return;
  }

  // 3. Call the ML service, which resolves the project's submitted PDD/polygon by this hash and
  //    runs the real two-transformer pipeline.
  const res = await fetch(`${cfg.serviceUrl}/verify`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ project_id: Number(projectId), input_data_hash: recomputed }),
  });
  if (!res.ok) {
    console.error(`[${requestId}] service error ${res.status}`);
    return;
  }
  const data = (await res.json()) as { packed: PackedReport; modelWeightsHash: string; inputDataHash: string };

  // 4. Submit the verdict.
  const report = toReportStruct(data.packed);
  const tx = await oracle.submitAttestation(
    requestId,
    report,
    data.modelWeightsHash,
    data.inputDataHash,
    "0x"
  );
  await tx.wait();
  console.log(`[${requestId}] fulfilled — grade ${data.packed.grade}`);
}

async function main() {
  const cfg = loadConfig();
  const provider = new ethers.JsonRpcProvider(cfg.rpcUrl);
  const wallet = new ethers.Wallet(cfg.oraclePk, provider);

  const oracle = new ethers.Contract(cfg.oracleAddr, oracleAbi, wallet);
  const evidence = new ethers.Contract(cfg.evidenceAddr, evidenceAbi, provider);
  const project = new ethers.Contract(cfg.projectAddr, projectAbi, provider);

  console.log(`Relayer listening as ${wallet.address} on ${cfg.rpcUrl}`);

  // Poll for events (contract.on log-filters are unreliable against Hardhat in ethers v6).
  const processed = new Set<string>();
  let from = 0;
  const filter = oracle.filters.VerificationRequested();

  async function poll() {
    try {
      const head = await provider.getBlockNumber();
      if (head < from) return;
      const events = await oracle.queryFilter(filter, from, head);
      from = head + 1;
      for (const ev of events as any[]) {
        const requestId = ev.args.requestId as string;
        const projectId = ev.args.projectId as bigint;
        const inputBundleHash_ = ev.args.inputBundleHash as string;
        if (processed.has(requestId)) continue;
        processed.add(requestId);
        const req = await oracle.requests(requestId);
        if (req.finalized) continue; // already verified
        console.log(`VerificationRequested project=${projectId} request=${requestId}`);
        try {
          await handleRequest(cfg, oracle, evidence, project, requestId, projectId, inputBundleHash_);
        } catch (e) {
          console.error("handler error", e);
        }
      }
    } catch (e) {
      console.error("poll error", (e as Error).message);
    }
  }

  await poll();
  setInterval(poll, 3000);
}

if (require.main === module) {
  main().catch((e) => {
    console.error(e);
    process.exit(1);
  });
}
