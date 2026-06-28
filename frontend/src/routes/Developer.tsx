import { useState } from "react";
import { useWriteContract, usePublicClient } from "wagmi";
import { keccak256, toBytes, sha256, concat } from "viem";
import { CONTRACTS } from "../lib/contracts";
import { submitInputs } from "../lib/service";

const EvidenceType = { PDD: 0, Polygon: 1 };

const DEFAULT_PDD = `VERIFIED CARBON STANDARD — PROJECT DESCRIPTION
Project Title: GreenAcres Rainforest Conservation Project
Registry Reference: VCS-844
Project Area: 5,000 hectares of tropical rainforest in Borneo, Indonesia.
Project Type: REDD+ (Avoided Unplanned Deforestation), methodology VM0015.
Crediting Period: begins in 2019 and runs for 30 years.
Baseline Scenario: in the absence of the project the area would be deforested at a baseline rate
of approximately 4% per year.
Estimated Emission Reductions: the project is estimated to avoid 1,000,000 tCO2e over the crediting
period (about 33,000 tCO2e per year).`;

// Real intact-forest polygon in Central Kalimantan, Borneo (~5000 ha).
const DEFAULT_POLYGON = JSON.stringify({
  type: "Polygon",
  coordinates: [[[112.0, -2.8], [112.0636, -2.8], [112.0636, -2.7364], [112.0, -2.7364], [112.0, -2.8]]],
});

export function Developer() {
  const { writeContractAsync } = useWriteContract();
  const publicClient = usePublicClient();

  const [registryRef, setRegistryRef] = useState("VCS-844");
  const [pddText, setPddText] = useState(DEFAULT_PDD);
  const [polygonText, setPolygonText] = useState(DEFAULT_POLYGON);
  const [providerA, setProviderA] = useState("gee");
  const [providerB, setProviderB] = useState("ollama");
  const [status, setStatus] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);

  function log(s: string) {
    setStatus((prev) => [...prev, s]);
  }

  async function runLiveVerification() {
    setStatus([]);
    setBusy(true);
    try {
      const pddHash = keccak256(toBytes(pddText));
      const polygonHash = keccak256(toBytes(polygonText));
      const bundleHash = sha256(concat([pddHash, polygonHash]));

      log("1/5 Submitting PDD + polygon to the AI service…");
      await submitInputs({
        pdd_hash: pddHash,
        polygon_hash: polygonHash,
        polygon_geojson: JSON.parse(polygonText),
        claim_source: pddText, // ollama reads the text; for mock-B pass a claim dict instead
        provider_a: providerA,
        provider_b: providerB,
        report_cid: `ipfs://report/${registryRef}`,
      });

      const nextId = (await publicClient!.readContract({
        ...CONTRACTS.ProjectRegistry,
        functionName: "nextProjectId",
      })) as bigint;
      const projectId = nextId; // registerProject assigns the current value

      log(`2/5 Registering project (id ${projectId})…`);
      let hash = await writeContractAsync({
        ...CONTRACTS.ProjectRegistry,
        functionName: "registerProject",
        args: [registryRef, pddHash, polygonHash],
      });
      await publicClient!.waitForTransactionReceipt({ hash });

      log("3/5 Anchoring evidence (PDD + polygon)…");
      hash = await writeContractAsync({
        ...CONTRACTS.EvidenceRegistry,
        functionName: "addEvidence",
        args: [projectId, EvidenceType.PDD, pddHash, "ipfs://pdd"],
      });
      await publicClient!.waitForTransactionReceipt({ hash });
      hash = await writeContractAsync({
        ...CONTRACTS.EvidenceRegistry,
        functionName: "addEvidence",
        args: [projectId, EvidenceType.Polygon, polygonHash, "ipfs://polygon"],
      });
      await publicClient!.waitForTransactionReceipt({ hash });

      log("4/5 Requesting verification (relayer will run the AI pipeline)…");
      hash = await writeContractAsync({
        ...CONTRACTS.VerificationOracle,
        functionName: "requestVerification",
        args: [projectId, bundleHash],
      });
      await publicClient!.waitForTransactionReceipt({ hash });

      log(`5/5 Done. The relayer is verifying — open the Explorer at Project ID ${projectId} in a few seconds.`);
    } catch (e: any) {
      log(`Error: ${e?.shortMessage || e?.message || String(e)}`);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section>
      <h2>Project developer — live AI verification</h2>
      <p className="muted">
        Submits the document + boundary to the AI service, registers the project on-chain, and
        requests verification. The relayer then runs the real two-transformer pipeline (document
        NLP + satellite) and writes the verdict on-chain. Requires the ML service + relayer running,
        and the regulator to have allow-listed the current model.
      </p>

      <div className="card">
        <label>Registry ref <input value={registryRef} onChange={(e) => setRegistryRef(e.target.value)} /></label>
        <label>
          Project Design Document (text)
          <textarea rows={10} style={{ width: "100%" }} value={pddText} onChange={(e) => setPddText(e.target.value)} />
        </label>
        <label>
          Project boundary (GeoJSON Polygon)
          <textarea rows={3} style={{ width: "100%" }} value={polygonText} onChange={(e) => setPolygonText(e.target.value)} />
        </label>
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
          {busy ? "Running…" : "Submit & verify (live AI)"}
        </button>
      </div>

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
