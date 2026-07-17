import { GRADE_LABELS, gradeColor, unscale } from "../lib/contracts";

export interface OnChainReport {
  areaDeltaBps: bigint;
  threatOverstatementX: bigint;
  creditInflationX: bigint;
  avoidedDeltaBps: bigint;
  baselineForestFractionBps: bigint;
  confidenceBps: bigint;
  grade: number;
  reportCid: string;
  reportHash: string;
  modelWeightsHash: string;
  inputDataHash: string;
  timestamp: bigint;
}

const pct = (v: bigint) => `${(unscale(v) * 100).toFixed(0)}%`;
const ratio = (v: bigint) => `${unscale(v).toFixed(2)}x`;

function verdictLine(r: OnChainReport): string {
  const g = Number(r.grade);
  if (g === 1) return "Claims are consistent with satellite observations.";
  if (g === 2) return "Minor discrepancies between claims and satellite observations.";
  const parts: string[] = [];
  if (unscale(r.creditInflationX) > 1.5) parts.push(`credits ~${unscale(r.creditInflationX).toFixed(1)}x the satellite-supported level`);
  if (Math.abs(unscale(r.areaDeltaBps)) > 0.12) parts.push(`claimed area off by ${Math.round(Math.abs(unscale(r.areaDeltaBps)) * 100)}%`);
  if (unscale(r.baselineForestFractionBps) < 0.5) parts.push(`only ${Math.round(unscale(r.baselineForestFractionBps) * 100)}% of the area is forested`);
  const why = parts.length ? parts.join("; ") : "discrepancies flagged for review";
  if (g >= 4) return `Over-claim detected - ${why}.`;
  return `Over-crediting concern - ${why}. Requires auditor review.`;
}

function Hash({ label, value }: { label: string; value: string }) {
  return (
    <div className="kv" style={{ margin: "0.3rem 0" }}>
      <dt>{label}</dt>
      <dd>
        <code title={value}>{value.slice(0, 22)}...{value.slice(-6)}</code>{" "}
        <button
          className="ghost"
          style={{ padding: "1px 7px", fontSize: "0.7rem" }}
          onClick={() => navigator.clipboard?.writeText(value)}
        >
          copy
        </button>
      </dd>
    </div>
  );
}

export function ReportView({ report }: { report: OnChainReport }) {
  if (!report || report.timestamp === 0n) {
    return <p className="muted">No verification recorded for this project yet.</p>;
  }
  const g = Number(report.grade);
  const rows: [string, string, boolean][] = [
    ["Claimed area vs. observed forest", pct(report.areaDeltaBps), false],
    ["Forest present at baseline", pct(report.baselineForestFractionBps), false],
    ["Baseline threat overstatement", ratio(report.threatOverstatementX), true],
    ["Credit inflation", ratio(report.creditInflationX), true],
    ["Avoided-deforestation shortfall", pct(report.avoidedDeltaBps), true],
    ["Confidence (cloud-adjusted)", pct(report.confidenceBps), false],
  ];

  return (
    <div className="card">
      <div style={{ display: "flex", alignItems: "center", gap: "0.9rem", flexWrap: "wrap" }}>
        <span className="grade-badge" style={{ background: gradeColor(g) }}>Grade {GRADE_LABELS[g]}</span>
        <span style={{ color: "var(--text)", fontWeight: 500 }}>{verdictLine(report)}</span>
      </div>

      <table className="table">
        <thead>
          <tr><th>Metric - claimed vs. satellite</th><th>Value</th><th>Basis</th></tr>
        </thead>
        <tbody>
          {rows.map(([label, value, assume]) => (
            <tr key={label}>
              <td>{label}</td>
              <td className="num">{value}</td>
              <td>{assume ? <span className="tag-assume">additionality assumption</span> : <span className="faint">directly observed</span>}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <details style={{ marginTop: "1rem" }}>
        <summary className="muted" style={{ cursor: "pointer" }}>Provenance &amp; commitments</summary>
        <div style={{ marginTop: "0.6rem" }}>
          <Hash label="Report" value={report.reportHash} />
          <Hash label="Model" value={report.modelWeightsHash} />
          <Hash label="Inputs" value={report.inputDataHash} />
          <div className="kv" style={{ margin: "0.3rem 0" }}><dt>IPFS</dt><dd><code>{report.reportCid}</code></dd></div>
        </div>
      </details>

      <p className="faint" style={{ marginTop: "0.9rem" }}>
        Rows marked "additionality assumption" depend on a regional counterfactual that is contested in the
        literature - they bound over-crediting, not additionality itself, and never force a rejection on their own.
      </p>
    </div>
  );
}
