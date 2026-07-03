"""Directly-observable deforestation pressure over ALL archive projects (not just West's 17).

The full claim-vs-observed reconciliation needs a PDD per project, and we have PDDs for the 17
West labelled. But the *observable* side --- how fast a project deforested relative to its
surroundings --- needs no claim at all, so we can report it over every REDD project in West's
replication archive. For each project we compute

    project rate  = project_def / (project_area * tree_frac) / years
    control rate  = sum(control_def) / sum(control_area) / years         (that country's controls)
    pressure      = project rate / control rate

pressure < 1 means the project lost forest more slowly than its controls (the physically
consistent case for a real avoided-deforestation project); pressure >= 1 means it kept pace with
or exceeded its controls (no observable protection). We cross-reference West's ``% real'' for the
labelled subset. This is descriptive (no over-crediting label exists for the unlabelled projects),
and we report it as such.
"""

from __future__ import annotations

import csv
import glob
import os
from collections import defaultdict
from typing import Dict, Tuple

from ml.evaluation.benchmark_west import ARCHIVE, _load_ground_truth, _ID_ALIAS


def _project_pressure(fp: str) -> Dict[str, dict]:
    """Per-project pressure for one country CSV."""
    proj_def: Dict[str, float] = defaultdict(float)
    proj_area: Dict[str, float] = {}
    proj_tree: Dict[str, list] = defaultdict(list)
    proj_years: Dict[str, set] = defaultdict(set)
    ctrl_def = 0.0
    ctrl_area_by_poly: Dict[str, float] = {}

    with open(fp, newline="", encoding="utf-8", errors="ignore") as f:
        for r in csv.DictReader(f):
            try:
                d = float(r.get("def") or 0.0)
                yr = int(float(r["year"]))
            except (ValueError, KeyError):
                continue
            if r.get("REDD") == "1":
                pid = r.get("ID", "").strip()
                if not pid:
                    continue
                proj_def[pid] += d
                proj_area[pid] = max(proj_area.get(pid, 0.0),
                                     float(r.get("KML_ha") or 0.0) or float(r.get("polygon_ha") or 0.0))
                if r.get("tree"):
                    proj_tree[pid].append(float(r["tree"]))
                proj_years[pid].add(yr)
            else:
                ctrl_def += d
                poly = r.get("polygon_ID")
                ph = float(r.get("polygon_ha") or 0.0)
                if poly and ph > 0:
                    ctrl_area_by_poly[poly] = ph

    ctrl_area = sum(ctrl_area_by_poly.values())
    out = {}
    for pid, dsum in proj_def.items():
        area = proj_area.get(pid, 0.0)
        tree = (sum(proj_tree[pid]) / len(proj_tree[pid])) if proj_tree[pid] else 0.95
        yrs = max(len(proj_years[pid]), 1)
        forest = area * tree
        proj_rate = (dsum / forest / yrs) if forest > 0 else 0.0
        ctrl_rate = (ctrl_def / ctrl_area / yrs) if ctrl_area > 0 else 0.0
        pressure = (proj_rate / ctrl_rate) if ctrl_rate > 0 else 0.0
        out[pid] = {"proj_rate": proj_rate, "ctrl_rate": ctrl_rate, "pressure": pressure, "area": area}
    return out


def evaluate() -> Tuple[list, dict]:
    # west label lookup by archive ID
    label = {}
    for g in _load_ground_truth():
        aid = _ID_ALIAS.get((g["country"], g["west_id"]), g["west_id"])
        label[(g["country"].lower(), aid)] = float(g["pct_real_west"] or 0.0)

    rows = []
    for fp in sorted(glob.glob(os.path.join(ARCHIVE, "*.csv"))):
        country = os.path.basename(fp).split("_")[0].lower()
        for pid, m in _project_pressure(fp).items():
            pct = label.get((country, pid))
            rows.append({"country": country, "id": pid, "pressure": m["pressure"],
                         "area": m["area"], "pct_real_west": pct, "labelled": pct is not None})

    n = len(rows)
    labelled = [r for r in rows if r["labelled"]]
    below1 = sum(1 for r in rows if 0 < r["pressure"] < 1.0)
    summary = {
        "n_projects": n,
        "n_labelled": len(labelled),
        "n_pressure_below_1": below1,
        "n_pressure_ge_1": sum(1 for r in rows if r["pressure"] >= 1.0),
    }
    return rows, summary


def main() -> None:
    rows, s = evaluate()
    print(f"# Directly-observable deforestation pressure over all {s['n_projects']} archive projects\n")
    print(f"{s['n_labelled']} are West-labelled; {s['n_projects'] - s['n_labelled']} unlabelled "
          f"(reported descriptively).")
    print(f"Pressure < 1 (slower than controls): {s['n_pressure_below_1']}; "
          f">= 1 (kept pace / worse): {s['n_pressure_ge_1']}.\n")
    print("| Country | ID | Pressure (proj/ctrl) | Area (ha) | West % real |")
    print("|---|---|---|---|---|")
    for r in sorted(rows, key=lambda x: -x["pressure"]):
        pct = f"{r['pct_real_west']:.0f}%" if r["labelled"] else "—"
        print(f"| {r['country']} | {r['id']} | {r['pressure']:.2f} | {r['area']:,.0f} | {pct} |")


if __name__ == "__main__":
    main()
