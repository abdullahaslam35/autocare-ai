"""Repeatable PyTorch Vehicle Damage CNN Training & Evaluation Pipeline (Sections 2, 5, 6).

Architecture: Lightweight `mobilenet_v3_small` (or compact CNN) trained on CPU
over `data/vehicle_damage/splits/{train,validation,test}/`.
Saves versioned weights, training config, and honest held-out test metrics.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

import torch
import torch.nn as nn
from torch.utils.data import DataLoader
from torchvision import datasets, models, transforms

from autocare.vision_training.dataset_manager import DAMAGE_CATEGORIES, seed_synthetic_baseline_dataset


def build_damage_model(num_classes: int = len(DAMAGE_CATEGORIES)) -> nn.Module:
    # Offline-safe MobileNetV3-Small architecture (transfer-learning ready when weights are cached)
    model = models.mobilenet_v3_small(weights=None, num_classes=num_classes)
    return model


def train_and_evaluate(
    base_dir: Path,
    epochs: int = 8,
    batch_size: int = 16,
    lr: float = 1e-3,
    seed: int = 42,
) -> dict[str, Any]:
    torch.manual_seed(seed)
    splits_dir = base_dir / "data" / "vehicle_damage" / "splits"
    if not (splits_dir / "train").exists() or not any((splits_dir / "train").iterdir()):
        seed_synthetic_baseline_dataset(base_dir, per_class=12, seed=seed)

    train_tf = transforms.Compose([
        transforms.Resize((128, 128)),
        transforms.RandomHorizontalFlip(p=0.5),
        transforms.ColorJitter(brightness=0.15, contrast=0.15),
        transforms.ToTensor(),
    ])
    eval_tf = transforms.Compose([
        transforms.Resize((128, 128)),
        transforms.ToTensor(),
    ])

    train_ds = datasets.ImageFolder(str(splits_dir / "train"), transform=train_tf)
    val_ds = datasets.ImageFolder(str(splits_dir / "validation"), transform=eval_tf)
    test_ds = datasets.ImageFolder(str(splits_dir / "test"), transform=eval_tf)

    train_loader = DataLoader(train_ds, batch_size=batch_size, shuffle=True)
    val_loader = DataLoader(val_ds, batch_size=batch_size, shuffle=False)
    test_loader = DataLoader(test_ds, batch_size=batch_size, shuffle=False)

    device = torch.device("cpu")
    model = build_damage_model(num_classes=len(train_ds.classes)).to(device)
    criterion = nn.CrossEntropyLoss()
    optimizer = torch.optim.Adam(model.parameters(), lr=lr)

    history = []
    best_val_acc = -1.0
    models_dir = base_dir / "models"
    models_dir.mkdir(parents=True, exist_ok=True)
    weights_path = models_dir / "damage_cnn_v1.pt"

    for epoch in range(1, epochs + 1):
        model.train()
        running_loss = 0.0
        correct = 0
        total = 0
        for x, y in train_loader:
            x, y = x.to(device), y.to(device)
            optimizer.zero_grad()
            out = model(x)
            loss = criterion(out, y)
            loss.backward()
            optimizer.step()
            running_loss += float(loss.item()) * x.size(0)
            preds = out.argmax(dim=1)
            correct += int((preds == y).sum().item())
            total += x.size(0)

        train_loss = running_loss / max(1, total)
        train_acc = correct / max(1, total)

        model.eval()
        val_correct = 0
        val_total = 0
        with torch.no_grad():
            for x, y in val_loader:
                out = model(x.to(device))
                val_correct += int((out.argmax(dim=1) == y.to(device)).sum().item())
                val_total += x.size(0)
        val_acc = val_correct / max(1, val_total)

        history.append({
            "epoch": epoch,
            "train_loss": round(train_loss, 4),
            "train_acc": round(train_acc, 4),
            "val_acc": round(val_acc, 4),
        })
        if val_acc >= best_val_acc:
            best_val_acc = val_acc
            torch.save({"state_dict": model.state_dict(), "classes": train_ds.classes}, weights_path)

    # Evaluate on held-out test set
    ckpt = torch.load(weights_path, map_location=device, weights_only=True)
    model.load_state_dict(ckpt["state_dict"])
    model.eval()

    y_true: list[int] = []
    y_pred: list[int] = []
    with torch.no_grad():
        for x, y in test_loader:
            out = model(x.to(device))
            y_true.extend(y.tolist())
            y_pred.extend(out.argmax(dim=1).tolist())

    from sklearn.metrics import accuracy_score, precision_score, recall_score

    test_acc = float(accuracy_score(y_true, y_pred))
    test_prec = float(precision_score(y_true, y_pred, average="macro", zero_division=0))
    test_rec = float(recall_score(y_true, y_pred, average="macro", zero_division=0))

    undamaged_idx = train_ds.classes.index("undamaged") if "undamaged" in train_ds.classes else -1
    undamaged_total = sum(1 for yt in y_true if yt == undamaged_idx)
    undamaged_fp = sum(1 for yt, yp in zip(y_true, y_pred) if yt == undamaged_idx and yp != undamaged_idx)

    config = {
        "model_version": "damage_cnn_v1",
        "architecture": "MobileNetV3-Small (torchvision, num_classes=11)",
        "dataset_version": "v1.0-synthetic-baseline",
        "classes": train_ds.classes,
        "input_size": [128, 128],
        "epochs": epochs,
        "batch_size": batch_size,
        "lr": lr,
        "device": "cpu",
        "trained_at": dt.datetime.now(dt.timezone.utc).isoformat(),
    }
    eval_report = {
        "config": config,
        "splits": {"train": len(train_ds), "validation": len(val_ds), "test": len(test_ds)},
        "training_history": history,
        "best_val_acc": round(best_val_acc, 4),
        "test_metrics": {
            "accuracy": round(test_acc, 4),
            "macro_precision": round(test_prec, 4),
            "macro_recall": round(test_rec, 4),
            "undamaged_false_positives": undamaged_fp,
            "undamaged_total": undamaged_total,
        },
        "limitation": "Trained on synthetic baseline images due to CPU-only environment and absence of locally cached real-world vehicle damage dataset (e.g. CarDD).",
    }
    (models_dir / "damage_cnn_v1_config.json").write_text(json.dumps(config, indent=2), encoding="utf-8")
    (models_dir / "damage_cnn_v1_eval.json").write_text(json.dumps(eval_report, indent=2), encoding="utf-8")
    return eval_report


if __name__ == "__main__":
    import sys
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[3]
    res = train_and_evaluate(root)
    print(json.dumps(res["test_metrics"], indent=2))
