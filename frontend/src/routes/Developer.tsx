import { useState } from "react";
import { useWriteContract, usePublicClient } from "wagmi";
import { CONTRACTS } from "../lib/contracts";
import { resolveProject, ResolveResult } from "../lib/service";

const EvidenceType = { PDD: 0, Polygon: 1 };

export function Developer() {
  const { writeContractAsync } = useWriteContract();
  const publicClient = usePublicClient();

  const [registryRef, setRegistryRef] = useState("VCS-844");
  const [providerA, setProviderA] = useState("gee");
  const [providerB, setProviderB] = useState("ollama");
  const [resolved, setResolved] = useState<ResolveResult | null>(null);
  const [status, setStatus] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);

  const log = (s: string) => setStatus((p) => [...p, s]);

  async function runLiveVerification() {
    setStatus([]);
    setResolved(null);
    setBusy(true);
    try {
      log(`1/5 Fetching the OFFICIAL document + boundary for ${registryRef} from the registry…`);
      const rec = await resolveProject(registryRef, providerA, providerB);
      setResolved(rec);
      log("   ✓ authoritative inputs resolved (developer cannot alter these)");

      const nextId = (await publicClient!.readContract({
        ...CONTRACTS.ProjectRegistry,
        functionName: "nextProjectId",
      })) as bigint;
      const projectId = nextId;

      log(`2/5 Registering project on-chain (id ${projectId})…`);
      let hash = await writeContractAsync({
        ...CONTRACTS.ProjectRegistry,
        functionName: "registerProject",
        args: [registryRef, rec.pdd_hash, rec.polygon_hash],
      });
      await publicClient!.waitForTransactionReceipt({ hash });

      log("3/5 Anchoring authoritative evidence (PDD + boundary)…");
      hash = await writeContractAsync({
        ...CONTRACTS.EvidenceRegistry,
        functionName: "addEvidence",
        args: [projectId, EvidenceType.PDD, rec.pdd_hash, "ipfs://pdd"],
      });
      await publicClient!.waitForTransactionReceipt({ hash });
      hash = await writeContractAsync({
        ...CONTRACTS.EvidenceRegistry,
        functionName: "addEvidence",
        args: [projectId, EvidenceType.Polygon, rec.polygon_hash, "ipfs://polygon"],
      });
      await publicClient!.waitForTransactionReceipt({ hash });

      log("4/5 Requesting verification (relayer runs the real AI pipeline)…");
      hash = await writeContractAsync({
        ...CONTRACTS.VerificationOracle,
        functionName: "requestVerification",
        args: [projectId, rec.input_bundle_hash],
      });
      await publicClient!.waitForTransactionReceipt({ hash });

      log(`5/5 Done. Open the Explorer at Project ID ${projectId} in a few seconds for the verdict.`);
    } catch (e: any) {
      log(`Error: ${e?.shortMessage || e?.message || String(e)}`);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section>
      <h2>Project developer — verify by registry ID</h2>
      <p className="muted">
        You submit only the <strong>registry project ID</strong>. The system fetches the official
        document and boundary from the registry itself and audits those against satellite reality —
        you cannot choose what the satellite looks at. (Requires the ML service + relayer running and
        the regulator to have allow-listed the current model.)
      </p>

      <div className="card">
        <label>Registry project ID <input value={registryRef} onChange={(e) => setRegistryRef(e.target.value)} /></label>
        <div style={{ display: "flex", gap: "1rem", flexWrap: "wrap" }}>
          <label>
            Satellite (A){" "}
            <select value={providerA} onChange={(e) => setProviderA(e.target.value)}>
              <option value="gee">gee (live Earth Engine)</option>
              <option value="mock">mock</option>
            </select>
          </label>
          <label>
            Documents (B){" "}
            <select value={providerB} onChange={(e) => setProviderB(e.target.value)}>
              <option value="ollama">ollama (live Qwen2.5)</option>
              <option value="mock">mock</option>
            </select>
          </label>
        </div>
        <button disabled={busy} onClick={runLiveVerification}>
          {busy ? "Running…" : "Verify project (live AI)"}
        </button>
      </div>

      {resolved && (
        <div className="card">
          <h3>Authoritative inputs (read-only, from the registry)</h3>
          <p className="muted">PDD hash: <code>{resolved.pdd_hash}</code></p>
          <p className="muted">Boundary hash: <code>{resolved.polygon_hash}</code></p>
          <details>
            <summary>Official Project Design Document</summary>
            <pre style={{ whiteSpace: "pre-wrap", fontSize: "0.8rem" }}>{resolved.pdd_text}</pre>
          </details>
          <details>
            <summary>Official boundary (GeoJSON)</summary>
            <pre style={{ fontSize: "0.8rem" }}>{JSON.stringify(resolved.polygon_geojson)}</pre>
          </details>
        </div>
      )}

      {status.length > 0 && (
        <div className="card">
          <h3>Progress</h3>
          {status.map((s, i) => (
            <p key={i} className="muted" style={{ margin: "0.2rem 0" }}>{s}</p>
          ))}
        </div>
      )}
    </section>
  );
}
