"""Guarded test of the live-pipeline benchmark (real Earth Engine + Ollama).

Skipped unless the ViT model, Earth Engine, and Ollama are all available.
"""

import os
import pytest

MODEL_DIR = os.path.join("ml", "modality_a_vision", "models", "eurosat_vit")


def _ee() -> bool:
    try:
        import ee
        proj = os.environ.get("EE_PROJECT")
        ee.Initialize(project=proj) if proj else ee.Initialize()
        ee.Number(1).getInfo()
        return True
    except Exception:
        return False


def _ollama() -> bool:
    try:
        import ollama
        ollama.generate(model="qwen2.5:3b", prompt="{}", format="json", options={"temperature": 0})
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not (_ee() and _ollama()), reason="Earth Engine / Ollama not available")


def test_live_benchmark_flags_overcredited_and_passes_conservative():
    from ml.evaluation.benchmark_live import run

    out = run(provider_a="gee", provider_b="ollama")
    m = out["metrics"]
    assert {"precision", "recall", "f1", "accuracy"} <= set(m)

    by_ref = {d["registry_ref"]: d for d in out["detail"]}
    # The egregious over-crediting case must always be caught.
    assert by_ref["VCS-844"]["predicted_over"] is True
    # The conservative project (claims match the satellite counterfactual) must not be flagged.
    assert by_ref["VCS-1201"]["predicted_over"] is False
