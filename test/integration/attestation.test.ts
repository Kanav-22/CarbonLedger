import { expect } from "chai";
import { ethers } from "hardhat";
import { loadFixture } from "@nomicfoundation/hardhat-toolbox/network-helpers";
import { deployAll } from "../../scripts/deploy/deployAll";

const Grade = { Pending: 0, A: 1, B: 2, C: 3, D: 4, Rejected: 5 } as const;
const SCALE = 10000n;

function makeReport(o: Partial<Record<string, bigint | number | string>> = {}) {
  return {
    areaDeltaBps: 0n, threatOverstatementX: SCALE, creditInflationX: SCALE, avoidedDeltaBps: 0n,
    baselineForestFractionBps: 8000n, confidenceBps: 9000n, grade: Grade.C,
    reportCid: "ipfs://r", reportHash: ethers.id("r"),
    modelWeightsHash: ethers.ZeroHash, inputDataHash: ethers.ZeroHash, timestamp: 0, ...o,
  };
}

// The enclave/attester signs the eth-prefixed hash of the oracle's publicInputs (reportHash, grade).
async function signAttestation(attester: any, reportHash: string, grade: number) {
  const h = ethers.solidityPackedKeccak256(["uint256", "uint256"], [BigInt(reportHash), BigInt(grade)]);
  return attester.signMessage(ethers.getBytes(h));
}

describe("AttestationVerifier (confidential-computing path)", () => {
  async function fixture() {
    const [admin, developer, v1, attester, outsider] = await ethers.getSigners();
    const c = await deployAll(admin);
    await c.roleManager.grantRole(await c.roleManager.PROJECT_DEVELOPER_ROLE(), developer.address);
    await c.roleManager.grantRole(await c.roleManager.ORACLE_ROLE(), v1.address);
    await c.oracle.connect(admin).setQuorum(1);
    const model = ethers.id("model-v1");
    await c.oracle.connect(admin).setModelAllowed(model, true);

    const AV = await ethers.getContractFactory("AttestationVerifier");
    const av = await AV.deploy(attester.address);
    await c.oracle.connect(admin).setProofVerifier(await av.getAddress());

    const pdd = ethers.id("pdd"), poly = ethers.id("poly");
    await c.projectRegistry.connect(developer).registerProject("VCS-1", pdd, poly);
    const bundle = ethers.id("bundle");
    const rec = await (await c.oracle.connect(developer).requestVerification(1n, bundle)).wait();
    const requestId = rec!.logs
      .map((l) => { try { return c.oracle.interface.parseLog(l as any); } catch { return null; } })
      .find((e) => e?.name === "VerificationRequested")!.args.requestId as string;

    return { ...c, admin, developer, v1, attester, outsider, model, bundle, requestId, av };
  }

  it("finalizes with a valid attester signature", async () => {
    const f = await loadFixture(fixture);
    const report = makeReport();
    const sig = await signAttestation(f.attester, report.reportHash, report.grade as number);
    await f.oracle.connect(f.v1).submitAttestation(f.requestId, report, f.model, f.bundle, sig);
    expect(await f.verificationRegistry.hasVerification(1n)).to.equal(true);
    expect(await f.verificationRegistry.latestGrade(1n)).to.equal(Grade.C);
  });

  it("reverts ProofRejected for a signature from a non-attester", async () => {
    const f = await loadFixture(fixture);
    const report = makeReport();
    const sig = await signAttestation(f.outsider, report.reportHash, report.grade as number);
    await expect(
      f.oracle.connect(f.v1).submitAttestation(f.requestId, report, f.model, f.bundle, sig)
    ).to.be.revertedWithCustomError(f.oracle, "ProofRejected");
    expect(await f.verificationRegistry.hasVerification(1n)).to.equal(false);
  });

  it("reverts ProofRejected when the signature covers a different grade", async () => {
    const f = await loadFixture(fixture);
    const report = makeReport({ grade: Grade.C });
    // attester signed grade A, but the submitted report is grade C -> digest mismatch
    const sig = await signAttestation(f.attester, report.reportHash, Grade.A);
    await expect(
      f.oracle.connect(f.v1).submitAttestation(f.requestId, report, f.model, f.bundle, sig)
    ).to.be.revertedWithCustomError(f.oracle, "ProofRejected");
  });

  it("verify() returns true only for the trusted attester digest", async () => {
    const f = await loadFixture(fixture);
    const publicInputs = [BigInt(ethers.id("r")), BigInt(Grade.C)];
    const digestPreimage = ethers.solidityPackedKeccak256(["uint256", "uint256"], publicInputs);
    const sig = await f.attester.signMessage(ethers.getBytes(digestPreimage));
    expect(await f.av.verify(sig, publicInputs)).to.equal(true);
    const badSig = await f.outsider.signMessage(ethers.getBytes(digestPreimage));
    expect(await f.av.verify(badSig, publicInputs)).to.equal(false);
  });
});
