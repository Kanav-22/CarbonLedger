"""Build a tiny ONNX circuit of the grading decision for a zkML integrity proof.

The full grade is discrete threshold logic; for a zero-knowledge proof we prove the
*over-credit decision* as an EZKL-friendly arithmetic graph. Given the report scalars
x = [areaDelta, creditInflationX, threatOverstatementX, baselineForestFraction], we compute a
monotone over-credit **risk score**

    score =   ReLU(creditInflationX      - 3.0)
            + ReLU(threatOverstatementX  - 3.0)
            + ReLU(areaDelta             - 0.30)
            + ReLU(0.20 - baselineForestFraction)

which is > 0 exactly when some grading threshold is crossed (i.e. the project is flagged
over-credited, grade >= C). Proving this in zk attests that the flag was computed correctly
from the committed inputs without revealing anything else --- the integrity half of the trust
bridge, complementary to the confidential-computing AttestationVerifier.

Built with the `onnx` helper API directly (no torch, which does not load on this machine):
Gemm (affine) -> ReLU -> ReduceSum.
"""

from __future__ import annotations

import json
import os

import numpy as np
import onnx
from onnx import TensorProto, helper, numpy_helper

_HERE = os.path.dirname(__file__)
MODEL_PATH = os.path.join(_HERE, "grading.onnx")
INPUT_PATH = os.path.join(_HERE, "input.json")

# x = [areaDelta, inflation, threat, baselineFraction]; thresholds baked into the affine layer.
# d0 = inflation - 3.0 ; d1 = threat - 3.0 ; d2 = areaDelta - 0.30 ; d3 = 0.20 - baseline
_W = np.array(
    [
        [0.0, 0.0, 1.0, 0.0],   # areaDelta      -> d2
        [1.0, 0.0, 0.0, 0.0],   # inflation      -> d0
        [0.0, 1.0, 0.0, 0.0],   # threat         -> d1
        [0.0, 0.0, 0.0, -1.0],  # baseline       -> d3 (negated)
    ],
    dtype=np.float32,
)
_B = np.array([-3.0, -3.0, -0.30, 0.20], dtype=np.float32)


def build_model() -> str:
    x = helper.make_tensor_value_info("x", TensorProto.FLOAT, [1, 4])
    score = helper.make_tensor_value_info("score", TensorProto.FLOAT, [1, 1])

    W = numpy_helper.from_array(_W, name="W")
    B = numpy_helper.from_array(_B, name="B")
    axes = numpy_helper.from_array(np.array([1], dtype=np.int64), name="axes")

    gemm = helper.make_node("Gemm", ["x", "W", "B"], ["d"], alpha=1.0, beta=1.0)
    relu = helper.make_node("Relu", ["d"], ["r"])
    # opset 13: ReduceSum takes axes as an input tensor, not an attribute.
    rsum = helper.make_node("ReduceSum", ["r", "axes"], ["score"], keepdims=1)

    graph = helper.make_graph([gemm, relu, rsum], "grading_overcredit",
                              [x], [score], initializer=[W, B, axes])
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 13)])
    model.ir_version = 8
    onnx.checker.check_model(model)
    onnx.save(model, MODEL_PATH)
    return MODEL_PATH


def write_sample_input(area_delta=0.05, inflation=8.8, threat=1.0, baseline=0.9) -> str:
    """Default sample = an over-credited project (inflation 8.8x -> score > 0)."""
    x = np.array([[area_delta, inflation, threat, baseline]], dtype=np.float32)
    with open(INPUT_PATH, "w") as f:
        json.dump({"input_data": [x.flatten().tolist()]}, f)
    return INPUT_PATH


def _score(area_delta, inflation, threat, baseline) -> float:
    d = np.array([area_delta, inflation, threat, baseline], dtype=np.float32) @ _W + _B
    return float(np.maximum(d, 0.0).sum())


if __name__ == "__main__":
    p = build_model()
    write_sample_input()
    print("wrote", p)
    print("wrote", INPUT_PATH)
    # sanity: over-credited (inflation 8.8x) -> positive; clean project -> zero
    print("score(over-credited, inflation 8.8x):", _score(0.05, 8.8, 1.0, 0.9))
    print("score(clean project):               ", _score(0.02, 1.0, 1.0, 0.95))
