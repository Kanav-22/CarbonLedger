/**
 * Carbon Ledger trust-bridge relayer.
 *
 * Flow per VerificationRequested event:
 *   1. read the project's anchored PDD + polygon hashes from EvidenceRegistry,
 *   2. independently recompute inputBundleHash and assert it matches the request,
 *   3. call the off-chain ML service (/verify) to run modality B + A + reconciliation,
 *   4. submit fulfillVerification(report, modelWeightsHash, inputDataHash, proof) as ORACLE.
 *
 * Run: set env (see .env.example) then `npm start`. Requires the ML service (uvicorn) and a
 * chain RPC. ABIs are loaded from the compiled Hardhat artifacts.
 */
import { ethers } from "ethers";
import * as dotenv from "dotenv";
import { inputBundleHash, toReportStruct, PackedReport } from "./bridge";

dotenv.config();

const ART = "../artifacts/contracts";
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

  // 3. Call the ML service. The service is told which evidence (by hash) and the staged inputs.
  const proj = await project.getProject(projectId);
  const body = {
    project_id: Number(projectId),
    pdd_hash: pddHash,
    polygon_hash: polygonHash,
    polygon_geojson: JSON.parse(process.env.DEMO_POLYGON || "{}"),
    claim_source: JSON.parse(process.env.DEMO_CLAIM || "{}"),
    observations: process.env.DEMO_OBS ? JSON.parse(process.env.DEMO_OBS) : null,
    report_cid: `ipfs://report/${proj.registryRef}`,
  };
  const res = await fetch(`${cfg.serviceUrl}/verify`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    console.error(`[${requestId}] service error ${res.status}`);
    return;
  }
  const data = (await res.json()) as { packed: PackedReport; modelWeightsHash: string; inputDataHash: string };

  // 4. Submit the verdict.
  const report = toReportStruct(data.packed);
  const tx = await oracle.fulfillVerification(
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
  oracle.on("VerificationRequested", async (requestId, projectId, inputBundleHash_) => {
    try {
      console.log(`VerificationRequested project=${projectId} request=${requestId}`);
      await handleRequest(cfg, oracle, evidence, project, requestId, projectId, inputBundleHash_);
    } catch (e) {
      console.error("handler error", e);
    }
  });
}

if (require.main === module) {
  main().catch((e) => {
    console.error(e);
    process.exit(1);
  });
}
