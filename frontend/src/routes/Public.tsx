import { useState } from "react";
import { useReadContract } from "wagmi";
import { CONTRACTS, STATUS_LABELS, CHAIN_ID } from "../lib/contracts";
import { ReportView, OnChainReport } from "../components/ReportView";

export function Public() {
  const [projectId, setProjectId] = useState("1");
  const id = BigInt(projectId || "0");

  const { data: nextId } = useReadContract({
    ...CONTRACTS.ProjectRegistry,
    functionName: "nextProjectId",
    chainId: CHAIN_ID,
  });

  const { data: project, error: projectError } = useReadContract({
    ...CONTRACTS.ProjectRegistry,
    functionName: "getProject",
    args: [id],
    chainId: CHAIN_ID,
    query: { enabled: id > 0n },
  });

  const { data: hasVerif } = useReadContract({
    ...CONTRACTS.VerificationRegistry,
    functionName: "hasVerification",
    args: [id],
    chainId: CHAIN_ID,
    query: { enabled: id > 0n },
  });

  const { data: report } = useReadContract({
    ...CONTRACTS.VerificationRegistry,
    functionName: "getLatest",
    args: [id],
    chainId: CHAIN_ID,
    query: { enabled: id > 0n && Boolean(hasVerif) },
  });

  const p = project as any;
  return (
    <section>
      <h2>Project explorer</h2>
      <p className="muted">
        {nextId ? `${Number(nextId) - 1} project(s) registered.` : "Connect to a network with the contracts deployed."}
      </p>
      <label>
        Project ID:{" "}
        <input value={projectId} onChange={(e) => setProjectId(e.target.value.replace(/\D/g, ""))} />
      </label>

      {projectError && <p className="muted">No project with that ID.</p>}
      {p && (
        <div className="card">
          <h3>{p.registryRef}</h3>
          <p>Developer: <code>{p.developer}</code></p>
          <p>Status: <strong>{STATUS_LABELS[Number(p.status)]}</strong></p>
          <p>PDD hash: <code>{p.pddHash}</code></p>
          <p>Polygon hash: <code>{p.polygonHash}</code></p>
        </div>
      )}

      <h3>Verification report</h3>
      <ReportView report={report as unknown as OnChainReport} />
    </section>
  );
}
