import { useState } from "react";
import { useWriteContract, usePublicClient } from "wagmi";
import { CONTRACTS, ROLE_IDS, GRADE_LABELS, CHAIN_ID } from "../lib/contracts";
import { getModelHash } from "../lib/service";

export function Regulator() {
  const { writeContract, writeContractAsync, isPending } = useWriteContract();
  const publicClient = usePublicClient({ chainId: CHAIN_ID });
  const [grantee, setGrantee] = useState("");
  const [role, setRole] = useState<keyof typeof ROLE_IDS>("PROJECT_DEVELOPER_ROLE");
  const [modelHash, setModelHash] = useState("");
  const [maxGrade, setMaxGrade] = useState("3");
  const [quorum, setQuorum] = useState("2");

  // Issuance
  const [issueProjectId, setIssueProjectId] = useState("1");
  const [vintage, setVintage] = useState("2024");
  const [amount, setAmount] = useState("");
  const [tokenUri, setTokenUri] = useState("");
  const [preview, setPreview] = useState<{ grade: number; issued: bigint; developer: string } | null>(null);
  const [issueMsg, setIssueMsg] = useState<string | null>(null);
  const [issuing, setIssuing] = useState(false);

  async function previewIssue() {
    setIssueMsg(null); setPreview(null);
    try {
      const id = BigInt(issueProjectId || "0");
      const [issued, grade] = (await publicClient!.readContract({
        ...CONTRACTS.IssuanceGate, functionName: "previewIssuance", args: [id, BigInt(amount || "0")],
      })) as [bigint, number];
      const developer = (await publicClient!.readContract({
        ...CONTRACTS.ProjectRegistry, functionName: "developerOf", args: [id],
      })) as string;
      setPreview({ grade: Number(grade), issued, developer });
    } catch (e: any) {
      setIssueMsg(`Preview failed: ${e?.shortMessage || e?.message || String(e)}`);
    }
  }

  async function issueCredits() {
    setIssueMsg(null); setIssuing(true);
    try {
      const id = BigInt(issueProjectId || "0");
      const hash = await writeContractAsync({
        ...CONTRACTS.IssuanceGate,
        functionName: "requestIssuance",
        args: [id, Number(vintage), BigInt(amount || "0"), tokenUri],
      });
      setIssueMsg("Submitted — minting credits to the developer's account…");
      await publicClient!.waitForTransactionReceipt({ hash });
      setIssueMsg(`Credits issued for project ${issueProjectId}. The Explorer now shows status "Issued".`);
    } catch (e: any) {
      setIssueMsg(`Issuance failed: ${e?.shortMessage || e?.message || String(e)}`);
    } finally {
      setIssuing(false);
    }
  }

  return (
    <section>
      <h2>Regulator</h2>

      <div className="card">
        <h3>Onboard a role</h3>
        <label>
          Role{" "}
          <select value={role} onChange={(e) => setRole(e.target.value as keyof typeof ROLE_IDS)}>
            {Object.keys(ROLE_IDS).map((r) => (
              <option key={r} value={r}>{r}</option>
            ))}
          </select>
        </label>
        <label>Address <input value={grantee} onChange={(e) => setGrantee(e.target.value)} placeholder="0x…" /></label>
        <button
          disabled={isPending || !grantee}
          onClick={() =>
            writeContract({
              ...CONTRACTS.RoleManager,
              functionName: "grantRole",
              args: [ROLE_IDS[role], grantee as `0x${string}`],
            })
          }
        >
          Grant role
        </button>
      </div>

      <div className="card">
        <h3>Commit an allowed model</h3>
        <p className="muted">
          Allow-list the exact model-weights hash before the oracle can accept its verdicts. Click
          "Fetch from service" to pull the live pipeline's current commitment, then allow it.
        </p>
        <label>Model hash <input value={modelHash} onChange={(e) => setModelHash(e.target.value)} placeholder="0x…" /></label>
        <button
          onClick={async () => {
            try {
              setModelHash(await getModelHash());
            } catch (e: any) {
              alert(`Could not reach ML service: ${e?.message || e}`);
            }
          }}
        >
          Fetch from service
        </button>
        <button
          disabled={isPending || !modelHash}
          onClick={() =>
            writeContract({
              ...CONTRACTS.VerificationOracle,
              functionName: "setModelAllowed",
              args: [modelHash as `0x${string}`, true],
            })
          }
        >
          Allow model
        </button>
      </div>

      <div className="card">
        <h3>Verifier consensus</h3>
        <p className="muted">
          How many independent relayers must agree on the exact verdict before it is recorded.
          Higher = more decentralized trust, no single relayer can push a result.
        </p>
        <label>Quorum (M-of-N) <input value={quorum} onChange={(e) => setQuorum(e.target.value.replace(/\D/g, ""))} /></label>
        <button
          disabled={isPending || !quorum || quorum === "0"}
          onClick={() =>
            writeContract({
              ...CONTRACTS.VerificationOracle,
              functionName: "setQuorum",
              args: [BigInt(quorum)],
            })
          }
        >
          Set quorum
        </button>
      </div>

      <div className="card">
        <h3>Issuance policy</h3>
        <label>
          Max acceptable grade{" "}
          <select value={maxGrade} onChange={(e) => setMaxGrade(e.target.value)}>
            {GRADE_LABELS.map((g, i) => (
              <option key={g} value={i}>{g}</option>
            ))}
          </select>
        </label>
        <button
          disabled={isPending}
          onClick={() =>
            writeContract({
              ...CONTRACTS.IssuanceGate,
              functionName: "setPolicy",
              args: [Number(maxGrade), true],
            })
          }
        >
          Set policy
        </button>
      </div>

      <div className="card">
        <h3>Issue credits</h3>
        <p className="muted">
          For a verified project, mint carbon credits to the developer's account. The gate enforces
          the grade policy (A/B auto, C needs an auditor co-sign, D/Rejected blocked) and caps the
          amount down to satellite-observed reality. Preview first to see the grade and the capped amount.
        </p>
        <div style={{ display: "flex", gap: "0.75rem", flexWrap: "wrap" }}>
          <label>Project ID <input style={{ maxWidth: 110 }} value={issueProjectId} onChange={(e) => setIssueProjectId(e.target.value.replace(/\D/g, ""))} /></label>
          <label>Vintage <input style={{ maxWidth: 110 }} value={vintage} onChange={(e) => setVintage(e.target.value.replace(/\D/g, ""))} /></label>
          <label>Requested credits (tCO₂) <input style={{ maxWidth: 170 }} value={amount} onChange={(e) => setAmount(e.target.value.replace(/\D/g, ""))} placeholder="claimed tCO₂" /></label>
        </div>
        <label>Token URI (optional) <input value={tokenUri} onChange={(e) => setTokenUri(e.target.value)} placeholder="ipfs://… (credit metadata)" /></label>
        <div style={{ display: "flex", gap: "0.5rem", marginTop: "0.5rem" }}>
          <button disabled={!amount || !issueProjectId} onClick={previewIssue}>Preview</button>
          <button disabled={issuing || !amount || !issueProjectId} onClick={issueCredits}>
            {issuing ? "Issuing…" : "Issue credits"}
          </button>
        </div>
        {preview && (
          <dl className="kv" style={{ marginTop: "0.75rem" }}>
            <dt>Grade</dt><dd>{GRADE_LABELS[preview.grade]}</dd>
            <dt>Requested</dt><dd>{amount} tCO₂</dd>
            <dt>Would issue (capped to reality)</dt><dd>{preview.issued.toString()} tCO₂</dd>
            <dt>Recipient (developer)</dt><dd><code>{preview.developer}</code></dd>
          </dl>
        )}
        {issueMsg && <p className="muted" style={{ marginTop: "0.5rem" }}>{issueMsg}</p>}
      </div>
    </section>
  );
}
