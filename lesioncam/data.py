"""Finding the ISIC 2017 files, reading labels, and the image cache.

The download notebook leaves the official layout:

    ISIC-2017_{Training,Validation,Test_v2}_Data/ISIC_xxxxxxx.jpg
    ISIC-2017_{...}_Part1_GroundTruth/ISIC_xxxxxxx_segmentation.png
    ISIC-2017_{...}_Part3_GroundTruth.csv

Once saved as a Kaggle Dataset this sits somewhere under /kaggle/input, possibly
one or two folders deeper than expected, so files are located by name rather
than by a fixed path. Images can also be read straight from the official
ISIC-2017_*_Data.zip archives (as left by download.fetch); such an image's
path is written "<archive>!<member>".
"""
import csv
import io
import re
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image

PARTITIONS = ("Training", "Validation", "Test_v2")
LABELS_CSV = "ISIC-2017_{}_Part3_GroundTruth.csv"


def find_data_root(cfg):
    """Folder holding the three Part 3 CSVs, or raise with what was searched."""
    if cfg.data_root is not None:
        return cfg.data_root
    target = LABELS_CSV.format("Training")
    hits = sorted(cfg.input_root.rglob(target))
    if not hits:
        raise FileNotFoundError(
            f"No {target} under {cfg.input_root}. Attach the ISIC 2017 dataset "
            "to the notebook, or set cfg.data_root.")
    if len(hits) > 1:
        print("several copies found, using the first:", *hits, sep="\n  ")
    return hits[0].parent


def load_index(cfg):
    """One row per image: image_id, partition, label, image path, mask path."""
    root = find_data_root(cfg)
    images = {p.stem: str(p) for p in root.rglob("ISIC_*.jpg")}
    for zp in sorted(root.rglob("ISIC-2017_*_Data.zip")):
        with zipfile.ZipFile(zp) as z:
            for name in z.namelist():
                m = re.search(r"(ISIC_\d+)\.jpg$", name)
                if m and m.group(1) not in images:
                    images[m.group(1)] = f"{zp}!{name}"
    masks = {p.stem.replace("_segmentation", ""): p
             for p in root.rglob("ISIC_*_segmentation.png")}

    rows = []
    for part in PARTITIONS:
        path = root / LABELS_CSV.format(part)
        if not path.exists():
            raise FileNotFoundError(path)
        with open(path, newline="") as f:
            for r in csv.DictReader(f):
                mel = float(r["melanoma"])
                sk = float(r["seborrheic_keratosis"])
                # both zero means nevus; the label is implicit in Part 3
                label = 0 if mel > 0.5 else 1 if sk > 0.5 else 2
                iid = r["image_id"]
                rows.append({
                    "image_id": iid,
                    "partition": part,
                    "label": label,
                    "image_path": images.get(iid, ""),
                    "mask_path": str(masks.get(iid, "")),
                })

    df = pd.DataFrame(rows)
    missing = df[df.image_path == ""]
    if len(missing):
        raise FileNotFoundError(f"{len(missing)} labelled images have no jpg, "
                                f"e.g. {missing.image_id.iloc[0]}")
    no_mask = (df.mask_path == "").sum()
    if no_mask:
        print(f"warning: {no_mask} images have no Part 1 mask")
    return df.sort_values("image_id").reset_index(drop=True)


# ---- one pass over the full-resolution images -------------------------------

def _dhash(img, size):
    """Difference hash: grey, (size+1) x size, compare horizontal neighbours."""
    g = img.convert("L").resize((size + 1, size), Image.LANCZOS)
    a = np.asarray(g, dtype=np.int16)
    bits = (a[:, 1:] > a[:, :-1]).ravel()
    return np.packbits(bits).tobytes()


def open_image(path):
    """Open a jpg on disk, or one inside a zip given as "<archive>!<member>"."""
    if "!" in path:
        archive, member = path.split("!", 1)
        with zipfile.ZipFile(archive) as z:
            data = z.read(member)
        return Image.open(io.BytesIO(data))
    return Image.open(path)


def _process_one(args):
    path, hash_size, cache_size = args
    with open_image(path) as im:
        im = im.convert("RGB")
        w, h = im.size
        h_bytes = _dhash(im, hash_size)
        small = np.asarray(im.resize((cache_size, cache_size), Image.BILINEAR,
                                     reducing_gap=3.0), dtype=np.uint8)
    return h_bytes, w, h, small


def build_cache(cfg, index):
    """Decode every image once: difference hash, native size, resized copy.

    Writes cache_dir/images_{cache_size}.npy (N x S x S x 3 uint8, rows in
    index order) and cache_dir/meta.csv. Reuses them if they already match.
    """
    cfg.cache_dir.mkdir(parents=True, exist_ok=True)
    arr_path = cfg.cache_dir / f"images_{cfg.cache_size}.npy"
    meta_path = cfg.cache_dir / "meta.csv"
    if arr_path.exists() and meta_path.exists():
        meta = pd.read_csv(meta_path, dtype={"dhash": str})
        if meta.image_id.tolist() == index.image_id.tolist():
            print("cache: reusing", arr_path)
            return np.load(arr_path, mmap_mode="r"), meta

    n, s = len(index), cfg.cache_size
    out = np.lib.format.open_memmap(arr_path, mode="w+", dtype=np.uint8,
                                    shape=(n, s, s, 3))
    hashes, widths, heights = [], [], []
    jobs = [(p, cfg.hash_size, s) for p in index.image_path]
    with ProcessPoolExecutor(max_workers=max(1, cfg.num_workers)) as ex:
        for i, (hb, w, h, small) in enumerate(ex.map(_process_one, jobs, chunksize=8)):
            out[i] = small
            hashes.append(hb.hex())
            widths.append(w)
            heights.append(h)
            if (i + 1) % 250 == 0 or i + 1 == n:
                print(f"\rcache: {i + 1}/{n}", end="", flush=True)
    print()
    out.flush()
    del out

    meta = pd.DataFrame({"image_id": index.image_id, "dhash": hashes,
                         "width": widths, "height": heights})
    meta.to_csv(meta_path, index=False)
    return np.load(arr_path, mmap_mode="r"), meta


# ---- torch dataset ----------------------------------------------------------

def make_transforms(cfg):
    from torchvision import transforms as T

    mean, std = (0.485, 0.456, 0.406), (0.229, 0.224, 0.225)
    train = T.Compose([
        T.RandomResizedCrop(cfg.image_size, scale=cfg.crop_scale, ratio=(0.8, 1.25)),
        T.RandomHorizontalFlip(),
        T.RandomVerticalFlip(),
        T.RandomApply([T.RandomRotation((90, 90))], p=0.5),
        T.ColorJitter(0.2, 0.2, 0.1, 0.02),
        T.ToTensor(),
        T.Normalize(mean, std),
    ])
    # whole image, no crop: keeps the geometry a plain resize of the original
    evaluate = T.Compose([
        T.Resize((cfg.image_size, cfg.image_size)),
        T.ToTensor(),
        T.Normalize(mean, std),
    ])
    return train, evaluate


class CachedImages:
    """Torch-style dataset over rows of the cache array."""

    def __init__(self, array, rows, labels, transform):
        self.array = array
        self.rows = np.asarray(rows)
        self.labels = np.asarray(labels)
        self.transform = transform

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, i):
        img = Image.fromarray(np.asarray(self.array[self.rows[i]]))
        return self.transform(img), int(self.labels[i])
