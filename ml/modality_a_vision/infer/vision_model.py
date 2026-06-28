"""Run the fine-tuned EuroSAT ViT over a real Sentinel-2 tile to estimate forest fraction.

This is the genuine modality-A vision transformer: real pixels -> ViT -> per-chip land-cover ->
fraction classified as Forest.
"""

from __future__ import annotations

import os
from functools import lru_cache
from typing import Optional

import numpy as np

MODEL_DIR = os.path.join("ml", "modality_a_vision", "models", "eurosat_vit")
FOREST_IDX = 1  # "Forest" in the alphabetical EuroSAT class order


@lru_cache(maxsize=1)
def _load():
    import torch
    from transformers import AutoModelForImageClassification, AutoImageProcessor

    if not os.path.isdir(MODEL_DIR):
        raise FileNotFoundError(
            f"No fine-tuned ViT at {MODEL_DIR}. Run: python -m ml.modality_a_vision.train.eurosat_vit"
        )
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = AutoModelForImageClassification.from_pretrained(MODEL_DIR).to(device).eval()
    processor = AutoImageProcessor.from_pretrained(MODEL_DIR)
    return model, processor, device


def forest_fraction(rgb_tile: np.ndarray, chip: int = 64, batch: int = 128) -> float:
    """Fraction of chips in the tile the ViT classifies as Forest (0..1)."""
    import torch
    from PIL import Image
    from ml.modality_a_vision.data.fetch_tiles import tile_image

    model, processor, device = _load()
    chips, ny, nx = tile_image(rgb_tile, chip)
    if len(chips) == 0:
        return 0.0

    mean = torch.tensor(processor.image_mean).view(1, 3, 1, 1)
    std = torch.tensor(processor.image_std).view(1, 3, 1, 1)

    forest = 0
    total = 0
    with torch.no_grad():
        for i in range(0, len(chips), batch):
            imgs = []
            for c in chips[i : i + batch]:
                pil = Image.fromarray(c).resize((224, 224))
                imgs.append(torch.from_numpy(np.array(pil)).permute(2, 0, 1).float() / 255.0)
            x = torch.stack(imgs)
            x = (x - mean) / std
            preds = model(pixel_values=x.to(device)).logits.argmax(-1).cpu().numpy()
            forest += int((preds == FOREST_IDX).sum())
            total += len(preds)
    return forest / total if total else 0.0
