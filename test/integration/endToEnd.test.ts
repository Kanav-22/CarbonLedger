import { expect } from "chai";
import { ethers } from "hardhat";
import { loadFixture } from "@nomicfoundation/hardhat-toolbox/network-helpers";
import { deployAll } from "../../scripts/deploy/deployAll";

// Grade enum mirror (see DiscrepancyTypes.Grade)
const Grade = { Pending: 0, A: 1, B: 2, C: 3, D: 4, Rejected: 5 } as const;
const SCALE = 10000n;

// Build a DiscrepancyReport struct tuple for the contract call.
function makeReport(overrides: Partial<Record<string, bigint | number | string>> = {}) {
  return {
    areaDeltaBps: 0n,
    threatOverstatementX: SCALE,
    creditInflationX: SCALE,
    avoidedDeltaBps: 0n,
    baselineForestFractionBps: 8000n,
    confidenceBps: 9000n,
    grade: Grade.A,
    reportCid: "ipfs://report",
    reportHash: ethers.id("report"),
    modelWeightsHash: ethers.ZeroHash, // overwritten by oracle
    inputDataHash: ethers.ZeroHash, // overwritten by oracle
    timestamp: 0,
    ...overrides,
  };
}

describe("Carbon Ledger — end to end", () => {
  async function fixture() {
    const [admin, developer, auditor, oracleRelayer, buyer] = await ethers.getSigners();
    const c = await deployAll(admin);

    // Onboard operational roles (regulator = admin).
    await c.roleManager.connect(admin).grantRole(await c.roleManager.PROJECT_DEVELOPER_ROLE(), developer.address);
    await c.roleManager.connect(admin).grantRole(await c.roleManager.AUDITOR_ROLE(), auditor.address);
    await c.roleManager.connect(admin).grantRole(await c.roleManager.ORACLE_ROLE(), oracleRelayer.address);

    return { ...c, admin, developer, auditor, oracleRelayer, buyer };
  }

  async function registerAndVerify(
    f: Awaited<ReturnType<typeof fixture>>,
    reportOverrides: Partial<Record<string, bigint | number | string>> = {}
  ) {
    const { projectRegistry, evidenceRegistry, oracle, verificationRegistry, admin, developer, oracleRelayer } = f;

    // Register project
    const pddHash = ethers.id("pdd");
    const polygonHash = ethers.id("polygon");
    await projectRegistry.connect(developer).registerProject("VCS-844", pddHash, polygonHash);
    const projectId = 1n;

    // Anchor evidence
    await evidenceRegistry.connect(developer).addEvidence(projectId, 0, pddHash, "ipfs://pdd");
    await evidenceRegistry.connect(developer).addEvidence(projectId, 1, polygonHash, "ipfs://polygon");

    // Allow the model hash that the relayer will submit
    const modelHash = ethers.id("model-v1");
    await oracle.connect(admin).setModelAllowed(modelHash, true);

    // Request verification, bind to an input bundle hash
    const inputBundleHash = ethers.id("input-bundle");
    const reqTx = await oracle.connect(developer).requestVerification(projectId, inputBundleHash);
    const reqReceipt = await reqTx.wait();
    const reqEvent = reqReceipt!.logs
      .map((l) => {
        try {
          return oracle.interface.parseLog(l as any);
        } catch {
          return null;
        }
      })
      .find((e) => e?.name === "VerificationRequested");
    const requestId = reqEvent!.args.requestId as string;

    // Relayer fulfills
    const report = makeReport(reportOverrides);
    await oracle
      .connect(oracleRelayer)
      .fulfillVerification(requestId, report, modelHash, inputBundleHash, "0x");

    return { projectId, modelHash, inputBundleHash };
  }

  it("registers, verifies, and records an interpretable on-chain report", async () => {
    const f = await loadFixture(fixture);
    const { projectId } = await registerAndVerify(f, { grade: Grade.B, creditInflationX: SCALE });

    expect(await f.verificationRegistry.hasVerification(projectId)).to.equal(true);
    const latest = await f.verificationRegistry.getLatest(projectId);
    expect(latest.grade).to.equal(Grade.B);
    expect(latest.modelWeightsHash).to.equal(f.modelHash ?? ethers.id("model-v1"));
    expect(latest.timestamp).to.be.greaterThan(0n);
  });

  it("caps issuance to observed reality when credits are inflated", async () => {
    const f = await loadFixture(fixture);
    // creditInflationX = 2.0x => claimed double the observed => amount halved.
    const { projectId } = await registerAndVerify(f, { grade: Grade.B, creditInflationX: 2n * SCALE });

    const requested = 100000n;
    const [preview] = await f.gate.previewIssuance(projectId, requested);
    expect(preview).to.equal(50000n);

    await f.gate.connect(f.developer).requestIssuance(projectId, 2019, requested, "ipfs://token");
    const tokenId = await f.credit.tokenIdFor(projectId, 2019);
    expect(await f.credit.balanceOf(f.developer.address, tokenId)).to.equal(50000n);
  });

  it("blocks issuance for a rejected grade and requires auditor co-sign for grade C", async () => {
    const f = await loadFixture(fixture);

    // Grade D -> blocked
    await registerAndVerify(f, { grade: Grade.D });
    await expect(
      f.gate.connect(f.developer).requestIssuance(1n, 2019, 1000n, "ipfs://t")
    ).to.be.revertedWithCustomError(f.gate, "GradeBlocked");
  });

  it("requires auditor approval for grade C, then allows issuance", async () => {
    const f = await loadFixture(fixture);
    const { projectId } = await registerAndVerify(f, { grade: Grade.C, creditInflationX: SCALE });

    await expect(
      f.gate.connect(f.developer).requestIssuance(projectId, 2019, 1000n, "ipfs://t")
    ).to.be.revertedWithCustomError(f.gate, "NeedsAuditorApproval");

    await f.gate.connect(f.auditor).auditorApprove(projectId);
    await f.gate.connect(f.developer).requestIssuance(projectId, 2019, 1000n, "ipfs://t");
    const tokenId = await f.credit.tokenIdFor(projectId, 2019);
    expect(await f.credit.balanceOf(f.developer.address, tokenId)).to.equal(1000n);
  });

  it("supports transfer and retirement with an audit trail", async () => {
    const f = await loadFixture(fixture);
    const { projectId } = await registerAndVerify(f, { grade: Grade.A, creditInflationX: SCALE });
    await f.gate.connect(f.developer).requestIssuance(projectId, 2019, 1000n, "ipfs://t");
    const tokenId = await f.credit.tokenIdFor(projectId, 2019);

    // transfer to buyer
    await f.credit.connect(f.developer).safeTransferFrom(f.developer.address, f.buyer.address, tokenId, 400n, "0x");
    expect(await f.credit.balanceOf(f.buyer.address, tokenId)).to.equal(400n);

    // retire
    await f.credit.connect(f.buyer).retire(tokenId, 400n, f.buyer.address, "offsetting 2024 flights");
    expect(await f.credit.balanceOf(f.buyer.address, tokenId)).to.equal(0n);
    expect(await f.credit.totalRetired(tokenId)).to.equal(400n);
    const retirements = await f.credit.retirementsOf(tokenId);
    expect(retirements.length).to.equal(1);
    expect(retirements[0].note).to.equal("offsetting 2024 flights");
  });

  it("freezes credits on a reversal and blocks further movement", async () => {
    const f = await loadFixture(fixture);
    const { projectId } = await registerAndVerify(f, { grade: Grade.A, creditInflationX: SCALE });
    await f.gate.connect(f.developer).requestIssuance(projectId, 2019, 1000n, "ipfs://t");
    const tokenId = await f.credit.tokenIdFor(projectId, 2019);

    // Monitor (admin holds via regulator) records a reversal and flags it.
    await f.monitoring.connect(f.admin).flagReversal(projectId, 2019, 5000n, "fire detected");
    expect(await f.credit.isFrozen(tokenId)).to.equal(true);

    await expect(
      f.credit.connect(f.developer).safeTransferFrom(f.developer.address, f.buyer.address, tokenId, 1n, "0x")
    ).to.be.revertedWithCustomError(f.credit, "TokenFrozen");
  });

  it("rejects an oracle verdict with a non-allowlisted model hash", async () => {
    const f = await loadFixture(fixture);
    const { projectRegistry, evidenceRegistry, oracle, developer } = f;
    const pddHash = ethers.id("pdd");
    await projectRegistry.connect(developer).registerProject("VCS-999", pddHash, ethers.id("poly"));
    const inputBundleHash = ethers.id("bundle");
    const reqTx = await oracle.connect(developer).requestVerification(1n, inputBundleHash);
    const rec = await reqTx.wait();
    const ev = rec!.logs
      .map((l) => {
        try {
          return oracle.interface.parseLog(l as any);
        } catch {
          return null;
        }
      })
      .find((e) => e?.name === "VerificationRequested");
    const requestId = ev!.args.requestId as string;

    const badModel = ethers.id("evil-model");
    await expect(
      oracle.connect(f.oracleRelayer).fulfillVerification(requestId, makeReport(), badModel, inputBundleHash, "0x")
    ).to.be.revertedWithCustomError(oracle, "ModelNotAllowed");
  });
});
