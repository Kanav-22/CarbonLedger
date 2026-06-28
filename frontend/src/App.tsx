import { NavLink, Route, Routes } from "react-router-dom";
import { useAccount, useConnect, useDisconnect } from "wagmi";
import { injected } from "wagmi/connectors";
import { useRoles } from "./lib/useRoles";
import { Public } from "./routes/Public";
import { Developer } from "./routes/Developer";
import { Auditor } from "./routes/Auditor";
import { Regulator } from "./routes/Regulator";
import { Buyer } from "./routes/Buyer";

function ConnectButton() {
  const { address, isConnected } = useAccount();
  const { connect } = useConnect();
  const { disconnect } = useDisconnect();
  if (isConnected) {
    return (
      <button onClick={() => disconnect()}>
        {address?.slice(0, 6)}…{address?.slice(-4)} · disconnect
      </button>
    );
  }
  return <button onClick={() => connect({ connector: injected() })}>Connect wallet</button>;
}

export function App() {
  const roles = useRoles();
  return (
    <div className="app">
      <header>
        <h1>🌍 Carbon Ledger</h1>
        <nav>
          <NavLink to="/">Explorer</NavLink>
          {roles.isDeveloper && <NavLink to="/developer">Developer</NavLink>}
          {roles.isAuditor && <NavLink to="/auditor">Auditor</NavLink>}
          {roles.isRegulator && <NavLink to="/regulator">Regulator</NavLink>}
          <NavLink to="/buyer">Buyer</NavLink>
        </nav>
        <div className="roles">
          {[
            roles.isRegulator && "Regulator",
            roles.isDeveloper && "Developer",
            roles.isAuditor && "Auditor",
            roles.isOracle && "Oracle",
            roles.isMonitor && "Monitor",
          ]
            .filter(Boolean)
            .map((r) => (
              <span key={r as string} className="role-chip">
                {r}
              </span>
            ))}
          <ConnectButton />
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
      <footer className="muted">
        Physically-grounded carbon-credit verification — claims vs satellite, anchored on-chain.
      </footer>
    </div>
  );
}
