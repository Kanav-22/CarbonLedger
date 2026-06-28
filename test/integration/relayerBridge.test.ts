import { expect } from "chai";
import { ethers } from "hardhat";
import { loadFixture } from "@nomicfoundation/hardhat-toolbox/network-helpers";
import { deployAll } from "../../scripts/deploy/deployAll";
import { inputBundleHash, toReportStruct, PackedReport } from "../../relayer/src/bridge";

const EvidenceType = { PDD: 0, Polygon: 1 };
const SCALE = 10000;

// Canned ML-service output for the GreenAcres over-credited case.
function greenAcresPacked(modelHash: string, inputHash: string): PackedReport {
  return {
    areaDeltaBps: Math.round(0.54 * SCALE),
    threatOverstatementX: 4 * SCALE,
    creditInflationX: 999 * SCALE,
    avoidedDeltaBps: 1 * SCALE,
    baselineForestFractionBps: Math.round(0.5 * SCALE),
    confidenceBps: Math.round(0.9 * SCALE),
    grade: 5, // Rejected
    reportCid: "ipfs://report/VCS-GreenAcres",
    reportHash: ethers.id("greenacres-report"),
    modelWeightsHash: modelHash,
    inputDataHash: inputHash,
    timestamp: 0,
  };
}

describe("Trust bridge (relayer helpers + oracle)", () => {
  async function fixture() {
    const [admin, developer, oracleRelayer] = await ethers.getSigners();
    const c = await deployAll(admin);
    await c.roleManager.connect(admin).grantRole(await c.roleManager.PROJECT_DEVELOPER_ROLE(), developer.address);
    await c.roleManager.connect(admin).grantRole(await c.roleManager.ORACLE_ROLE(), oracleRelayer.address);
    return { ...c, admin, developer, oracleRelayer };
  }

  it("relayer inputBundleHash matches the Python service hash (cross-language)", () => {
    const pdd = "0x" + "11".repeat(32);
    const poly = "0x" + "22".repeat(32);
    // Value produced by ml/common/hashing.py::input_bundle_hash for the same inputs.
    expect(inputBundleHash(pdd, poly)).to.equal(
      "0x5189c77d29fe5d546a045ec46986852785fea5c13ac7da9c115ff5fb6edf817c"
    );
  });

  it("fulfills via the bridge helper and records the verdict on-chain", async () => {
    const f = await loadFixture(fixture);
    const pddHash = ethers.id("greenacres-pdd");
    const polygonHash = ethers.id("greenacres-polygon");

    await f.projectRegistry.connect(f.developer).registerProject("VCS-GreenAcres", pddHash, polygonHash);
    const projectId = 1n;
    await f.evidenceRegistry.connect(f.developer).addEvidence(projectId, EvidenceType.PDD, pddHash, "ipfs://pdd");
    await f.evidenceRegistry.connect(f.developer).addEvidence(projectId, EvidenceType.Polygon, polygonHash, "ipfs://poly");

    // Requester binds to the hash the relayer will independently recompute.
    const bundleHash = inputBundleHash(pddHash, polygonHash);
    const reqTx = await f.oracle.connect(f.developer).requestVerification(projectId, bundleHash);
    const rec = await reqTx.wait();
    const requestId = rec!.logs
      .map((l) => {
        try {
          return f.oracle.interface.parseLog(l as any);
        } catch {
          return null;
        }
      })
      .find((e) => e?.name === "VerificationRequested")!.args.requestId as string;

    // Allow the committed model.
    const modelHash = ethers.id("carbonledger-models-v1");
    await f.oracle.connect(f.admin).setModelAllowed(modelHash, true);

    // Relayer builds the struct from the (canned) service response and submits.
    const packed = greenAcresPacked(modelHash, bundleHash);
    await f.oracle
      .connect(f.oracleRelayer)
      .fulfillVerification(requestId, toReportStruct(packed), modelHash, bundleHash, "0x");

    expect(await f.verificationRegistry.hasVerification(projectId)).to.equal(true);
    const latest = await f.verificationRegistry.getLatest(projectId);
    expect(latest.grade).to.equal(5);
    expect(latest.creditInflationX).to.equal(BigInt(999 * SCALE));
    expect(latest.modelWeightsHash).to.equal(modelHash);

    // Such a project is blocked at the gate.
    await expect(
      f.gate.connect(f.developer).requestIssuance(projectId, 2019, 1000n, "ipfs://t")
    ).to.be.revertedWithCustomError(f.gate, "GradeBlocked");
  });

  it("rejects a verdict whose input hash does not match the request binding", async () => {
    const f = await loadFixture(fixture);
    const pddHash = ethers.id("pdd2");
    const polygonHash = ethers.id("poly2");
    await f.projectRegistry.connect(f.developer).registerProject("VCS-2", pddHash, polygonHash);
    const projectId = 1n;
    const bundleHash = inputBundleHash(pddHash, polygonHash);
    const reqTx = await f.oracle.connect(f.developer).requestVerification(projectId, bundleHash);
    const rec = await reqTx.wait();
    const requestId = rec!.logs
      .map((l) => {
        try {
          return f.oracle.interface.parseLog(l as any);
        } catch {
          return null;
        }
      })
      .find((e) => e?.name === "VerificationRequested")!.args.requestId as string;

    const modelHash = ethers.id("carbonledger-models-v1");
    await f.oracle.connect(f.admin).setModelAllowed(modelHash, true);

    const wrongHash = ethers.id("tampered-inputs");
    const packed = greenAcresPacked(modelHash, wrongHash);
    await expect(
      f.oracle.connect(f.oracleRelayer).fulfillVerification(requestId, toReportStruct(packed), modelHash, wrongHash, "0x")
    ).to.be.revertedWithCustomError(f.oracle, "InputHashMismatch");
  });
});
