import { useState } from "react";
import { useAccount, useReadContract, useWriteContract } from "wagmi";
import { CONTRACTS } from "../lib/contracts";

export function Buyer() {
  const { address } = useAccount();
  const { writeContract, isPending } = useWriteContract();
  const [tokenId, setTokenId] = useState("");
  const [to, setTo] = useState("");
  const [amount, setAmount] = useState("100");
  const [beneficiary, setBeneficiary] = useState("");
  const [note, setNote] = useState("offsetting 2024 emissions");

  const { data: balance } = useReadContract({
    ...CONTRACTS.CarbonCredit1155,
    functionName: "balanceOf",
    args: [address ?? "0x0000000000000000000000000000000000000000", BigInt(tokenId || "0")],
    query: { enabled: Boolean(address) && tokenId !== "" },
  });

  return (
    <section>
      <h2>Buyer / retiree</h2>
      <div className="card">
        <label>Token ID <input value={tokenId} onChange={(e) => setTokenId(e.target.value.replace(/\D/g, ""))} /></label>
        <p>Your balance: <strong>{balance !== undefined ? String(balance) : "-"}</strong></p>
      </div>

      <div className="card">
        <h3>Transfer</h3>
        <label>To <input value={to} onChange={(e) => setTo(e.target.value)} placeholder="0x..." /></label>
        <label>Amount <input value={amount} onChange={(e) => setAmount(e.target.value.replace(/\D/g, ""))} /></label>
        <button
          disabled={isPending || !to || !tokenId}
          onClick={() =>
            writeContract({
              ...CONTRACTS.CarbonCredit1155,
              functionName: "safeTransferFrom",
              args: [address as `0x${string}`, to as `0x${string}`, BigInt(tokenId), BigInt(amount), "0x"],
            })
          }
        >
          Transfer
        </button>
      </div>

      <div className="card">
        <h3>Retire (permanent offset)</h3>
        <label>Beneficiary <input value={beneficiary} onChange={(e) => setBeneficiary(e.target.value)} placeholder="0x..." /></label>
        <label>Note <input value={note} onChange={(e) => setNote(e.target.value)} /></label>
        <button
          disabled={isPending || !tokenId}
          onClick={() =>
            writeContract({
              ...CONTRACTS.CarbonCredit1155,
              functionName: "retire",
              args: [BigInt(tokenId), BigInt(amount), (beneficiary || address) as `0x${string}`, note],
            })
          }
        >
          Retire
        </button>
      </div>
    </section>
  );
}
