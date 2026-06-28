import { useState, useEffect } from "react";
import { useWriteContract, usePublicClient, useSwitchChain, useAccount } from "wagmi";
import { CONTRACTS, CHAIN_ID } from "../lib/contracts";
import { resolveProject, ingestPdf, serviceHealthy } from "../lib/service";

const EvidenceType = { PDD: 0, Polygon: 1 };

type Hashes = { registryRef: string; pddHash: `0x${string}`; polygonHash: `0x${string}`; bundleHash: `0x${string}` };

export function Developer() {
  const { writeContractAsync } = useWriteContract();
  const { switchChainAsync } = useSwitchChain();
  const { chainId: walletChainId } = useAccount();
  // Always target the local Hardhat chain for reads/receipts, regardless of the wallet's network.
  const publicClient = usePublicClient({ chainId: CHAIN_ID });

  const [providerA, setProviderA] = useState("gee");
  const [providerB, setProviderB] = useState("ollama");
  const [registryRef, setRegistryRef] = useState("VCS-844");
  const [polygonText, setPolygonText] = useState("");
  const [lat, setLat] = useState("");
  const [lon, setLon] = useState("");
  const [areaHa, setAreaHa] = useState("");
  const [pdfFile, setPdfFile] = useState<File | null>(null);
  const [info, setInfo] = useState<{ trust?: string; source?: string; note?: string; claims?: any } | null>(null);
  const [status, setStatus] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [svcUp, setSvcUp] = useState<boolean | null>(null);

  useEffect(() => {
    serviceHealthy().then(setSvcUp);
  }, []);

  const log = (s: string) => setStatus((p) => [...p, s]);

  async function runOnChain(h: Hashes) {
    // Make sure the wallet is actually on the Hardhat chain before signing.
    if (walletChainId !== CHAIN_ID) {
      log(`Switching wallet to Hardhat Local (chain ${CHAIN_ID})…`);
      try {
        await switchChainAsync({ chainId: CHAIN_ID });
      } catch (e: any) {
        throw new Error(
          `Please switch MetaMask to the Hardhat Local network (chain ${CHAIN_ID}). ${e?.shortMessage || ""}`
        );
      }
    }

    const nextId = (await publicClient!.readContract({
      ...CONTRACTS.ProjectRegistry,
      functionName: "nextProjectId",
    })) as bigint;
    const projectId = nextId;

    log(`Registering project on-chain (id ${projectId})…`);
    let hash = await writeContractAsync({
      ...CONTRACTS.ProjectRegistry,
      functionName: "registerProject",
      args: [h.registryRef, h.pddHash, h.polygonHash],
      chainId: CHAIN_ID,
    });
    await publicClient!.waitForTransactionReceipt({ hash });

    log("Anchoring evidence (PDD + boundary)…");
    hash = await writeContractAsync({
      ...CONTRACTS.EvidenceRegistry,
      functionName: "addEvidence",
      args: [projectId, EvidenceType.PDD, h.pddHash, "ipfs://pdd"],
      chainId: CHAIN_ID,
    });
    await publicClient!.waitForTransactionReceipt({ hash });
    hash = await writeContractAsync({
      ...CONTRACTS.EvidenceRegistry,
      functionName: "addEvidence",
      args: [projectId, EvidenceType.Polygon, h.polygonHash, "ipfs://polygon"],
      chainId: CHAIN_ID,
    });
    await publicClient!.waitForTransactionReceipt({ hash });

    log("Requesting verification (relayer runs the real AI pipeline)…");
    hash = await writeContractAsync({
      ...CONTRACTS.VerificationOracle,
      functionName: "requestVerification",
      args: [projectId, h.bundleHash],
      chainId: CHAIN_ID,
    });
    await publicClient!.waitForTransactionReceipt({ hash });
    log(`Done. Open the Explorer at Project ID ${projectId} for the verdict.`);
  }

  async function verifyByRegistryId() {
    setStatus([]); setInfo(null); setBusy(true);
    try {
      log(`Fetching the OFFICIAL document + boundary for ${registryRef}…`);
      const rec = await resolveProject(registryRef, providerA, providerB);
      setInfo({ source: "registry", trust: "authoritative" });
      await runOnChain({ registryRef, pddHash: rec.pdd_hash, polygonHash: rec.polygon_hash, bundleHash: rec.input_bundle_hash });
    } catch (e: any) {
      log(`Error: ${e?.shortMessage || e?.message || String(e)}`);
    } finally { setBusy(false); }
  }

  async function verifyUploadedPdf(file: File) {
    setStatus([]); setInfo(null); setBusy(true);
    try {
      log(`Reading "${file.name}"…`);
      const b64 = await new Promise<string>((res, rej) => {
        const fr = new FileReader();
        fr.onload = () => res((fr.result as string).split(",")[1]);
        fr.onerror = rej;
        fr.readAsDataURL(file);
      });
      log("Sending to the AI service: parsing PDF, extracting claims, resolving boundary…");
      const polygon = polygonText.trim() ? JSON.parse(polygonText) : undefined;
      const ing = await ingestPdf(b64, {
        polygon_geojson: polygon,
        latitude: lat.trim() ? Number(lat) : undefined,
        longitude: lon.trim() ? Number(lon) : undefined,
        area_ha: areaHa.trim() ? Number(areaHa) : undefined,
        provider_a: providerA,
        provider_b: providerB,
      });
      setInfo({ source: ing.boundary_source, trust: ing.trust, note: ing.note, claims: ing.claims });
      log(`Extracted ${ing.registry_ref}; boundary source: ${ing.boundary_source} (${ing.trust}).`);
      await runOnChain({
        registryRef: ing.registry_ref,
        pddHash: ing.pdd_hash,
        polygonHash: ing.polygon_hash,
        bundleHash: ing.input_bundle_hash,
      });
    } catch (e: any) {
      log(`Error: ${e?.shortMessage || e?.message || String(e)}`);
    } finally { setBusy(false); }
  }

  return (
    <section>
      <h2>Project developer</h2>

      {svcUp === false && (
        <div className="card" style={{ borderColor: "#c0392b" }}>
          <strong style={{ color: "#fc8d59" }}>AI service not reachable</strong>
          <p className="muted">
            Start it with <code>uvicorn ml.service.api:app --port 8000</code> (or run
            <code> start.ps1</code>). PDF upload and registry verification need it.
          </p>
        </div>
      )}

      <div className="card">
        <h3>Providers</h3>
        <div style={{ display: "flex", gap: "1rem", flexWrap: "wrap" }}>
          <label>Satellite (A){" "}
            <select value={providerA} onChange={(e) => setProviderA(e.target.value)}>
              <option value="gee">gee (Earth Engine + ViT)</option>
              <option value="vit">vit (ViT on S2 tiles)</option>
              <option value="mock">mock</option>
            </select>
          </label>
          <label>Documents (B){" "}
            <select value={providerB} onChange={(e) => setProviderB(e.target.value)}>
              <option value="ollama">ollama (Qwen2.5)</option>
              <option value="mock">mock</option>
            </select>
          </label>
        </div>
      </div>

      <div className="card">
        <h3>A. Verify by registry ID (authoritative)</h3>
        <p className="muted">System fetches the official document + boundary; you cannot alter what is audited.</p>
        <label>Registry project ID <input value={registryRef} onChange={(e) => setRegistryRef(e.target.value)} /></label>
        <button disabled={busy} onClick={verifyByRegistryId}>{busy ? "Running…" : "Verify by ID"}</button>
      </div>

      <div className="card">
        <h3>B. Upload any PDD (PDF)</h3>
        <p className="muted">
          Bring a real Project Design Document. The service parses it, extracts the claims, and
          resolves a boundary. If the PDD has no coordinates, just enter the project's
          <strong> latitude, longitude and area</strong> below and the app builds the boundary for you.
        </p>
        <div style={{ display: "flex", gap: "0.75rem", flexWrap: "wrap" }}>
          <label>Latitude <input style={{ minWidth: 120 }} value={lat} onChange={(e) => setLat(e.target.value)} placeholder="-8.9" /></label>
          <label>Longitude <input style={{ minWidth: 120 }} value={lon} onChange={(e) => setLon(e.target.value)} placeholder="-67.3" /></label>
          <label>Area (ha) <input style={{ minWidth: 120 }} value={areaHa} onChange={(e) => setAreaHa(e.target.value)} placeholder="from PDD if blank" /></label>
        </div>
        <details>
          <summary className="muted">Advanced: paste exact boundary (GeoJSON)</summary>
          <textarea rows={2} style={{ width: "100%" }} value={polygonText} onChange={(e) => setPolygonText(e.target.value)} placeholder='{"type":"Polygon","coordinates":[[...]]}' />
        </details>
        <p className="muted">Then choose the PDF and click Verify:</p>
        <input
          type="file"
          accept="application/pdf"
          disabled={busy}
          onChange={(e) => setPdfFile(e.target.files?.[0] ?? null)}
        />
        <div style={{ marginTop: "0.75rem" }}>
          <button disabled={busy || !pdfFile} onClick={() => pdfFile && verifyUploadedPdf(pdfFile)}>
            {busy ? "Running…" : "Verify uploaded PDD"}
          </button>
          {pdfFile && <span className="muted"> selected: {pdfFile.name}</span>}
        </div>
      </div>

      {info && (
        <div className="card">
          <h3>Resolved inputs</h3>
          {info.source && <p>Boundary source: <strong>{info.source}</strong> — trust: <strong>{info.trust}</strong></p>}
          {info.note && <p className="muted">{info.note}</p>}
          {info.claims && (
            <details><summary>Extracted claims</summary>
              <pre style={{ fontSize: "0.8rem", whiteSpace: "pre-wrap" }}>{JSON.stringify(info.claims, null, 2)}</pre>
            </details>
          )}
        </div>
      )}

      {status.length > 0 && (
        <div className="card">
          <h3>Progress</h3>
          {status.map((s, i) => <p key={i} className="muted" style={{ margin: "0.2rem 0" }}>{s}</p>)}
        </div>
      )}
    </section>
  );
}
