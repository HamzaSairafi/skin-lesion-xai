"""Training stage: cache images, assign cluster-level folds, train each fold.

Outputs under cfg.work_dir:

    config.json
    splits.csv                 image_id, partition, label, cluster, fold, native size, ...
    fold{k}/best.pt            weights with the best validation macro AUC
    fold{k}/history.csv        per-epoch loss and validation metrics
    fold{k}/predictions.csv    val and test probabilities from best.pt
    fold{k}/metrics.json       val and test metrics from best.pt
    summary.csv                test metrics per fold, plus mean and std
"""
import json
import math
import random
import time

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, WeightedRandomSampler

from . import data, splits as splitlib
from .metrics import classification_report, short
from .model import build_model


def seed_everything(seed):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


def prepare(cfg):
    """Cache images and assign folds. Reuses work_dir/splits.csv if present."""
    cfg.work_dir.mkdir(parents=True, exist_ok=True)
    index = data.load_index(cfg)
    array, meta = data.build_cache(cfg, index)

    path = cfg.work_dir / "splits.csv"
    if path.exists():
        s = pd.read_csv(path, dtype={"dhash": str})
        if s.image_id.tolist() == index.image_id.tolist():
            print("splits: reusing", path)
            # paths differ between sessions, take them from this one
            s["image_path"], s["mask_path"] = index.image_path, index.mask_path
            splitlib.describe(cfg, s)
            return array, s
        print("splits: existing file does not match this data, rebuilding")

    s = splitlib.assign_folds(cfg, index, meta)
    s.to_csv(path, index=False)
    splitlib.describe(cfg, s)
    return array, s


def _class_weights(labels, k):
    counts = np.bincount(labels, minlength=k).astype(float)
    w = counts.sum() / (k * np.maximum(counts, 1))
    return torch.tensor(w, dtype=torch.float32)


def _loaders(cfg, array, s, tr, va, te):
    train_tf, eval_tf = data.make_transforms(cfg)
    y = s.label.values
    k = len(cfg.classes)

    sampler = None
    if cfg.imbalance in ("sampler", "both"):
        per_class = 1.0 / np.bincount(y[tr], minlength=k)
        sampler = WeightedRandomSampler(torch.tensor(per_class[y[tr]], dtype=torch.double),
                                        num_samples=len(tr), replacement=True)

    common = dict(batch_size=cfg.batch_size, num_workers=cfg.num_workers,
                  pin_memory=torch.cuda.is_available(),
                  persistent_workers=cfg.num_workers > 0)
    train_dl = DataLoader(data.CachedImages(array, tr, y[tr], train_tf),
                          shuffle=sampler is None, sampler=sampler, drop_last=True, **common)
    val_dl = DataLoader(data.CachedImages(array, va, y[va], eval_tf), shuffle=False, **common)
    test_dl = DataLoader(data.CachedImages(array, te, y[te], eval_tf), shuffle=False, **common)
    return train_dl, val_dl, test_dl


@torch.no_grad()
def predict(model, loader, device, amp):
    model.eval()
    probs, ys = [], []
    for x, y in loader:
        with torch.autocast(device.type, enabled=amp):
            logits = model(x.to(device, non_blocking=True))
        probs.append(torch.softmax(logits.float(), 1).cpu())
        ys.append(y)
    return torch.cat(ys).numpy(), torch.cat(probs).numpy()


def train_fold(cfg, array, s, fold):
    out = cfg.work_dir / f"fold{fold}"
    if (out / "metrics.json").exists():
        print(f"fold {fold}: already done, skipping")
        return json.loads((out / "metrics.json").read_text())
    out.mkdir(parents=True, exist_ok=True)

    seed_everything(cfg.seed + fold)
    tr, va, te = splitlib.fold_roles(cfg, s, fold)
    k = len(cfg.classes)
    y = s.label.values
    print(f"\n=== fold {fold}: train {len(tr)}  val {len(va)}  test {len(te)}  "
          f"train counts {np.bincount(y[tr], minlength=k).tolist()}")
    assert not set(s.cluster.values[tr]) & set(s.cluster.values[va])
    assert not set(s.cluster.values[tr]) & set(s.cluster.values[te])
    assert not set(s.cluster.values[va]) & set(s.cluster.values[te])

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    amp = cfg.amp and device.type == "cuda"
    train_dl, val_dl, test_dl = _loaders(cfg, array, s, tr, va, te)

    model = build_model(cfg).to(device)
    weight = _class_weights(y[tr], k).to(device) if cfg.imbalance in ("weighted_ce", "both") else None
    loss_fn = nn.CrossEntropyLoss(weight=weight, label_smoothing=cfg.label_smoothing)
    opt = torch.optim.AdamW(model.parameters(), lr=cfg.lr, weight_decay=cfg.weight_decay)
    steps = cfg.epochs * len(train_dl)
    warm = cfg.warmup_epochs * len(train_dl)
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda t: (t + 1) / max(1, warm) if t < warm
        else 0.5 * (1 + math.cos(math.pi * (t - warm) / max(1, steps - warm))))
    scaler = torch.amp.GradScaler(device.type, enabled=amp)

    best, best_epoch, history = -1.0, -1, []
    for epoch in range(cfg.epochs):
        t0 = time.time()
        model.train()
        total, n = 0.0, 0
        for x, yb in train_dl:
            x, yb = x.to(device, non_blocking=True), yb.to(device, non_blocking=True)
            with torch.autocast(device.type, enabled=amp):
                loss = loss_fn(model(x), yb)
            opt.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.step(opt)
            scaler.update()
            sched.step()
            total += loss.item() * len(yb)
            n += len(yb)

        yv, pv = predict(model, val_dl, device, amp)
        m = classification_report(yv, pv, cfg.classes)
        history.append({"epoch": epoch, "train_loss": total / max(n, 1),
                        "lr": sched.get_last_lr()[0],
                        **{k_: v for k_, v in m.items() if k_ != "confusion"}})
        improved = epoch >= cfg.select_from_epoch and m["macro_auc"] > best
        if improved:
            best, best_epoch = m["macro_auc"], epoch
            torch.save({"model": model.state_dict(), "config": cfg.to_dict(),
                        "fold": fold, "epoch": epoch}, out / "best.pt")
        print(f"fold {fold} epoch {epoch:2d}  loss {total / max(n, 1):.4f}  val {short(m, cfg.classes)}"
              f"  {time.time() - t0:.0f}s{'  *' if improved else ''}")
        pd.DataFrame(history).to_csv(out / "history.csv", index=False)
        if best_epoch >= 0 and epoch - best_epoch >= cfg.patience:
            print(f"fold {fold}: no val improvement for {cfg.patience} epochs, stopping")
            break

    model.load_state_dict(torch.load(out / "best.pt", map_location=device)["model"])
    results, preds = {"fold": fold, "best_epoch": best_epoch}, []
    for role, rows, dl in (("val", va, val_dl), ("test", te, test_dl)):
        yy, pp = predict(model, dl, device, amp)
        results[role] = classification_report(yy, pp, cfg.classes)
        p = pd.DataFrame(pp, columns=[f"p_{c}" for c in cfg.classes])
        p.insert(0, "role", role)
        p.insert(0, "label", yy)
        p.insert(0, "image_id", s.image_id.values[rows])
        p["pred"] = pp.argmax(1)
        preds.append(p)
    pd.concat(preds).to_csv(out / "predictions.csv", index=False)
    (out / "metrics.json").write_text(json.dumps(results, indent=2))
    print(f"fold {fold} TEST {short(results['test'], cfg.classes)}")
    return results


def summarise(cfg, results):
    rows = []
    for r in results:
        t = r["test"]
        rows.append({"fold": r["fold"], "best_epoch": r["best_epoch"],
                     **{k: v for k, v in t.items() if k != "confusion"}})
    df = pd.DataFrame(rows).set_index("fold")
    if len(df) > 1:
        df.loc["mean"] = df.mean()
        df.loc["std"] = df.drop(index="mean").std()
    df.to_csv(cfg.work_dir / "summary.csv")
    cols = ["macro_auc"] + [f"auc_{c}" for c in cfg.classes] + \
           [f"recall_{c}" for c in cfg.classes] + ["balanced_accuracy", "accuracy"]
    print("\ntest metrics per fold\n" + df[cols].round(4).to_string())
    return df


def run(cfg):
    cfg.work_dir.mkdir(parents=True, exist_ok=True)
    (cfg.work_dir / "config.json").write_text(json.dumps(cfg.to_dict(), indent=2))
    array, s = prepare(cfg)
    results = [train_fold(cfg, array, s, f) for f in cfg.folds_to_run]
    return summarise(cfg, results)
