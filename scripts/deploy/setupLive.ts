/**
 * One-shot setup for the full live demo. Run against a running `hardhat node` AND a running ML
 * service (for the model allow-list). It:
 *   - deploys the suite (admin = account 0),
 *   - grants account 0 developer+auditor roles (so the MetaMask user can do everything),
 *   - grants the relayer account (account 1) the ORACLE role,
 *   - fetches the live model-weights hash from the ML service and allow-lists it,
 *   - writes frontend/src/generated/addresses.json and relayer/.env.
 *
 * Run:  npm run setup:live
 */
import { ethers } from "hardhat";
import * as fs from "fs";
import * as path from "path";
import { deployAll } from "./deployAll";

// Well-known Hardhat account #1 (used as the relayer/ORACLE). Local dev only.
const RELAYER_PK = "0x59c6995e998f97a5a0044966f0945389dc9e86dae88c7a8412f4603b6b78690d";
const SERVICE_URL = process.env.SERVICE_URL || "http://127.0.0.1:8000";

async function main() {
  const [admin, relayer] = await ethers.getSigners();
  const c = await deployAll(admin);

  // Account 0 (the likely MetaMask account) can develop + audit; it is already regulator/admin.
  await (await c.roleManager.grantRole(await c.roleManager.PROJECT_DEVELOPER_ROLE(), admin.address)).wait();
  await (await c.roleManager.grantRole(await c.roleManager.AUDITOR_ROLE(), admin.address)).wait();
  // The relayer (account 1) is the verifier.
  await (await c.roleManager.grantRole(await c.roleManager.ORACLE_ROLE(), relayer.address)).wait();

  // Allow-list the live model so the relayer's verdicts are accepted.
  let modelAllowed = false;
  try {
    const res = await fetch(`${SERVICE_URL}/model_hash`);
    const { modelWeightsHash } = (await res.json()) as { modelWeightsHash: string };
    await (await c.oracle.setModelAllowed(modelWeightsHash, true)).wait();
    modelAllowed = true;
    console.log("Allow-listed live model:", modelWeightsHash);
  } catch (e) {
    console.warn("Could not reach ML service for model hash — allow-list it in the Regulator tab.");
  }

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
  const root = path.join(__dirname, "..", "..");
  fs.writeFileSync(
    path.join(root, "frontend", "src", "generated", "addresses.json"),
    JSON.stringify(addresses, null, 2) + "\n"
  );

  const env = [
    `RPC_URL=http://127.0.0.1:8545`,
    `ORACLE_PRIVATE_KEY=${RELAYER_PK}`,
    `VERIFICATION_ORACLE_ADDRESS=${addresses.VerificationOracle}`,
    `EVIDENCE_REGISTRY_ADDRESS=${addresses.EvidenceRegistry}`,
    `PROJECT_REGISTRY_ADDRESS=${addresses.ProjectRegistry}`,
    `SERVICE_URL=${SERVICE_URL}`,
    "",
  ].join("\n");
  fs.writeFileSync(path.join(root, "relayer", ".env"), env);

  console.log("\nSetup complete.");
  console.log("  addresses -> frontend/src/generated/addresses.json");
  console.log("  relayer   -> relayer/.env (ORACLE = account #1)");
  console.log("  model allow-listed:", modelAllowed);
  console.log("\nMetaMask: import account #0 private key");
  console.log("  0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80");
  console.log("  network RPC http://127.0.0.1:8545, chainId 31337");
}

main().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
