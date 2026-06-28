"""Authoritative project registry resolver.

The trust rule: the project developer never supplies the evidence used to judge them. They reference
a registry project id; this module returns the *official* PDD text and boundary — and the content
hashes derived from them — so the on-chain evidence and the satellite target both come from an
authoritative source the developer cannot alter.

Bundled JSON now stands in for live calls to the Verra registry (PDD) + the Nature Scientific Data
boundary database (polygon). Swap `_load` for those APIs in production.
"""

from __future__ import annotations

import hashlib
import json
import os
from typing import Any, Dict

_REGISTRY_PATH = os.environ.get(
    "CL_REGISTRY_PATH", os.path.join("datasets", "registry", "authoritative_projects.json")
)


class ProjectNotFound(Exception):
    pass


def _load() -> Dict[str, Any]:
    with open(_REGISTRY_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def _sha256_hex(data: bytes) -> str:
    return "0x" + hashlib.sha256(data).hexdigest()


def _canonical_polygon(polygon: Dict[str, Any]) -> bytes:
    return json.dumps(polygon, sort_keys=True, separators=(",", ":")).encode()


def resolve_project(registry_ref: str) -> Dict[str, Any]:
    """Return the authoritative record for a registry id, with content hashes.

    Returns dict: registry_ref, project_type, pdd_text, polygon_geojson, pdd_hash, polygon_hash.
    pdd_hash / polygon_hash are sha256 content hashes (0x-hex, 32 bytes) — these are what get
    anchored on-chain, so they are bound to the authoritative content, not developer input.
    """
    data = _load()
    rec = data.get(registry_ref)
    if rec is None:
        raise ProjectNotFound(registry_ref)
    pdd_text = rec["pdd_text"]
    polygon = rec["boundary"]
    return {
        "registry_ref": registry_ref,
        "project_type": rec.get("project_type", "REDD+"),
        "pdd_text": pdd_text,
        "polygon_geojson": polygon,
        "pdd_hash": _sha256_hex(pdd_text.encode()),
        "polygon_hash": _sha256_hex(_canonical_polygon(polygon)),
    }


def list_projects() -> list[str]:
    return [k for k in _load().keys() if not k.startswith("_")]
