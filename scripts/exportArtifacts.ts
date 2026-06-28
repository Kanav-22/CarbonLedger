/**
 * Export contract ABIs (and an addresses placeholder) into the frontend so the dApp stays in
 * sync with the compiled contracts. Run after `hardhat compile`:  npx hardhat run scripts/exportArtifacts.ts
 */
import { artifacts } from "hardhat";
import * as fs from "fs";
import * as path from "path";

const CONTRACTS = [
  "RoleManager",
  "ProjectRegistry",
  "EvidenceRegistry",
  "CarbonCredit1155",
  "VerificationRegistry",
  "VerificationOracle",
  "IssuanceGate",
  "MonitoringRegistry",
];

async function main() {
  const outDir = path.join(__dirname, "..", "frontend", "src", "generated");
  fs.mkdirSync(outDir, { recursive: true });

  const abiEntries: string[] = [];
  for (const name of CONTRACTS) {
    const art = await artifacts.readArtifact(name);
    abiEntries.push(`export const ${name}ABI = ${JSON.stringify(art.abi)} as const;`);
  }
  fs.writeFileSync(path.join(outDir, "abis.ts"), abiEntries.join("\n\n") + "\n");

  const addrPath = path.join(outDir, "addresses.json");
  if (!fs.existsSync(addrPath)) {
    const empty = Object.fromEntries(CONTRACTS.map((c) => [c, ""]));
    fs.writeFileSync(addrPath, JSON.stringify(empty, null, 2) + "\n");
  }

  console.log(`Exported ${CONTRACTS.length} ABIs to ${outDir}`);
}

main().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
