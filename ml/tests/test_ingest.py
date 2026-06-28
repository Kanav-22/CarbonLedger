"""Tests for arbitrary-PDD ingestion: boundary resolution (pure) + PDF ingest (guarded on Ollama)."""

import os
import pytest

from ml.common.boundary import box_from_centroid, resolve_boundary, NoBoundary
from ml.reconciliation.align import geodesic_polygon_area_ha, extract_outer_ring


def test_box_from_centroid_area():
    box = box_from_centroid(-2.77, 112.03, 5000)
    area = geodesic_polygon_area_ha(extract_outer_ring(box))
    assert 4500 < area < 5500, area


def test_boundary_priority():
    # registry id present -> authoritative
    b = resolve_boundary("VCS-844", None, None, None)
    assert b["source"] == "registry" and b["trust"] == "authoritative"

    # no registry, but coordinates + area -> document-derived
    b = resolve_boundary(None, (-2.77, 112.03), 5000, None)
    assert b["source"] == "pdd_coordinates"

    # only a user polygon -> developer-supplied
    poly = {"type": "Polygon", "coordinates": [[[0, 0], [0.01, 0], [0.01, 0.01], [0, 0.01], [0, 0]]]}
    b = resolve_boundary(None, None, None, poly)
    assert b["source"] == "user" and b["trust"] == "developer-supplied"

    # nothing -> error
    with pytest.raises(NoBoundary):
        resolve_boundary(None, None, None, None)


def _ollama() -> bool:
    try:
        import ollama
        ollama.generate(model="qwen2.5:3b", prompt="{}", format="json", options={"temperature": 0})
        return True
    except Exception:
        return False


@pytest.mark.skipif(not _ollama(), reason="Ollama not available")
def test_ingest_arbitrary_pdf():
    from ml.service.ingest import ingest_pdf

    path = os.path.join("datasets", "pdds", "external_project.pdf")
    if not os.path.isfile(path):
        pytest.skip("sample external PDF not present")
    with open(path, "rb") as f:
        out = ingest_pdf(f.read(), provider_a="mock", provider_b="ollama")

    assert out["claims"]["registry_ref"] == "VCS-9999"  # not in our registry
    assert out["claims"]["location_centroid"] is not None
    assert out["boundary_source"] == "pdd_coordinates"  # derived from the PDD's own coordinates
    assert out["pdd_hash"].startswith("0x") and out["input_bundle_hash"].startswith("0x")
