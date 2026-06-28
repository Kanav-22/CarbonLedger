"""Tiny content store for the verification service.

In a production system the relayer would fetch the PDD + polygon from IPFS using the CIDs anchored
on-chain. For local development we keep a small store keyed by the input-bundle hash (the same hash
that is bound on-chain at request time), persisted to a JSON file so it survives a service restart
during a demo.
"""

from __future__ import annotations

import json
import os
import threading
from typing import Any, Dict, Optional

from ml.common.hashing import input_bundle_hash

_STORE_PATH = os.environ.get("CL_STORE_PATH", os.path.join("ml", "service", "_store.json"))
_lock = threading.Lock()


def _load() -> Dict[str, Any]:
    if os.path.isfile(_STORE_PATH):
        try:
            with open(_STORE_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def _save(data: Dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(_STORE_PATH) or ".", exist_ok=True)
    with open(_STORE_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f)


def put(pdd_hash: str, polygon_hash: str, payload: Dict[str, Any]) -> str:
    """Store a project's verification inputs, keyed by the input-bundle hash. Returns the key."""
    key = input_bundle_hash(pdd_hash, polygon_hash).lower()
    with _lock:
        data = _load()
        data[key] = {"pdd_hash": pdd_hash, "polygon_hash": polygon_hash, **payload}
        _save(data)
    return key


def get(input_data_hash: str) -> Optional[Dict[str, Any]]:
    with _lock:
        return _load().get(input_data_hash.lower())
