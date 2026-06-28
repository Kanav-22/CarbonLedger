import { useState, useEffect } from "react";
import { useReadContract } from "wagmi";
import { CONTRACTS, STATUS_LABELS, CHAIN_ID } from "../lib/contracts";
import { ReportView, OnChainReport } from "../components/ReportView";
import { getSnapshot } from "../lib/service";

export function Public() {
  const [projectId, setProjectId] = useState("1");
  const id = BigInt(projectId || "0");

  const { data: nextId } = useReadContract({
    ...CONTRACTS.ProjectRegistry, functionName: "nextProjectId", chainId: CHAIN_ID,
  });
  const { data: project, error: projectError } = useReadContract({
    ...CONTRACTS.ProjectRegistry, functionName: "getProject", args: [id], chainId: CHAIN_ID,
    query: { enabled: id > 0n },
  });
  const { data: hasVerif } = useReadContract({
    ...CONTRACTS.VerificationRegistry, functionName: "hasVerification", args: [id], chainId: CHAIN_ID,
    query: { enabled: id > 0n },
  });
  const { data: report } = useReadContract({
    ...CONTRACTS.VerificationRegistry, functionName: "getLatest", args: [id], chainId: CHAIN_ID,
    query: { enabled: id > 0n && Boolean(hasVerif) },
  });

  const p = project as any;
  const count = nextId ? Number(nextId) - 1 : 0;

  const [snap, setSnap] = useState<string | null>(null);
  const [snapLoading, setSnapLoading] = useState(false);
  useEffect(() => {
    setSnap(null);
    if (!p?.registryRef) return;
    setSnapLoading(true);
    getSnapshot(p.registryRef).then((u) => { setSnap(u); setSnapLoading(false); });
  }, [p?.registryRef]);

  return (
    <section>
      <div className="hero">
        <h1>Project explorer</h1>
        <p>
          Every credit's provenance — the project's claims, the satellite-measured reality, and the
          verdict — recorded immutably on-chain and open to anyone.
        </p>
      </div>

      <div className="card">
        <div className="row" style={{ alignItems: "center", justifyContent: "space-between" }}>
          <label style={{ margin: 0 }}>
            Project ID
            <input style={{ maxWidth: 160 }} value={projectId}
              onChange={(e) => setProjectId(e.target.value.replace(/\D/g, ""))} />
          </label>
          <span className="status-pill">
            <span className="dot ok" /> {count} project{count === 1 ? "" : "s"} on-chain
          </span>
        </div>

        {projectError && id > 0n && <p className="muted" style={{ marginTop: "1rem" }}>No project with that ID.</p>}
        {p && (
          <div style={{ marginTop: "1.1rem" }}>
            <div style={{ display: "flex", alignItems: "center", gap: "0.75rem", flexWrap: "wrap" }}>
              <h3 style={{ margin: 0 }}>{p.registryRef}</h3>
              <span className="status-pill">{STATUS_LABELS[Number(p.status)]}</span>
            </div>
            <div style={{ display: "flex", gap: "1.25rem", flexWrap: "wrap", marginTop: "0.9rem" }}>
              <dl className="kv" style={{ flex: "1 1 300px" }}>
                <dt>Developer</dt><dd><code>{p.developer}</code></dd>
                <dt>PDD hash</dt><dd><code>{p.pddHash.slice(0, 26)}…</code></dd>
                <dt>Boundary hash</dt><dd><code>{p.polygonHash.slice(0, 26)}…</code></dd>
              </dl>
              <figure style={{ margin: 0, flex: "0 0 auto" }}>
                {snap ? (
                  <img
                    src={snap}
                    alt="Sentinel-2 satellite view of the project area"
                    style={{ width: 260, height: "auto", borderRadius: "10px", border: "1px solid var(--border)" }}
                  />
                ) : (
                  <div style={{ width: 260, height: 180, borderRadius: 10, border: "1px solid var(--border)",
                    display: "grid", placeItems: "center", color: "var(--faint)", fontSize: "0.8rem" }}>
                    {snapLoading ? "Loading satellite view…" : "No satellite view"}
                  </div>
                )}
                <figcaption className="faint" style={{ marginTop: "0.35rem", textAlign: "center" }}>
                  Sentinel-2 · boundary in red
                </figcaption>
              </figure>
            </div>
          </div>
        )}
      </div>

      <div className="section-title">Verification report</div>
      <ReportView report={report as unknown as OnChainReport} />
    </section>
  );
}
