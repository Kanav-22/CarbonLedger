"""Tests for the authoritative registry resolver (input-trust hardening #1)."""

import pytest

from ml.common.registry import resolve_project, list_projects, ProjectNotFound
from ml.common.hashing import input_bundle_hash


def test_resolve_returns_authoritative_record():
    rec = resolve_project("VCS-844")
    assert rec["registry_ref"] == "VCS-844"
    assert "5,000" in rec["pdd_text"]  # official document, not developer-supplied
    assert rec["polygon_geojson"]["type"] == "Polygon"
    # content hashes are deterministic 32-byte hex bound to the official content
    assert rec["pdd_hash"].startswith("0x") and len(rec["pdd_hash"]) == 66
    assert rec["polygon_hash"].startswith("0x") and len(rec["polygon_hash"]) == 66
    # resolving again yields identical hashes (stable)
    assert resolve_project("VCS-844")["pdd_hash"] == rec["pdd_hash"]


def test_input_bundle_hash_from_resolved():
    rec = resolve_project("VCS-844")
    h = input_bundle_hash(rec["pdd_hash"], rec["polygon_hash"])
    assert h.startswith("0x") and len(h) == 66


def test_unknown_project_raises():
    with pytest.raises(ProjectNotFound):
        resolve_project("VCS-DOESNOTEXIST")


def test_lists_projects():
    refs = list_projects()
    assert "VCS-844" in refs and "VCS-1201" in refs
