"""Fine-tune a (small) Vision Transformer on EuroSAT (Sentinel-2 land cover).

Produces the real modality-A vision model. At inference we tile a real Sentinel-2 image over a
project polygon and classify each chip; the fraction predicted "Forest" gives observed forest cover.

Fast by default: DeiT-tiny (~5M params) + mixed precision (AMP). EuroSAT is easy, so a tiny
transformer still reaches ~97% accuracy but trains in ~1-2 min on a small GPU.

Run:  python -m ml.modality_a_vision.train.eurosat_vit
Env:  CL_VIT_BASE   (default facebook/deit-tiny-patch16-224; use google/vit-base-patch16-224-in21k for the heavy model)
      CL_VIT_SUBSET (cap train images, default 0 = full ~23k)
      CL_VIT_EPOCHS (default 3)
"""

from __future__ import annotations

import os
import torch
from torch.utils.data import DataLoader, Subset
from torchvision import transforms
from torchvision.datasets import EuroSAT
from transformers import AutoModelForImageClassification, AutoImageProcessor

DATA_ROOT = os.path.join("datasets", "eurosat")
OUT_DIR = os.path.join("ml", "modality_a_vision", "models", "eurosat_vit")
BASE = os.environ.get("CL_VIT_BASE", "facebook/deit-tiny-patch16-224")
CLASSES = [
    "AnnualCrop", "Forest", "HerbaceousVegetation", "Highway", "Industrial",
    "Pasture", "PermanentCrop", "Residential", "River", "SeaLake",
]
FOREST_IDX = CLASSES.index("Forest")


def build_loaders(processor):
    mean, std = processor.image_mean, processor.image_std
    tfm = transforms.Compose([
        transforms.Resize((224, 224)),
        transforms.ToTensor(),
        transforms.Normalize(mean=mean, std=std),
    ])
    ds = EuroSAT(root=DATA_ROOT, download=True, transform=tfm)

    n = len(ds)
    g = torch.Generator().manual_seed(42)
    perm = torch.randperm(n, generator=g).tolist()
    split = int(n * 0.85)
    train_idx, test_idx = perm[:split], perm[split:]

    subset = int(os.environ.get("CL_VIT_SUBSET", "0"))
    if subset and subset < len(train_idx):
        train_idx = train_idx[:subset]

    train = DataLoader(Subset(ds, train_idx), batch_size=128, shuffle=True, num_workers=2, pin_memory=True)
    test = DataLoader(Subset(ds, test_idx), batch_size=256, shuffle=False, num_workers=2, pin_memory=True)
    return train, test


def main():
    device = "cuda" if torch.cuda.is_available() else "cpu"
    processor = AutoImageProcessor.from_pretrained(BASE)
    model = AutoModelForImageClassification.from_pretrained(
        BASE, num_labels=len(CLASSES), ignore_mismatched_sizes=True
    ).to(device)

    train, test = build_loaders(processor)
    opt = torch.optim.AdamW(model.parameters(), lr=3e-5)
    epochs = int(os.environ.get("CL_VIT_EPOCHS", "3"))
    use_amp = device == "cuda"
    scaler = torch.amp.GradScaler("cuda", enabled=use_amp)

    for ep in range(epochs):
        model.train()
        running = 0.0
        for i, (x, y) in enumerate(train):
            x, y = x.to(device, non_blocking=True), y.to(device, non_blocking=True)
            opt.zero_grad()
            with torch.amp.autocast("cuda", dtype=torch.float16, enabled=use_amp):
                out = model(pixel_values=x, labels=y)
            scaler.scale(out.loss).backward()
            scaler.step(opt)
            scaler.update()
            running += out.loss.item()
            if i % 20 == 0:
                print(f"epoch {ep} step {i}/{len(train)} loss {out.loss.item():.3f}", flush=True)
        print(f"epoch {ep} avg loss {running/len(train):.3f}", flush=True)

    model.eval()
    correct = tot = 0
    with torch.no_grad():
        for x, y in test:
            x, y = x.to(device), y.to(device)
            with torch.amp.autocast("cuda", dtype=torch.float16, enabled=use_amp):
                pred = model(pixel_values=x).logits.argmax(-1)
            correct += (pred == y).sum().item()
            tot += y.numel()
    acc = correct / tot
    print(f"TEST ACCURACY: {acc:.4f}", flush=True)

    os.makedirs(OUT_DIR, exist_ok=True)
    model.save_pretrained(OUT_DIR)
    processor.save_pretrained(OUT_DIR)
    with open(os.path.join(OUT_DIR, "metrics.txt"), "w") as f:
        f.write(f"base={BASE}\ntest_accuracy={acc:.4f}\nforest_idx={FOREST_IDX}\n")
    print(f"Saved model to {OUT_DIR}", flush=True)


if __name__ == "__main__":
    main()
