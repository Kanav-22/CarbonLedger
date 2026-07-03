"""Grad-CAM saliency for the modality-A vision transformer.

Shows which pixels drove the ViT's ``Forest'' classification, to build trust in present-state
forest observation. We are explicit in the paper that in the multi-year West benchmark the
deciding temporal signal is Hansen's, so this explains a component we are investing in rather
than today's headline verdict.

ViT Grad-CAM: hook the last encoder block's token activations (197 = CLS + 196 patch tokens for
a patch-16, 224px ViT), take the gradient of the target-class logit w.r.t. them, weight
channels by their mean gradient, sum, ReLU, and reshape the 196 patch scores to a 14x14 map
upsampled over the tile.
"""

from __future__ import annotations

import io
import os
import zipfile

import numpy as np

MODEL_DIR = os.path.join("ml", "modality_a_vision", "models", "eurosat_vit")
EUROSAT_ZIP = os.path.join("datasets", "eurosat", "eurosat", "EuroSAT.zip")
FOREST_IDX = 1  # "Forest" in alphabetical EuroSAT order (matches vision_model.py)


def _forest_tile():
    """A real EuroSAT Forest tile (deterministic pick) as a 224x224 RGB PIL image."""
    from PIL import Image

    with zipfile.ZipFile(EUROSAT_ZIP) as z:
        names = sorted(
            n for n in z.namelist()
            if "/Forest/" in n.replace("\\", "/") and n.lower().endswith((".jpg", ".png"))
        )
        if not names:
            raise FileNotFoundError("no Forest tiles inside EuroSAT.zip")
        with z.open(names[0]) as f:
            return Image.open(io.BytesIO(f.read())).convert("RGB").resize((224, 224)), names[0]


def gradcam(target_idx: int = FOREST_IDX,
            out_png: str = os.path.join("paper", "figures", "gradcam_forest.png"),
            cam_layer: int = -4) -> str:
    import torch
    from transformers import AutoModelForImageClassification, AutoImageProcessor

    model = AutoModelForImageClassification.from_pretrained(MODEL_DIR).eval()
    processor = AutoImageProcessor.from_pretrained(MODEL_DIR)
    img, tile_name = _forest_tile()

    mean = torch.tensor(processor.image_mean).view(1, 3, 1, 1)
    std = torch.tensor(processor.image_std).view(1, 3, 1, 1)
    x = torch.from_numpy(np.array(img)).permute(2, 0, 1).float() / 255.0
    x = ((x.unsqueeze(0) - mean) / std)

    captured = {}

    def fwd_hook(_m, _i, out):
        hs = out[0] if isinstance(out, tuple) else out
        hs.retain_grad()
        captured["hs"] = hs

    # Hook an EARLIER block: at the last layer only the CLS token feeds the classifier, so
    # patch-token gradients there are zero. A few layers back, patch tokens still propagate to
    # CLS through the remaining attention blocks, giving a meaningful spatial Grad-CAM.
    handle = model.vit.encoder.layer[cam_layer].register_forward_hook(fwd_hook)
    logits = model(pixel_values=x).logits
    pred = int(logits.argmax(-1))
    model.zero_grad()
    logits[0, target_idx].backward()
    handle.remove()

    hs = captured["hs"]           # [1, 197, hidden]
    grad = hs.grad                # [1, 197, hidden]
    A = hs[0, 1:, :]              # drop CLS -> [196, hidden]
    G = grad[0, 1:, :]
    weights = G.mean(dim=0)                          # channel weights [hidden]
    # Signed per-token contribution to the Forest logit. ReLU+min-max flattens on a
    # homogeneous forest tile, so we keep the full signed range and min-max it to show
    # *relative* saliency (which patches most support the classification).
    cam = (A * weights).sum(-1)                       # [196]
    side = int(round(cam.shape[0] ** 0.5))           # 14
    cam = cam.reshape(side, side).detach().numpy()
    cam = (cam - cam.min()) / (cam.max() - cam.min() + 1e-8)

    _render(np.array(img), cam, out_png, tile_name, pred, target_idx)
    return out_png


def _render(img, cam, out_png, tile_name, pred, target_idx):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import cm

    # upsample cam to image size (nearest via kron for a dependency-light resize)
    factor = img.shape[0] // cam.shape[0]
    cam_up = np.kron(cam, np.ones((factor, factor)))
    cam_up = cam_up[: img.shape[0], : img.shape[1]]

    fig, ax = plt.subplots(1, 3, figsize=(9, 3.2))
    ax[0].imshow(img); ax[0].set_title("Sentinel-2/EuroSAT tile"); ax[0].axis("off")
    ax[1].imshow(cam_up, cmap="jet"); ax[1].set_title("Grad-CAM (Forest)"); ax[1].axis("off")
    ax[2].imshow(img)
    ax[2].imshow(cm.jet(cam_up)[..., :3], alpha=0.45)
    ax[2].set_title(f"overlay (pred={pred}, target={target_idx})"); ax[2].axis("off")
    fig.tight_layout()
    os.makedirs(os.path.dirname(out_png), exist_ok=True)
    fig.savefig(out_png, dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    p = gradcam()
    print("wrote", p)
