import { ethers } from "hardhat";
import { deployAll } from "./deployAll";

async function main() {
  const [admin] = await ethers.getSigners();
  console.log("Deploying Carbon Ledger with admin:", await admin.getAddress());

  const c = await deployAll(admin);

  console.log("\nDeployed addresses:");
  console.log("  RoleManager         ", await c.roleManager.getAddress());
  console.log("  ProjectRegistry     ", await c.projectRegistry.getAddress());
  console.log("  EvidenceRegistry    ", await c.evidenceRegistry.getAddress());
  console.log("  CarbonCredit1155    ", await c.credit.getAddress());
  console.log("  VerificationRegistry", await c.verificationRegistry.getAddress());
  console.log("  AlwaysTrueVerifier  ", await c.verifier.getAddress());
  console.log("  VerificationOracle  ", await c.oracle.getAddress());
  console.log("  IssuanceGate        ", await c.gate.getAddress());
  console.log("  MonitoringRegistry  ", await c.monitoring.getAddress());
}

main().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
