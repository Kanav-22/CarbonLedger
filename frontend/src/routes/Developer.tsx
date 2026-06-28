import { useState } from "react";
import { useWriteContract } from "wagmi";
import { keccak256, toBytes, sha256, concat } from "viem";
import { CONTRACTS } from "../lib/contracts";

const EvidenceType = { PDD: 0, Polygon: 1 };

function hashOf(s: string): `0x${string}` {
  return keccak256(toBytes(s));
}

export function Developer() {
  const { writeContract, isPending } = useWriteContract();
  const [registryRef, setRegistryRef] = useState("VCS-844");
  const [pddText, setPddText] = useState("pdd-content");
  const [polyText, setPolyText] = useState("polygon-geojson");
  const [projectId, setProjectId] = useState("1");
  const [amount, setAmount] = useState("100000");

  const pddHash = hashOf(pddText);
  const polygonHash = hashOf(polyText);
  const bundleHash = sha256(concat([pddHash, polygonHash]));

  return (
    <section>
      <h2>Project developer</h2>

      <div className="card">
        <h3>1. Register project</h3>
        <label>Registry ref <input value={registryRef} onChange={(e) => setRegistryRef(e.target.value)} /></label>
        <label>PDD content <input value={pddText} onChange={(e) => setPddText(e.target.value)} /></label>
        <label>Polygon content <input value={polyText} onChange={(e) => setPolyText(e.target.value)} /></label>
        <button
          disabled={isPending}
          onClick={() =>
            writeContract({
              ...CONTRACTS.ProjectRegistry,
              functionName: "registerProject",
              args: [registryRef, pddHash, polygonHash],
            })
          }
        >
          Register
        </button>
      </div>

      <div className="card">
        <h3>2. Anchor evidence &amp; request verification</h3>
        <label>Project ID <input value={projectId} onChange={(e) => setProjectId(e.target.value.replace(/\D/g, ""))} /></label>
        <button
          disabled={isPending}
          onClick={() =>
            writeContract({
              ...CONTRACTS.EvidenceRegistry,
              functionName: "addEvidence",
              args: [BigInt(projectId), EvidenceType.PDD, pddHash, "ipfs://pdd"],
            })
          }
        >
          Anchor PDD
        </button>
        <button
          disabled={isPending}
          onClick={() =>
            writeContract({
              ...CONTRACTS.EvidenceRegistry,
              functionName: "addEvidence",
              args: [BigInt(projectId), EvidenceType.Polygon, polygonHash, "ipfs://polygon"],
            })
          }
        >
          Anchor polygon
        </button>
        <button
          disabled={isPending}
          onClick={() =>
            writeContract({
              ...CONTRACTS.VerificationOracle,
              functionName: "requestVerification",
              args: [BigInt(projectId), bundleHash],
            })
          }
        >
          Request verification
        </button>
        <p className="muted">Input bundle hash: <code>{bundleHash}</code></p>
      </div>

      <div className="card">
        <h3>3. Issue credits (capped to observed reality)</h3>
        <label>Amount <input value={amount} onChange={(e) => setAmount(e.target.value.replace(/\D/g, ""))} /></label>
        <button
          disabled={isPending}
          onClick={() =>
            writeContract({
              ...CONTRACTS.IssuanceGate,
              functionName: "requestIssuance",
              args: [BigInt(projectId), 2019, BigInt(amount), "ipfs://token"],
            })
          }
        >
          Request issuance
        </button>
      </div>
    </section>
  );
}
