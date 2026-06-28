/**
 * Drive one project through the FULL live stack (stands in for the MetaMask clicks):
 *   resolve inputs via the ML service -> register/anchor/request on-chain as the developer ->
 *   the running relayer detects the event, runs the real pipeline, and records the verdict ->
 *   we read the grade back from the chain.
 *
 * Requires start: hardhat node + ML service + relayer (all running), and setup:live done.
 * Run:  npx hardhat run scripts/seed/driveLive.ts --network localhost
 */
import { ethers } from "hardhat";
import * as fs from "fs";
import * as path from "path";

const SERVICE = process.env.SERVICE_URL || "http://127.0.0.1:8000";
const REF = process.env.DRIVE_REF || "VCS-844";

async function main() {
  const addr = JSON.parse(
    fs.readFileSync(path.join(__dirname, "..", "..", "frontend", "src", "generated", "addresses.json"), "utf-8")
  );
  const [dev] = await ethers.getSigners();
  console.log(`Developer ${dev.address} verifying ${REF} via the live stack...`);

  // 1) Resolve authoritative inputs from the ML service (stores them for the relayer).
  const r = await fetch(`${SERVICE}/resolve`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ registry_ref: REF, provider_a: "gee", provider_b: "ollama" }),
  });
  const rec = (await r.json()) as { pdd_hash: string; polygon_hash: string; input_bundle_hash: string };
  console.log("Resolved inputs; bundle hash", rec.input_bundle_hash.slice(0, 18), "...");

  const project = await ethers.getContractAt("ProjectRegistry", addr.ProjectRegistry, dev);
  const evidence = await ethers.getContractAt("EvidenceRegistry", addr.EvidenceRegistry, dev);
  const oracle = await ethers.getContractAt("VerificationOracle", addr.VerificationOracle, dev);
  const vreg = await ethers.getContractAt("VerificationRegistry", addr.VerificationRegistry, dev);

  // 2) On-chain: register, anchor evidence, request verification.
  const pid = await project.nextProjectId();
  await (await project.registerProject(REF, rec.pdd_hash, rec.polygon_hash)).wait();
  await (await evidence.addEvidence(pid, 0, rec.pdd_hash, "ipfs://pdd")).wait();
  await (await evidence.addEvidence(pid, 1, rec.polygon_hash, "ipfs://polygon")).wait();
  await (await oracle.requestVerification(pid, rec.input_bundle_hash)).wait();
  console.log(`Requested verification for project ${pid}. Waiting for the relayer...`);

  // 3) Poll for the relayer-produced verdict.
  const grades = ["Pending", "A", "B", "C", "D", "Rejected"];
  for (let i = 0; i < 40; i++) {
    if (await vreg.hasVerification(pid)) {
      const rep = await vreg.getLatest(pid);
      console.log(`\nVERDICT recorded on-chain by the relayer:`);
      console.log(`  grade            = ${grades[Number(rep.grade)]}`);
      console.log(`  creditInflationX = ${(Number(rep.creditInflationX) / 10000).toFixed(2)}x`);
      console.log(`  threatOverstateX = ${(Number(rep.threatOverstatementX) / 10000).toFixed(2)}x`);
      console.log(`  modelWeightsHash = ${rep.modelWeightsHash.slice(0, 18)}...`);
      return;
    }
    await new Promise((res) => setTimeout(res, 3000));
  }
  console.log("Timed out waiting for the relayer verdict (check the relayer window).");
}

main().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
