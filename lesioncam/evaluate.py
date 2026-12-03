"""Stage 2: Grad-CAM for every test image, and three families of checks.

Each image is explained by the checkpoint of the fold in which it was a test
image, so no heatmap comes from a model that trained on that image. Maps are
made for the predicted class (the headline numbers) and the true class (a
diagnostic, reported for misclassified images only, since for the rest the
two are the same map).

1. Localisation, against the Part 1 mask at native resolution: energy-based
   pointing game and IoU of the thresholded map. A centred Gaussian that never
   looks at the image is scored the same way as a reference.
2. Faithfulness: deletion and insertion curves, with a random pixel order as
   a reference.
3. Sanity: cascading model randomisation. The map for the original predicted
   class is recomputed after re-initialising the network from the top down and
   compared with the original by rank correlation and SSIM.

Everything is reported per true class, never pooled across classes.

Outputs under cfg.work_dir:

    per_image.csv              one row per (image, target) with every measure
    sanity.csv                 one row per (image, randomised block)
    cams.npz                   raw 7x7 maps, predicted and true class
    curves_mean.csv            mean deletion / insertion curves per class
    summary_localisation.csv   per class: mean over images, and std over folds
    summary_faithfulness.csv
    summary_misclassified.csv
    summary_sanity.csv
    examples.png, curves.png, sanity.png
"""
import json
import time

import numpy as np
import pandas as pd
import torch
import torch.nn.functional as F
from PIL import Image
from torch.utils.data import DataLoader

from . import data
from . import gradcam as gc
from .config import Config
from .model import build_model


def find_stage1(cfg):
    if cfg.stage1_dir is not None:
        return cfg.stage1_dir
    for p in sorted(cfg.input_root.rglob("splits.csv")):
        if any(p.parent.glob("fold*/best.pt")):
            return p.parent
    raise FileNotFoundError(f"No stage 1 output (splits.csv next to fold*/best.pt) under "
                            f"{cfg.input_root}. Attach the training notebook as an input, "
                            "or set cfg.stage1_dir.")


def load_fold_model(path, device):
    ckpt = torch.load(path, map_location="cpu", weights_only=False)
    fold_cfg = Config(**{k: v for k, v in ckpt["config"].items()
                         if k in Config.__dataclass_fields__ and k in ("arch", "dropout", "classes")})
    fold_cfg.pretrained = False
    model = build_model(fold_cfg)
    model.load_state_dict(ckpt["model"])
    return model.to(device).eval(), ckpt["config"]["arch"]


class Masks:
    """Native-resolution Part 1 masks, loaded in DataLoader workers."""

    def __init__(self, paths):
        self.paths = list(paths)

    def __len__(self):
        return len(self.paths)

    def __getitem__(self, i):
        with Image.open(self.paths[i]) as m:
            return i, torch.from_numpy(np.asarray(m.convert("L")) > 127)


def _summary(df, cols, classes):
    """Per class: mean over all images, and mean and std of the per-fold means."""
    per_fold = df.groupby(["label", "fold"])[cols].mean()
    rows = []
    for label, g in df.groupby("label"):
        pf = per_fold.loc[label]
        row = {"class": classes[label], "n": len(g)}
        for c in cols:
            row[c] = g[c].mean()
            row[c + "_fold_std"] = pf[c].std()
        rows.append(row)
    return pd.DataFrame(rows)


def run_eval(cfg):
    t_start = time.time()
    cfg.work_dir.mkdir(parents=True, exist_ok=True)
    (cfg.work_dir / "config.json").write_text(json.dumps(cfg.to_dict(), indent=2))
    stage1 = find_stage1(cfg)
    print("stage 1 outputs:", stage1)

    splits = pd.read_csv(stage1 / "splits.csv", dtype={"dhash": str})
    index = data.load_index(cfg)
    assert index.image_id.tolist() == splits.image_id.tolist(), "image lists differ from stage 1"
    # file locations belong to this session, not to the one that trained
    splits["image_path"], splits["mask_path"] = index.image_path, index.mask_path
    array, _ = data.build_cache(cfg, index)
    _, eval_tf = data.make_transforms(cfg)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    amp = cfg.amp and device.type == "cuda"
    classes = list(cfg.classes)
    gen = torch.Generator().manual_seed(cfg.seed)
    size = (cfg.image_size, cfg.image_size)

    records, sanity_rows, cam_store = [], [], {}
    curve_sums = {}
    folds = sorted(int(p.parent.name[4:]) for p in stage1.glob("fold*/best.pt"))
    for fold in folds:
        t0 = time.time()
        model, arch = load_fold_model(stage1 / f"fold{fold}" / "best.pt", device)
        rows = np.flatnonzero(splits.fold.values == fold)
        if cfg.eval_limit:
            rows = rows[:cfg.eval_limit]
        labels = splits.label.values[rows]
        ds = data.CachedImages(array, rows, labels, eval_tf)
        dl = DataLoader(ds, batch_size=cfg.eval_batch_size, shuffle=False,
                        num_workers=cfg.num_workers)

        # --- maps for predicted and true class --------------------------------
        cam = gc.GradCAM(model, gc.target_layer(model, arch))
        probs, cam_pred, cam_true, xs = [], [], [], []
        for x, y in dl:
            x, y = x.to(device), y.to(device)
            with torch.no_grad():
                pred = model(x).argmax(1)
            p, (m_pred, m_true) = cam(x, [pred, y])
            probs.append(p.cpu())
            cam_pred.append(m_pred.cpu())
            cam_true.append(m_true.cpu())
        cam.remove()
        probs = torch.cat(probs).numpy()
        cam_pred, cam_true = torch.cat(cam_pred), torch.cat(cam_true)
        preds = probs.argmax(1)

        # the reloaded checkpoint should reproduce stage 1's test probabilities
        s1 = pd.read_csv(stage1 / f"fold{fold}" / "predictions.csv")
        s1 = s1[s1.role == "test"].set_index("image_id")
        ids = splits.image_id.values[rows]
        diff = np.abs(s1.loc[ids, [f"p_{c}" for c in classes]].values - probs).max()
        print(f"fold {fold}: {len(rows)} test images, max |p - stage 1 p| = {diff:.4f}")

        for j, r in enumerate(rows):
            cam_store[splits.image_id.values[r]] = (cam_pred[j].numpy(), cam_true[j].numpy())

        # --- localisation at native resolution --------------------------------
        mask_dl = DataLoader(Masks(splits.mask_path.values[rows]), batch_size=None,
                             num_workers=cfg.num_workers)
        loc = {}
        for j, mask in mask_dl:
            mask = mask.to(device)
            h, w = mask.shape
            res = {"pred": gc.localisation(gc.upsample(cam_pred[j].to(device), (h, w)), mask,
                                           cfg.iou_thresholds, cfg.cam_threshold)}
            if preds[j] != labels[j]:
                res["true"] = gc.localisation(gc.upsample(cam_true[j].to(device), (h, w)), mask,
                                              cfg.iou_thresholds, cfg.cam_threshold)
            centre = gc.localisation(gc.centre_map(h, w, cfg.centre_sigma, device), mask,
                                     cfg.iou_thresholds, cfg.cam_threshold)
            res["centre"] = centre
            res["mask_fraction"] = float(mask.float().mean())
            loc[j] = res

        # --- deletion and insertion --------------------------------------------
        for j in range(len(rows)):
            x, _ = ds[j]
            x = x.to(device)
            targets = [("pred", int(preds[j]), cam_pred[j])]
            if preds[j] != labels[j]:
                targets.append(("true", int(labels[j]), cam_true[j]))
            for target, cls, m in targets:
                sal = gc.upsample(m.to(device), size)
                cv = gc.curves(model, x, sal, cls, cfg.curve_steps, cfg.blur_kernel,
                               cfg.blur_sigma, gen, amp)
                rec = {"image_id": splits.image_id.values[rows[j]], "fold": fold,
                       "label": int(labels[j]), "pred": int(preds[j]), "target": target,
                       "target_class": cls, "p_target": float(probs[j, cls]),
                       "correct": bool(preds[j] == labels[j]),
                       "mask_fraction": loc[j]["mask_fraction"]}
                rec.update({k: v for k, v in loc[j][target].items()})
                if target == "pred":
                    rec.update({"centre_" + k: v for k, v in loc[j]["centre"].items()})
                for k, v in cv.items():
                    rec[k + "_auc"] = gc.curve_auc(v)
                    if target == "pred":
                        key = (int(labels[j]), k)
                        curve_sums[key] = curve_sums.get(key, 0) + v
                records.append(rec)

        # --- cascading randomisation ------------------------------------------
        ref224 = gc.upsample(cam_pred.to(device), size)
        for block, rmodel in gc.randomised_copies(model, cfg.sanity_blocks, cfg.seed + fold):
            rcam = gc.GradCAM(rmodel, gc.target_layer(rmodel, arch))
            k = 0
            for x, _ in dl:
                x = x.to(device)
                cls = torch.as_tensor(preds[k:k + len(x)], device=device)
                _, (m,) = rcam(x, [cls])
                m224 = gc.upsample(m, size)
                for b in range(len(x)):
                    sanity_rows.append({
                        "image_id": splits.image_id.values[rows[k + b]], "fold": fold,
                        "label": int(labels[k + b]), "block": block,
                        "spearman": gc.spearman(ref224[k + b], m224[b]),
                        "ssim": gc.ssim(ref224[k + b], m224[b]),
                        "empty": bool(m[b].max() == 0)})
                k += len(x)
            rcam.remove()
        print(f"fold {fold}: done in {time.time() - t0:.0f}s")

    # --- save ------------------------------------------------------------------
    per_image = pd.DataFrame(records)
    per_image.to_csv(cfg.work_dir / "per_image.csv", index=False)
    sanity = pd.DataFrame(sanity_rows)
    sanity.to_csv(cfg.work_dir / "sanity.csv", index=False)
    ids = sorted(cam_store)
    np.savez_compressed(cfg.work_dir / "cams.npz", image_id=np.array(ids),
                        cam_pred=np.stack([cam_store[i][0] for i in ids]),
                        cam_true=np.stack([cam_store[i][1] for i in ids]))

    curve_rows = []
    for label in range(len(classes)):
        n = (per_image[(per_image.target == "pred")].label == label).sum()
        if not n:
            continue
        for kind in ("deletion", "insertion", "deletion_random", "insertion_random"):
            mean = curve_sums[(label, kind)] / n
            for step, v in enumerate(mean):
                curve_rows.append({"class": classes[label], "curve": kind,
                                   "fraction": step / cfg.curve_steps, "p": float(v)})
    curves_mean = pd.DataFrame(curve_rows)
    curves_mean.to_csv(cfg.work_dir / "curves_mean.csv", index=False)

    head = per_image[per_image.target == "pred"]
    loc_cols = ["energy", "iou", "centre_energy", "centre_iou", "mask_fraction"]
    loc_sum = _summary(head, loc_cols, classes)
    loc_sum.to_csv(cfg.work_dir / "summary_localisation.csv", index=False)
    faith_cols = ["deletion_auc", "deletion_random_auc", "insertion_auc", "insertion_random_auc"]
    faith_sum = _summary(head, faith_cols, classes)
    faith_sum.to_csv(cfg.work_dir / "summary_faithfulness.csv", index=False)

    wrong = per_image[~per_image.correct].pivot_table(
        index=["image_id", "label", "fold"], columns="target",
        values=["energy", "iou", "deletion_auc", "insertion_auc"]).reset_index()
    wrong.columns = ["_".join(c).strip("_") for c in wrong.columns]
    mis_cols = [c for c in wrong.columns if c.endswith(("_pred", "_true"))]
    mis_sum = (_summary(wrong, mis_cols, classes) if len(wrong)
               else pd.DataFrame())
    mis_sum.to_csv(cfg.work_dir / "summary_misclassified.csv", index=False)

    san_sum = (sanity.groupby(["label", "block"], sort=False)
               .agg(spearman=("spearman", "mean"), ssim=("ssim", "mean"),
                    empty=("empty", "mean"), n=("spearman", "size")).reset_index())
    san_sum["order"] = san_sum.block.map({b: i for i, b in enumerate(cfg.sanity_blocks)})
    san_sum = san_sum.sort_values(["label", "order"]).drop(columns="order")
    san_sum.insert(0, "class", san_sum.label.map(dict(enumerate(classes))))
    san_sum = san_sum.drop(columns="label")
    san_sum.to_csv(cfg.work_dir / "summary_sanity.csv", index=False)

    _figures(cfg, array, splits, per_image, cam_store, curves_mean, san_sum, classes)

    pd.set_option("display.width", 200)
    print("\nlocalisation, predicted-class maps (energy and IoU higher is better)")
    print(loc_sum.round(3).to_string(index=False))
    print("\nfaithfulness, predicted-class maps (deletion lower, insertion higher is better)")
    print(faith_sum.round(3).to_string(index=False))
    print("\nmisclassified images: predicted-class vs true-class maps")
    print(mis_sum.round(3).to_string(index=False))
    print("\nsanity: similarity to the original map after cascading randomisation")
    print(san_sum.round(3).to_string(index=False))
    print(f"\nstage 2 finished in {time.time() - t_start:.0f}s")
    return loc_sum, faith_sum, mis_sum, san_sum


def _figures(cfg, array, splits, per_image, cam_store, curves_mean, san_sum, classes):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    # example overlays: first n correct test images of each class
    n = cfg.n_examples
    head = per_image[(per_image.target == "pred") & per_image.correct]
    fig, axes = plt.subplots(len(classes), n, figsize=(2.6 * n, 2.6 * len(classes)), squeeze=False)
    pos = {iid: i for i, iid in enumerate(splits.image_id)}
    for c, name in enumerate(classes):
        ids = head[head.label == c].image_id.tolist()[:n]
        for k in range(n):
            ax = axes[c][k]
            ax.axis("off")
            if k >= len(ids):
                continue
            i = pos[ids[k]]
            img = np.asarray(array[i])
            s = img.shape[0]
            heat = gc.upsample(torch.from_numpy(cam_store[ids[k]][0]), (s, s)).numpy()
            with Image.open(splits.mask_path.values[i]) as m:
                mask = np.asarray(m.convert("L").resize((s, s), Image.NEAREST)) > 127
            ax.imshow(img)
            ax.imshow(heat, cmap="jet", alpha=0.4, vmin=0, vmax=1)
            ax.contour(mask, levels=[0.5], colors="white", linewidths=1)
            ax.set_title(f"{name} {ids[k][-7:]}", fontsize=8)
    fig.tight_layout()
    fig.savefig(cfg.work_dir / "examples.png", dpi=120)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    for ax, kind in zip(axes, ("deletion", "insertion")):
        for name in classes:
            for suffix, style in (("", "-"), ("_random", ":")):
                d = curves_mean[(curves_mean["class"] == name) & (curves_mean.curve == kind + suffix)]
                if len(d):
                    ax.plot(d.fraction, d.p, style, label=f"{name}{' random' if suffix else ''}")
        ax.set_xlabel("fraction of pixels " + ("removed" if kind == "deletion" else "inserted"))
        ax.set_ylabel("probability of predicted class")
        ax.set_title(kind)
        ax.legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(cfg.work_dir / "curves.png", dpi=120)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    for ax, metric in zip(axes, ("spearman", "ssim")):
        for name in classes:
            d = san_sum[san_sum["class"] == name]
            ax.plot(list(d.block), list(d[metric]), marker="o", label=name)
        ax.set_xlabel("randomised down to (cumulative)")
        ax.set_ylabel(f"{metric} with original map")
        ax.set_ylim(-0.2, 1.0)
        ax.legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(cfg.work_dir / "sanity.png", dpi=120)
    plt.close(fig)
