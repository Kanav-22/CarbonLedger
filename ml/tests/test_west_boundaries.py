"""Tests for the §3 independent-observation cross-check plumbing.

The polygon loader is offline and deterministic (once Shapefiles.7z is extracted); the GEE pull
itself is exercised separately (live, cached). These tests skip cleanly when the West archive
shapefiles are not present (e.g. a clean CI checkout where raw/ is gitignored)."""

import csv
import os

import pytest

from ml.evaluation.west_boundaries import (
    project_polygon,
    shapefiles_present,
    extract_shapefiles,
    BoundaryUnavailable,
)

_HERE = os.path.dirname(__file__)
_ROOT = os.path.abspath(os.path.join(_HERE, "..", ".."))
GT_CSV = os.path.join(_ROOT, "datasets", "labels_west_et_al", "west_ground_truth.csv")


def _archive_available() -> bool:
    if shapefiles_present():
        return True
    try:
        extract_shapefiles()
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _archive_available(), reason="West shapefiles not available")


def _verts(geom):
    def walk(c):
        if c and isinstance(c[0], (int, float)):
            return 1
        return sum(walk(x) for x in c)
    return walk(geom["coordinates"])


def test_peru_844_is_madre_de_dios():
    """Reprojection lands Peru-844 in Madre de Dios, Peru (~ -70 lon, -11 lat), not the source
    equal-area metres."""
    gj = project_polygon("Peru", "844")
    assert gj["type"] in ("Polygon", "MultiPolygon")
    assert _verts(gj) > 100

    def pts(c):
        return [c] if isinstance(c[0], (int, float)) else [p for x in c for p in pts(x)]

    P = pts(gj["coordinates"])
    lons = [p[0] for p in P]
    lats = [p[1] for p in P]
    assert -72 < sum(lons) / len(lons) < -68
    assert -12 < sum(lats) / len(lats) < -10


def test_all_17_boundaries_resolve():
    """Every labelled West project resolves to a non-empty WGS84 boundary."""
    n = 0
    for g in csv.DictReader(open(GT_CSV, encoding="utf-8")):
        gj = project_polygon(g["country"], g["west_id"])
        assert _verts(gj) > 3, f"{g['country']}-{g['west_id']} degenerate"
        # coordinates are plausibly lon/lat, not projected metres
        lon0 = gj["coordinates"][0][0][0] if gj["type"] == "Polygon" else gj["coordinates"][0][0][0][0]
        assert -180 <= lon0 <= 180
        n += 1
    assert n == 17


def test_unknown_project_raises():
    with pytest.raises(BoundaryUnavailable):
        project_polygon("Peru", "does-not-exist")


def _gee_cache_complete() -> bool:
    import json
    p = os.path.join(_ROOT, "datasets", "labels_west_et_al", "gee_observed.json")
    return os.path.isfile(p) and len(json.load(open(p, encoding="utf-8"))) >= 17


@pytest.mark.skipif(not _gee_cache_complete(), reason="GEE cache not populated (run --refresh-gee)")
def test_agreement_reports_correlation():
    """§3 cross-check runs off the committed cache (offline) and reports correlations."""
    from ml.evaluation.benchmark_west import agreement_analysis
    out = agreement_analysis(out_png=os.path.join(_ROOT, "paper", "figures", "independent_obs_agreement.png"))
    assert "Pearson r=" in out
    assert "project area" in out and "baseline forest" in out


@pytest.mark.skipif(not _gee_cache_complete(), reason="GEE cache not populated (run --refresh-gee)")
def test_gee_observed_source_flags_extreme_overcrediters():
    """The fully-independent (GEE observation + buffer counterfactual) verdict still achieves
    perfect precision — it does not manufacture false positives on the labelled clean project."""
    from ml.evaluation.benchmark_west import evaluate
    _, m = evaluate(mode="synth", use_baseline_rate=True, observed_source="gee")
    assert m["fp"] == 0
    assert m["tp"] >= 6  # independent observation alone still catches the egregious cases
