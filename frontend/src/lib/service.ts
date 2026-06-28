// Client for the off-chain verification service (FastAPI).
const BASE = (import.meta as any).env?.VITE_SERVICE_URL || "http://127.0.0.1:8000";

export interface SubmitBody {
  pdd_hash: string;
  polygon_hash: string;
  polygon_geojson: unknown;
  claim_source: unknown; // PDD text (ollama) or claim dict (mock)
  observations?: unknown;
  provider_a: string;
  provider_b: string;
  report_cid?: string;
}

export async function submitInputs(body: SubmitBody): Promise<string> {
  const r = await fetch(`${BASE}/submit`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error(`service /submit failed: ${r.status}`);
  return (await r.json()).input_bundle_hash as string;
}

export interface ResolveResult {
  registry_ref: string;
  pdd_hash: `0x${string}`;
  polygon_hash: `0x${string}`;
  input_bundle_hash: `0x${string}`;
  pdd_text: string;
  polygon_geojson: unknown;
}

export async function resolveProject(
  registry_ref: string,
  provider_a: string,
  provider_b: string
): Promise<ResolveResult> {
  const r = await fetch(`${BASE}/resolve`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ registry_ref, provider_a, provider_b }),
  });
  if (!r.ok) throw new Error(`service /resolve failed: ${r.status}`);
  return (await r.json()) as ResolveResult;
}

export interface IngestResult {
  registry_ref: string;
  pdd_hash: `0x${string}`;
  polygon_hash: `0x${string}`;
  input_bundle_hash: `0x${string}`;
  claims: Record<string, unknown>;
  polygon_geojson: unknown;
  boundary_source: string;
  trust: string;
  note: string;
}

export async function ingestPdf(
  pdfBase64: string,
  opts: {
    registry_ref?: string;
    polygon_geojson?: unknown;
    latitude?: number;
    longitude?: number;
    area_ha?: number;
    provider_a: string;
    provider_b: string;
  }
): Promise<IngestResult> {
  const r = await fetch(`${BASE}/ingest_pdf`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ pdf_base64: pdfBase64, ...opts }),
  });
  if (!r.ok) {
    const detail = await r.json().catch(() => ({}));
    throw new Error(`service /ingest_pdf failed: ${r.status} ${(detail as any).detail || ""}`);
  }
  return (await r.json()) as IngestResult;
}

export async function getModelHash(): Promise<string> {
  const r = await fetch(`${BASE}/model_hash`);
  if (!r.ok) throw new Error(`service /model_hash failed: ${r.status}`);
  return (await r.json()).modelWeightsHash as string;
}

export async function getSnapshot(registry_ref: string): Promise<string | null> {
  try {
    const r = await fetch(`${BASE}/snapshot?registry_ref=${encodeURIComponent(registry_ref)}`);
    if (!r.ok) return null;
    return (await r.json()).url as string;
  } catch {
    return null;
  }
}

export async function serviceHealthy(): Promise<boolean> {
  try {
    const r = await fetch(`${BASE}/health`);
    return r.ok;
  } catch {
    return false;
  }
}
