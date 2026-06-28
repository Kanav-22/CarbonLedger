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

function pct(v: bigint) {
  return `${(unscale(v) * 100).toFixed(0)}%`;
}
function ratio(v: bigint) {
  return `${unscale(v).toFixed(2)}x`;
}

/** The flagship view: the interpretable, field-by-field discrepancy report anchored on-chain. */
export function ReportView({ report }: { report: OnChainReport }) {
  if (!report || report.timestamp === 0n) {
    return <p className="muted">No verification recorded for this project yet.</p>;
  }
  const g = Number(report.grade);
  const rows: [string, string, boolean][] = [
    ["Claimed area vs observed forest", pct(report.areaDeltaBps), false],
    ["Baseline forest fraction", pct(report.baselineForestFractionBps), false],
    ["Threat overstatement", ratio(report.threatOverstatementX), true],
    ["Credit inflation", ratio(report.creditInflationX), true],
    ["Avoided-deforestation delta", pct(report.avoidedDeltaBps), true],
    ["Confidence", pct(report.confidenceBps), false],
  ];

  return (
    <div className="card">
      <div className="grade-badge" style={{ background: gradeColor(g) }}>
        Grade {GRADE_LABELS[g]}
      </div>
      <table className="report-table">
        <thead>
          <tr>
            <th>Metric (claimed vs satellite)</th>
            <th>Value</th>
            <th>Note</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([label, value, assumption]) => (
            <tr key={label}>
              <td>{label}</td>
              <td>{value}</td>
              <td className="muted">{assumption ? "additionality assumption" : ""}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <details className="provenance">
        <summary>Provenance</summary>
        <p>Report CID: <code>{report.reportCid}</code></p>
        <p>Report hash: <code>{report.reportHash}</code></p>
        <p>Model commitment: <code>{report.modelWeightsHash}</code></p>
        <p>Input binding: <code>{report.inputDataHash}</code></p>
      </details>
      <p className="muted">
        Assumption-flagged rows depend on a regional counterfactual (additionality), which is
        contested in the literature — they bound over-crediting, not additionality per se.
      </p>
    </div>
  );
}
