"""Hashing utilities shared across the ML service and the relayer.

The input-bundle hash MUST match the on-chain binding computed by the requester (TypeScript):
    ethers.sha256(ethers.concat([pddHash, polygonHash]))
i.e. sha256 over the 64 raw bytes of the two 32-byte hashes. We reproduce that here so the
relayer can independently recompute it from the anchored evidence and prove the verdict is bound
to the exact inputs.
"""

from __future__ import annotations

import hashlib
import json
import os
from typing import Iterable


def _strip0x(h: str) -> str:
    return h[2:] if h.startswith("0x") else h


def sha256_hex(data: bytes) -> str:
    return "0x" + hashlib.sha256(data).hexdigest()


def input_bundle_hash(pdd_hash: str, polygon_hash: str) -> str:
    """sha256(pddHash || polygonHash) over raw bytes — matches the on-chain requester."""
    raw = bytes.fromhex(_strip0x(pdd_hash)) + bytes.fromhex(_strip0x(polygon_hash))
    return sha256_hex(raw)


def file_sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return "0x" + h.hexdigest()


def model_weights_hash(paths: Iterable[str]) -> str:
    """Deterministic hash committing to the exact model weights (modality A + B).

    Hashes the sorted list of per-file sha256s. If a path is missing (e.g. mock providers with
    no weights), its name is hashed instead so the commitment is still stable and reproducible.
    """
    parts = []
    for p in sorted(paths):
        if os.path.isfile(p):
            parts.append(f"{os.path.basename(p)}:{file_sha256(p)}")
        else:
            parts.append(f"{os.path.basename(p)}:absent")
    return sha256_hex(json.dumps(parts, sort_keys=True).encode())
