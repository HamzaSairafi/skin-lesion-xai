"""All settings for every stage live here.

A Kaggle notebook builds a Config, overrides a field or two if needed, and
passes it to the stage it runs. Nothing else in the package reads settings
from anywhere else.
"""
from dataclasses import dataclass, field, asdict
from pathlib import Path

CLASSES = ("MEL", "SK", "NV")


@dataclass
class Config:
    # ---- paths -------------------------------------------------------------
    # Folder that contains the extracted ISIC 2017 data. None means search
    # /kaggle/input for it (see data.find_data_root).
    data_root: Path | None = None
    input_root: Path = Path("/kaggle/input")
    # Where download.fetch puts the official files when the notebook fetches
    # them itself. /tmp rather than /kaggle/working, so the 13 GB of archives
    # is not counted against (or saved with) the notebook output.
    raw_dir: Path = Path("/tmp/isic2017")
    # Everything a stage writes goes under here, so that the notebook output
    # can be saved as a Kaggle Dataset and attached to the next stage.
    work_dir: Path = Path("/kaggle/working/outputs")
    # Resized image cache. Kept out of /kaggle/working so it is not saved with
    # the outputs; it is rebuilt in a few minutes when missing.
    cache_dir: Path = Path("/tmp/cache")

    # ---- near-duplicate clusters and splits --------------------------------
    hash_size: int = 8          # difference hash of hash_size x hash_size bits
    hash_max_distance: int = 5  # Hamming distance at or below this = same cluster
    n_folds: int = 5            # cluster-level stratified folds over all 2,750 images
    val_fraction: float = 0.125  # share of the non-test clusters held out for model selection
    folds_to_run: tuple = (0, 1, 2, 3, 4)
    seed: int = 42

    # ---- images ------------------------------------------------------------
    # Every image is resized (not cropped) to cache_size x cache_size once.
    # Evaluation resizes that to image_size x image_size, so the network
    # always sees the whole field of view and a heatmap maps back to the
    # native image by a plain resize.
    cache_size: int = 256
    image_size: int = 224
    crop_scale: tuple = (0.6, 1.0)  # RandomResizedCrop area range, training only

    # ---- model -------------------------------------------------------------
    arch: str = "resnet50"      # or "efficientnet_b0"
    pretrained: bool = True     # ImageNet weights from torchvision
    dropout: float = 0.2

    # ---- imbalance ---------------------------------------------------------
    # "weighted_ce": inverse-frequency class weights in the loss
    # "sampler":     balanced WeightedRandomSampler, plain loss
    # "both":        both at once (tends to over-correct)
    # "none":        neither
    imbalance: str = "weighted_ce"

    # ---- optimisation ------------------------------------------------------
    epochs: int = 40
    batch_size: int = 32
    lr: float = 3e-4
    weight_decay: float = 1e-4
    warmup_epochs: int = 1
    patience: int = 12          # early stopping on validation macro AUC
    # Validation AUC on ~50 melanomas is noisy in the first few epochs; a
    # checkpoint from before this epoch is never kept.
    select_from_epoch: int = 5
    amp: bool = True            # mixed precision on CUDA
    num_workers: int = 4
    label_smoothing: float = 0.0

    # ---- Grad-CAM evaluation (stage 2) -------------------------------------
    # Folder holding stage 1's splits.csv and fold*/best.pt. None means search
    # /kaggle/input for it (the training notebook attached as an input).
    stage1_dir: Path | None = None
    cam_threshold: float = 0.5   # heatmap >= this fraction of its max counts as "on"
    iou_thresholds: tuple = (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9)
    centre_sigma: float = 0.25   # reference map: Gaussian at the image centre, sigma as a
                                 # fraction of width and height
    curve_steps: int = 100       # deletion / insertion: pixels changed in this many steps
    blur_kernel: int = 11        # insertion starts from a Gaussian-blurred copy
    blur_sigma: float = 5.0
    # Cascading randomisation, top of the network first. Each entry is
    # randomised on top of all the ones before it.
    sanity_blocks: tuple = ("fc", "layer4", "layer3", "layer2", "layer1", "conv1")
    eval_batch_size: int = 16
    eval_limit: int | None = None  # images per fold, for quick tests only
    n_examples: int = 4            # example overlays per class in the figure

    classes: tuple = field(default=CLASSES)

    def __post_init__(self):
        for name in ("data_root", "input_root", "raw_dir", "work_dir", "cache_dir", "stage1_dir"):
            v = getattr(self, name)
            if v is not None:
                setattr(self, name, Path(v))

    def to_dict(self):
        d = asdict(self)
        return {k: str(v) if isinstance(v, Path) else v for k, v in d.items()}
