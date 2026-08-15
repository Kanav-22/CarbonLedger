// Grant AUDITOR_ROLE to a signer on the local chain so the auditor route of the
// dApp can be exercised end-to-end (the seed script only wires developer + oracle).
//
//   npx hardhat run scripts/seed/grantAuditor.ts --network localhost
//
// Optional: AUDITOR_INDEX picks which Hardhat signer receives the role (default 3).
import { ethers } from "hardhat";
import * as fs from "fs";
import * as path from "path";

async function main() {
  const addrPath = path.join(__dirname, "..", "..", "frontend", "src", "generated", "addresses.json");
  const addrs = JSON.parse(fs.readFileSync(addrPath, "utf8"));

  const signers = await ethers.getSigners();
  const idx = Number(process.env.AUDITOR_INDEX ?? "3");
  const auditor = signers[idx];

  const roleManager = await ethers.getContractAt("RoleManager", addrs.RoleManager);
  const role = await roleManager.AUDITOR_ROLE();

  if (await roleManager.hasRole(role, auditor.address)) {
    console.log(`Auditor role already held by signer #${idx} (${auditor.address})`);
    return;
  }

  const tx = await roleManager.grantRole(role, auditor.address);
  await tx.wait();
  console.log(`Granted AUDITOR_ROLE to signer #${idx} (${auditor.address})`);
}

main().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
