# Downloads ISIC 2017 once into this notebook's output, so the GPU notebooks
# can attach it (kernel_sources) and run with internet off. CPU, internet on.
import shutil, sys
from pathlib import Path

hits = sorted((p.parent for p in Path("/kaggle/input").rglob("download.py")
               if (p.parent / "config.py").exists()),
              key=lambda d: len(list(d.glob("*.py"))), reverse=True)
code_dir = Path("/tmp/code")
(code_dir / "lesioncam").mkdir(parents=True, exist_ok=True)
for f in hits[0].glob("*.py"):
    shutil.copy(f, code_dir / "lesioncam" / f.name)
sys.path.insert(0, str(code_dir))

from lesioncam import Config
from lesioncam.download import fetch

cfg = Config(raw_dir=Path("/kaggle/working/isic2017"))
root = fetch(cfg)
# The mask zips are extracted by fetch; the zips themselves are not needed.
for z in root.glob("ISIC-2017_*_Part1_GroundTruth.zip"):
    z.unlink()
total = sum(f.stat().st_size for f in root.rglob("*") if f.is_file())
print(f"done: {total / 1e9:.1f} GB in {root}")
