/**
 * Seed a local chain with demo data so the dApp explorer has something to show:
 *  - deploys the suite (admin = signer 0),
 *  - onboards a developer + an oracle relayer,
 *  - registers two projects (a clean one and an over-credited "GreenAcres"),
 *  - anchors evidence, requests verification, and fulfills with canned reports
 *    (mirroring the ML service output),
 *  - issues credits for the clean project (capped), leaves GreenAcres blocked.
 *
 * Run against `npx hardhat node`:  npm run seed:local
 */
import { ethers } from "hardhat";
import { sha256, concat } from "ethers";
import * as fs from "fs";
import * as path from "path";
import { deployAll } from "../deploy/deployAll";

const SCALE = 10000;

function packed(grade: number, fields: Partial<Record<string, number>>, model: string, inputHash: string) {
  return {
    areaDeltaBps: fields.areaDeltaBps ?? 0,
    threatOverstatementX: fields.threatOverstatementX ?? SCALE,
    creditInflationX: fields.creditInflationX ?? SCALE,
    avoidedDeltaBps: fields.avoidedDeltaBps ?? 0,
    baselineForestFractionBps: fields.baselineForestFractionBps ?? 8000,
    confidenceBps: fields.confidenceBps ?? 9000,
    grade,
    reportCid: "ipfs://report",
    reportHash: ethers.id("report"),
    modelWeightsHash: model,
    inputDataHash: inputHash,
    timestamp: 0,
  };
}

async function requestId(tx: any, oracle: any): Promise<string> {
  const rec = await tx.wait();
  return rec.logs
    .map((l: any) => {
      try {
        return oracle.interface.parseLog(l);
      } catch {
        return null;
      }
    })
    .find((e: any) => e?.name === "VerificationRequested").args.requestId;
}

async function main() {
  const [admin, developer, relayer] = await ethers.getSigners();
  const c = await deployAll(admin);

  await c.roleManager.grantRole(await c.roleManager.PROJECT_DEVELOPER_ROLE(), developer.address);
  await c.roleManager.grantRole(await c.roleManager.ORACLE_ROLE(), relayer.address);

  const model = ethers.id("carbonledger-models-v1");
  await c.oracle.setModelAllowed(model, true);

  // Helper to run a full project through register -> verify.
  async function seedProject(ref: string, grade: number, fields: Partial<Record<string, number>>) {
    const pddHash = ethers.id(`${ref}-pdd`);
    const polyHash = ethers.id(`${ref}-poly`);
    await c.projectRegistry.connect(developer).registerProject(ref, pddHash, polyHash);
    const pid = await c.projectRegistry.nextProjectId();
    const id = pid - 1n;
    await c.evidenceRegistry.connect(developer).addEvidence(id, 0, pddHash, "ipfs://pdd");
    await c.evidenceRegistry.connect(developer).addEvidence(id, 1, polyHash, "ipfs://poly");
    const bundle = sha256(concat([pddHash, polyHash]));
    const rid = await requestId(await c.oracle.connect(developer).requestVerification(id, bundle), c.oracle);
    await c.oracle.connect(relayer).fulfillVerification(rid, packed(grade, fields, model, bundle), model, bundle, "0x");
    return id;
  }

  const cleanId = await seedProject("VCS-Clean", 1, { creditInflationX: Math.round(1.05 * SCALE) });
  await c.gate.connect(developer).requestIssuance(cleanId, 2019, 23000n, "ipfs://token");

  await seedProject("VCS-GreenAcres", 5, {
    areaDeltaBps: Math.round(0.54 * SCALE),
    threatOverstatementX: 4 * SCALE,
    creditInflationX: 999 * SCALE,
    baselineForestFractionBps: 5000,
  });

  // Auto-write the frontend address book so the dApp picks up the deployment with no manual copy.
  const addresses = {
    RoleManager: await c.roleManager.getAddress(),
    ProjectRegistry: await c.projectRegistry.getAddress(),
    EvidenceRegistry: await c.evidenceRegistry.getAddress(),
    CarbonCredit1155: await c.credit.getAddress(),
    VerificationRegistry: await c.verificationRegistry.getAddress(),
    VerificationOracle: await c.oracle.getAddress(),
    IssuanceGate: await c.gate.getAddress(),
    MonitoringRegistry: await c.monitoring.getAddress(),
  };
  const outPath = path.join(__dirname, "..", "..", "frontend", "src", "generated", "addresses.json");
  fs.writeFileSync(outPath, JSON.stringify(addresses, null, 2) + "\n");

  console.log("Seeded. Wrote addresses to", outPath);
  for (const [k, v] of Object.entries(addresses)) console.log(`  ${k.padEnd(20)} ${v}`);
  console.log("\nClean project id:", cleanId.toString(), "(credits issued)");
  console.log("GreenAcres id: 2 (blocked — Rejected)");
}

main().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
