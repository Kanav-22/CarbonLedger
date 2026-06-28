import { ethers } from "hardhat";
import type { Signer } from "ethers";

/**
 * Deploys the full Carbon Ledger contract suite and performs the regulator-governed wiring.
 * The `admin` signer becomes DEFAULT_ADMIN_ROLE + REGULATOR_ROLE.
 *
 * Returns all contract instances. Role grants to specific operational accounts (developer,
 * auditor, oracle relayer) are left to the caller, except MONITOR_ROLE for the monitoring
 * contract which must be wired here so it can freeze credits.
 */
export async function deployAll(admin: Signer) {
  const adminAddr = await admin.getAddress();

  const RoleManager = await ethers.getContractFactory("RoleManager", admin);
  const roleManager = await RoleManager.deploy(adminAddr);
  await roleManager.waitForDeployment();

  const ProjectRegistry = await ethers.getContractFactory("ProjectRegistry", admin);
  const projectRegistry = await ProjectRegistry.deploy(await roleManager.getAddress());
  await projectRegistry.waitForDeployment();

  const EvidenceRegistry = await ethers.getContractFactory("EvidenceRegistry", admin);
  const evidenceRegistry = await EvidenceRegistry.deploy(
    await roleManager.getAddress(),
    await projectRegistry.getAddress()
  );
  await evidenceRegistry.waitForDeployment();

  const CarbonCredit1155 = await ethers.getContractFactory("CarbonCredit1155", admin);
  const credit = await CarbonCredit1155.deploy(await roleManager.getAddress(), "ipfs://carbonledger/");
  await credit.waitForDeployment();

  const VerificationRegistry = await ethers.getContractFactory("VerificationRegistry", admin);
  const verificationRegistry = await VerificationRegistry.deploy(await roleManager.getAddress());
  await verificationRegistry.waitForDeployment();

  const AlwaysTrueVerifier = await ethers.getContractFactory("AlwaysTrueVerifier", admin);
  const verifier = await AlwaysTrueVerifier.deploy();
  await verifier.waitForDeployment();

  const VerificationOracle = await ethers.getContractFactory("VerificationOracle", admin);
  const oracle = await VerificationOracle.deploy(
    await roleManager.getAddress(),
    await verificationRegistry.getAddress(),
    await projectRegistry.getAddress()
  );
  await oracle.waitForDeployment();

  const IssuanceGate = await ethers.getContractFactory("IssuanceGate", admin);
  const gate = await IssuanceGate.deploy(
    await roleManager.getAddress(),
    await verificationRegistry.getAddress(),
    await projectRegistry.getAddress(),
    await credit.getAddress()
  );
  await gate.waitForDeployment();

  const MonitoringRegistry = await ethers.getContractFactory("MonitoringRegistry", admin);
  const monitoring = await MonitoringRegistry.deploy(
    await roleManager.getAddress(),
    await projectRegistry.getAddress(),
    await credit.getAddress()
  );
  await monitoring.waitForDeployment();

  // ---- Regulator-governed wiring ----
  await (await verificationRegistry.connect(admin).setOracle(await oracle.getAddress())).wait();
  await (await credit.connect(admin).setIssuanceGate(await gate.getAddress())).wait();

  // Authorize status writers (advance project lifecycle).
  await (await projectRegistry.connect(admin).setStatusWriter(await oracle.getAddress(), true)).wait();
  await (await projectRegistry.connect(admin).setStatusWriter(await gate.getAddress(), true)).wait();
  await (await projectRegistry.connect(admin).setStatusWriter(await monitoring.getAddress(), true)).wait();

  // Monitoring contract must hold MONITOR_ROLE to freeze credits on reversal.
  const MONITOR_ROLE = await roleManager.MONITOR_ROLE();
  await (await roleManager.connect(admin).grantRole(MONITOR_ROLE, await monitoring.getAddress())).wait();

  return {
    roleManager,
    projectRegistry,
    evidenceRegistry,
    credit,
    verificationRegistry,
    verifier,
    oracle,
    gate,
    monitoring,
  };
}
