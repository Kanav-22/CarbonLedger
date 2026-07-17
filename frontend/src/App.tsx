import { NavLink, Route, Routes } from "react-router-dom";
import { useAccount, useConnect, useDisconnect } from "wagmi";
import { injected } from "wagmi/connectors";
import { useRoles } from "./lib/useRoles";
import { CHAIN_ID } from "./lib/contracts";
import { Public } from "./routes/Public";
import { Developer } from "./routes/Developer";
import { Auditor } from "./routes/Auditor";
import { Regulator } from "./routes/Regulator";
import { Buyer } from "./routes/Buyer";

function Wallet() {
  const { address, isConnected, chainId } = useAccount();
  const { connect } = useConnect();
  const { disconnect } = useDisconnect();

  if (!isConnected) {
    return <button onClick={() => connect({ connector: injected() })}>Connect wallet</button>;
  }
  const right = chainId === CHAIN_ID;
  return (
    <div className="wallet">
      <span className="netpill">
        <span className={`dot ${right ? "ok" : "bad"}`} />
        {right ? "Hardhat / 31337" : `chain ${chainId} (switch to 31337)`}
      </span>
      <button className="ghost" onClick={() => disconnect()}>
        {address?.slice(0, 6)}...{address?.slice(-4)}
      </button>
    </div>
  );
}

export function App() {
  const roles = useRoles();
  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="logo">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#04130c" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M12 2C7 7 7 14 12 22C17 14 17 7 12 2Z" />
              <path d="M12 8C12 8 9.5 11 12 16" />
            </svg>
          </span>
          <span className="brand-text">
            <span className="name">Carbon Ledger</span>
            <small>Physically grounded credit verification</small>
          </span>
        </div>
        <nav className="tabs">
          <NavLink to="/" end>Explorer</NavLink>
          {roles.isDeveloper && <NavLink to="/developer">Developer</NavLink>}
          {roles.isAuditor && <NavLink to="/auditor">Auditor</NavLink>}
          {roles.isRegulator && <NavLink to="/regulator">Regulator</NavLink>}
          <NavLink to="/buyer">Marketplace</NavLink>
        </nav>
        <div className="spacer" />
        <div className="wallet">
          {[
            roles.isRegulator && "Regulator",
            roles.isDeveloper && "Developer",
            roles.isAuditor && "Auditor",
            roles.isOracle && "Oracle",
          ]
            .filter(Boolean)
            .map((r) => <span key={r as string} className="role-chip">{r}</span>)}
          <Wallet />
        </div>
      </header>

      <main>
        <Routes>
          <Route path="/" element={<Public />} />
          <Route path="/developer" element={<Developer />} />
          <Route path="/auditor" element={<Auditor />} />
          <Route path="/regulator" element={<Regulator />} />
          <Route path="/buyer" element={<Buyer />} />
        </Routes>
      </main>

      <footer>
        Carbon Ledger - claims are audited against satellite reality and anchored on-chain.
        Verdicts reflect directly observed evidence; additionality-dependent metrics are flagged, not assumed.
      </footer>
    </div>
  );
}
