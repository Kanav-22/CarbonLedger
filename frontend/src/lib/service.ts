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

export async function getModelHash(): Promise<string> {
  const r = await fetch(`${BASE}/model_hash`);
  if (!r.ok) throw new Error(`service /model_hash failed: ${r.status}`);
  return (await r.json()).modelWeightsHash as string;
}

export async function serviceHealthy(): Promise<boolean> {
  try {
    const r = await fetch(`${BASE}/health`);
    return r.ok;
  } catch {
    return false;
  }
}
