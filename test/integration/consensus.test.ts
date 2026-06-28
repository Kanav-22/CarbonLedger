import { expect } from "chai";
import { ethers } from "hardhat";
import { loadFixture } from "@nomicfoundation/hardhat-toolbox/network-helpers";
import { deployAll } from "../../scripts/deploy/deployAll";

const Grade = { Pending: 0, A: 1, B: 2, C: 3, D: 4, Rejected: 5 } as const;
const SCALE = 10000n;

function makeReport(o: Partial<Record<string, bigint | number | string>> = {}) {
  return {
    areaDeltaBps: 0n, threatOverstatementX: SCALE, creditInflationX: SCALE, avoidedDeltaBps: 0n,
    baselineForestFractionBps: 8000n, confidenceBps: 9000n, grade: Grade.B,
    reportCid: "ipfs://r", reportHash: ethers.id("r"),
    modelWeightsHash: ethers.ZeroHash, inputDataHash: ethers.ZeroHash, timestamp: 0, ...o,
  };
}

describe("Verifier consensus (M-of-N)", () => {
  async function fixture() {
    const [admin, developer, v1, v2, v3] = await ethers.getSigners();
    const c = await deployAll(admin);
    await c.roleManager.grantRole(await c.roleManager.PROJECT_DEVELOPER_ROLE(), developer.address);
    for (const v of [v1, v2, v3]) {
      await c.roleManager.grantRole(await c.roleManager.ORACLE_ROLE(), v.address);
    }
    await c.oracle.connect(admin).setQuorum(2);
    const model = ethers.id("model-v1");
    await c.oracle.connect(admin).setModelAllowed(model, true);

    const pdd = ethers.id("pdd"), poly = ethers.id("poly");
    await c.projectRegistry.connect(developer).registerProject("VCS-1", pdd, poly);
    const bundle = ethers.id("bundle");
    const rec = await (await c.oracle.connect(developer).requestVerification(1n, bundle)).wait();
    const requestId = rec!.logs
      .map((l) => { try { return c.oracle.interface.parseLog(l as any); } catch { return null; } })
      .find((e) => e?.name === "VerificationRequested")!.args.requestId as string;

    return { ...c, admin, developer, v1, v2, v3, model, bundle, requestId };
  }

  it("does not finalize on a single attestation (quorum 2)", async () => {
    const f = await loadFixture(fixture);
    await f.oracle.connect(f.v1).submitAttestation(f.requestId, makeReport(), f.model, f.bundle, "0x");
    expect(await f.verificationRegistry.hasVerification(1n)).to.equal(false);
  });

  it("finalizes when two verifiers agree on the same verdict", async () => {
    const f = await loadFixture(fixture);
    const report = makeReport({ grade: Grade.C, creditInflationX: 2n * SCALE });
    await f.oracle.connect(f.v1).submitAttestation(f.requestId, report, f.model, f.bundle, "0x");
    await f.oracle.connect(f.v2).submitAttestation(f.requestId, report, f.model, f.bundle, "0x");
    expect(await f.verificationRegistry.hasVerification(1n)).to.equal(true);
    expect(await f.verificationRegistry.latestGrade(1n)).to.equal(Grade.C);
  });

  it("does NOT finalize when verifiers disagree", async () => {
    const f = await loadFixture(fixture);
    await f.oracle.connect(f.v1).submitAttestation(f.requestId, makeReport({ grade: Grade.A }), f.model, f.bundle, "0x");
    await f.oracle.connect(f.v2).submitAttestation(f.requestId, makeReport({ grade: Grade.Rejected }), f.model, f.bundle, "0x");
    // two attestations but different verdicts -> no quorum on any single digest
    expect(await f.verificationRegistry.hasVerification(1n)).to.equal(false);
  });

  it("rejects a verifier attesting twice", async () => {
    const f = await loadFixture(fixture);
    await f.oracle.connect(f.v1).submitAttestation(f.requestId, makeReport(), f.model, f.bundle, "0x");
    await expect(
      f.oracle.connect(f.v1).submitAttestation(f.requestId, makeReport(), f.model, f.bundle, "0x")
    ).to.be.revertedWithCustomError(f.oracle, "AlreadyAttested");
  });
});
