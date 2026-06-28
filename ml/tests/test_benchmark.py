"""Test the evaluation harness on the bundled illustrative labeled set."""

import json
import os

from ml.evaluation.benchmark import run_benchmark, to_markdown

DATA = os.path.join("datasets", "labels_west_et_al", "sample_projects.json")


def test_benchmark_reflags_overcredited():
    with open(DATA, "r", encoding="utf-8") as f:
        projects = json.load(f)
    rows, metrics = run_benchmark(projects)

    # On the illustrative set the pipeline should recover the over-credited projects strongly.
    assert metrics["recall"] >= 0.75, metrics
    assert metrics["precision"] >= 0.75, metrics
    assert metrics["f1"] >= 0.75, metrics
    # Higher pipeline inflation should track higher external severity.
    assert metrics["spearman_inflation_vs_effect"] > 0.5, metrics
    # Markdown renders.
    assert "benchmark" in to_markdown(rows, metrics)
