import { useState } from "react";
import { useWriteContract } from "wagmi";
import { CONTRACTS } from "../lib/contracts";

export function Auditor() {
  const { writeContract, isPending } = useWriteContract();
  const [projectId, setProjectId] = useState("1");

  return (
    <section>
      <h2>Auditor</h2>
      <div className="card">
        <h3>Co-sign a borderline (grade C) project</h3>
        <p className="muted">
          Review the discrepancy report in the explorer, then co-sign if the material over-crediting
          is justified. Grade A/B issue automatically; D/Rejected are blocked.
        </p>
        <label>Project ID <input value={projectId} onChange={(e) => setProjectId(e.target.value.replace(/\D/g, ""))} /></label>
        <button
          disabled={isPending}
          onClick={() =>
            writeContract({
              ...CONTRACTS.IssuanceGate,
              functionName: "auditorApprove",
              args: [BigInt(projectId)],
            })
          }
        >
          Approve issuance
        </button>
      </div>
    </section>
  );
}
