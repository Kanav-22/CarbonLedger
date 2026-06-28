import { useState } from "react";
import { useWriteContract } from "wagmi";
import { CONTRACTS, ROLE_IDS, GRADE_LABELS } from "../lib/contracts";
import { getModelHash } from "../lib/service";

export function Regulator() {
  const { writeContract, isPending } = useWriteContract();
  const [grantee, setGrantee] = useState("");
  const [role, setRole] = useState<keyof typeof ROLE_IDS>("PROJECT_DEVELOPER_ROLE");
  const [modelHash, setModelHash] = useState("");
  const [maxGrade, setMaxGrade] = useState("3");
  const [quorum, setQuorum] = useState("2");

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
    </section>
  );
}
