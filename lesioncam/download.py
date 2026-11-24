"""Fetch ISIC 2017 from the official challenge bucket into cfg.raw_dir.

Image archives are kept as zips and read in place by data.build_cache, so
the 13 GB of images is never extracted. Masks and labels are
small and are extracted. A file that already exists with the expected size
is skipped, so a rerun in the same session costs nothing.
"""
import shutil
import time
import urllib.request
import zipfile

BASE = "https://isic-archive.s3.amazonaws.com/challenges/2017"
PARTITIONS = ("Training", "Validation", "Test_v2")


def _size(url):
    req = urllib.request.Request(url, method="HEAD")
    with urllib.request.urlopen(req, timeout=60) as r:
        # A moved file is answered with a small HTML page, not an error.
        if r.headers.get("Content-Type", "").startswith("text/html"):
            raise IOError(f"{url} returned an HTML page; the file may have moved")
        return int(r.headers["Content-Length"])


def _get(url, out, retries=4):
    expected = _size(url)
    if out.exists() and out.stat().st_size == expected:
        print(f"  have {out.name}")
        return out
    tmp = out.with_suffix(out.suffix + ".part")
    for attempt in range(retries + 1):
        try:
            t0 = time.time()
            with urllib.request.urlopen(url, timeout=120) as r, open(tmp, "wb") as f:
                shutil.copyfileobj(r, f, length=8 << 20)
            if tmp.stat().st_size != expected:
                raise IOError(f"got {tmp.stat().st_size} bytes, expected {expected}")
            tmp.replace(out)
            print(f"  got  {out.name}  {expected / 1e6:,.0f} MB in {time.time() - t0:.0f}s")
            return out
        except Exception as e:
            if attempt == retries:
                raise
            wait = 2 ** (attempt + 1)
            print(f"  retry {out.name} in {wait}s ({type(e).__name__}: {e})")
            time.sleep(wait)


def fetch(cfg):
    """Download labels, masks and image zips. Sets and returns cfg.data_root.

    If the data is already attached under cfg.input_root (the output of the
    isic2017-data notebook), that copy is used and nothing is downloaded, so
    a GPU notebook can run with internet off.
    """
    from .data import find_data_root
    try:
        cfg.data_root = find_data_root(cfg)
        print("using attached ISIC 2017 data:", cfg.data_root)
        return cfg.data_root
    except FileNotFoundError:
        pass
    root = cfg.raw_dir
    root.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(root).free / 1e9
    print(f"downloading ISIC 2017 to {root} ({free:,.0f} GB free)")
    if free < 14 and not (root / "ISIC-2017_Test_v2_Data.zip").exists():
        raise OSError(f"only {free:.0f} GB free in {root}, the archives need about 13 GB")
    for part in PARTITIONS:
        _get(f"{BASE}/ISIC-2017_{part}_Part3_GroundTruth.csv",
             root / f"ISIC-2017_{part}_Part3_GroundTruth.csv")
        masks = _get(f"{BASE}/ISIC-2017_{part}_Part1_GroundTruth.zip",
                     root / f"ISIC-2017_{part}_Part1_GroundTruth.zip")
        if not (root / masks.stem).exists():
            with zipfile.ZipFile(masks) as z:
                z.extractall(root)
        _get(f"{BASE}/ISIC-2017_{part}_Data.zip", root / f"ISIC-2017_{part}_Data.zip")
    cfg.data_root = root
    return root
