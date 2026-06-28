"""Ingest real project boundaries from the open Nature/Zenodo dataset into the registry DB.

Source: "A global database of nature-based carbon offset project boundaries" (Zenodo
10.5281/zenodo.11459391), distributed as continental GeoPackages keyed by ProjectID. GeoPackage is
SQLite, so we read it with the stdlib (no geopandas/GDAL needed) and parse the WKB geometry to
GeoJSON, then merge selected projects into datasets/registry/authoritative_projects.json.

This is what makes the "verify by registry ID" flow work for real projects: enter a Verra ID and the
authoritative boundary is resolved automatically — no manual coordinates.

Usage:
  python scripts/ingest_boundaries.py <path_to.gpkg> VCS1686 [VCS647 ...]
Download a GeoPackage first, e.g. south_america.gpkg from the Zenodo record.
"""
from __future__ import annotations

import json
import os
import sqlite3
import struct
import sys

DB = os.path.join("datasets", "registry", "authoritative_projects.json")


def _dims(gtype):
    if gtype & 0x80000000 or gtype & 0x40000000:
        z = bool(gtype & 0x80000000); m = bool(gtype & 0x40000000); base = gtype & 0xFF
    else:
        base = gtype % 1000; d = (gtype // 1000) % 10; z = d in (1, 3); m = d in (2, 3)
    return base, 2 + (1 if z else 0) + (1 if m else 0)


def _parse_wkb(b, off):
    end = "<" if b[off] == 1 else ">"; off += 1
    (gtype,) = struct.unpack_from(end + "I", b, off); off += 4
    base, ndim = _dims(gtype); pfmt = end + "d" * ndim; psize = 8 * ndim

    def rd(n):
        nonlocal off
        out = []
        for _ in range(n):
            v = struct.unpack_from(pfmt, b, off); off += psize; out.append([v[0], v[1]])
        return out

    if base == 3:
        (nr,) = struct.unpack_from(end + "I", b, off); off += 4
        rings = []
        for _ in range(nr):
            (npt,) = struct.unpack_from(end + "I", b, off); off += 4
            rings.append(rd(npt))
        return ("Polygon", rings), off
    if base == 6:
        (npoly,) = struct.unpack_from(end + "I", b, off); off += 4
        polys = []
        for _ in range(npoly):
            g, off = _parse_wkb(b, off); polys.append(g[1])
        return ("MultiPolygon", polys), off
    raise ValueError(f"unsupported geometry base {base}")


def _gpkg_geom(blob):
    env = (blob[3] >> 1) & 0x07
    off = 8 + {0: 0, 1: 32, 2: 48, 3: 64, 4: 48}[env]
    (kind, coords), _ = _parse_wkb(blob, off)
    return {"type": kind, "coordinates": coords}


def _simplify(coords, kind, max_pts=300):
    def ds(r):
        return r if len(r) <= max_pts else (r[:: max(1, len(r) // max_pts)] + [r[-1]])
    return [ds(r) for r in coords] if kind == "Polygon" else [[ds(r) for r in p] for p in coords]


def main():
    if len(sys.argv) < 3:
        print(__doc__); sys.exit(1)
    gpkg, ids = sys.argv[1], sys.argv[2:]
    con = sqlite3.connect(gpkg)
    table = con.execute("SELECT table_name FROM gpkg_contents WHERE data_type='features'").fetchone()[0]
    db = json.load(open(DB, encoding="utf-8")) if os.path.isfile(DB) else {}
    for pid in ids:
        row = con.execute(f'SELECT "Project Name","Project Type",geom FROM "{table}" WHERE "ProjectID"=?', (pid,)).fetchone()
        if not row:
            print("skip (not found):", pid); continue
        gj = _gpkg_geom(row[2]); gj["coordinates"] = _simplify(gj["coordinates"], gj["type"])
        ptype = {"AD": "REDD+", "ARR": "ARR", "IFM": "IFM"}.get(row[1], "REDD+")
        db[pid] = {"registry_ref": pid, "project_type": ptype, "boundary": gj,
                   "pdd_text": db.get(pid, {}).get("pdd_text", f"{row[0]} ({pid}). Boundary from open dataset; PDD on the registry.")}
        print("added:", pid, row[0], gj["type"])
    json.dump(db, open(DB, "w", encoding="utf-8"), indent=2)
    print("registry now:", [k for k in db if not k.startswith("_")])


if __name__ == "__main__":
    main()
