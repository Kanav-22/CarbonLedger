"""Run the EZKL zero-knowledge pipeline over the grading circuit and verify the proof.

Proves that the over-credit risk score was computed correctly from the committed report
scalars (integrity of the grading step), producing a proof that a verifier accepts without
re-running the computation. This is the zkML half of the trust bridge; the generated EVM
verifier drops into the same `IProofVerifier` slot as the confidential-computing
`AttestationVerifier`.

Steps: gen-settings -> calibrate -> compile -> SRS -> setup -> witness -> prove -> verify.
SRS download and key setup are the heavy steps; failures there are environment limits (memory
/ network), not circuit errors --- the ONNX circuit and the sample witness are still valid.
"""

from __future__ import annotations

import asyncio
import inspect
import os

import ezkl

from ml.zkml.grading_onnx import build_model, write_sample_input

_HERE = os.path.dirname(__file__)
SETTINGS = os.path.join(_HERE, "settings.json")
COMPILED = os.path.join(_HERE, "grading.compiled")
VK = os.path.join(_HERE, "vk.key")
PK = os.path.join(_HERE, "pk.key")
WITNESS = os.path.join(_HERE, "witness.json")
PROOF = os.path.join(_HERE, "proof.json")
MODEL = os.path.join(_HERE, "grading.onnx")
INPUT = os.path.join(_HERE, "input.json")


async def _maybe(x):
    """Await ezkl calls that return coroutines; pass through sync returns. Every ezkl call is
    made inside the one running loop (some, e.g. get_srs, require a running loop at call time)."""
    if inspect.isawaitable(x):
        return await x
    return x


async def main() -> None:
    build_model()
    write_sample_input()
    # Explicit low fixed-point scale. Auto-calibration picked scale 13, which overflows the
    # lookup range for our value magnitudes (inflation up to ~9x); scale 4 keeps every
    # intermediate well under the field decomposition base.
    print("[1/8] gen_settings (fixed low scale)", flush=True)
    run_args = ezkl.PyRunArgs()
    run_args.input_scale = 4
    run_args.param_scale = 4
    run_args.logrows = 17
    await _maybe(ezkl.gen_settings(MODEL, SETTINGS, run_args))
    print("[2/8] calibrate_settings skipped (explicit scale)", flush=True)
    print("[3/8] compile_circuit", flush=True)
    await _maybe(ezkl.compile_circuit(MODEL, COMPILED, SETTINGS))
    # scale changed -> keys must be regenerated
    for k in (VK, PK):
        if os.path.exists(k):
            os.remove(k)
    print("[4/8] get_srs (may download)", flush=True)
    await _maybe(ezkl.get_srs(SETTINGS))
    print("[5/8] setup (key generation)", flush=True)
    await _maybe(ezkl.setup(COMPILED, VK, PK))
    print("[6/8] gen_witness", flush=True)
    await _maybe(ezkl.gen_witness(INPUT, COMPILED, WITNESS))
    print("[7/8] prove", flush=True)
    await _maybe(ezkl.prove(WITNESS, COMPILED, PK, PROOF))
    print("[8/8] verify", flush=True)
    ok = await _maybe(ezkl.verify(PROOF, SETTINGS, VK))
    print("VERIFY:", ok, flush=True)
    print("SUCCESS: zk proof of the grading circuit generated and verified." if ok
          else "verify returned falsy", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
