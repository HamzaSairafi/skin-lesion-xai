"""Offline preparation and evidence for the pinned Run 3 research pipeline."""

import argparse
from collections import Counter
import csv
import hashlib
from importlib.metadata import version
from itertools import combinations
import json
import math
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
BASELINE = "77ef5b3"
HISTORY = ROOT / "results" / "run3"
PATH_FIELDS = {"data_root", "input_root", "raw_dir", "work_dir", "cache_dir"}
ASSIGNMENT_FIELDS = (
    "partition", "label", "width", "height", "dhash", "cluster", "cluster_size", "fold",
)
ROLES = ("train", "val", "test")


def effective_config(baseline, **paths):
    if paths.keys() - PATH_FIELDS:
        raise ValueError("Only machine paths may be remapped")
    return {**baseline, **{key: str(path) for key, path in paths.items()}}


def verify_recorded_config(actual, recorded):
    changed = [key for key, value in recorded.items()
               if key not in actual or json.dumps(actual[key]) != json.dumps(value)]
    if changed:
        raise ValueError(f"Recorded settings changed: {', '.join(sorted(changed))}")


def compare_assignments(actual, reference):
    if actual.image_id.duplicated().any() or reference.image_id.duplicated().any():
        raise ValueError("Duplicate image ID in assignment records")
    actual = actual.set_index("image_id")
    reference = reference.set_index("image_id")
    ids = actual.index.intersection(reference.index)
    differences = {}
    for key, missing in (
        ("missing_ids", reference.index.difference(actual.index)),
        ("unexpected_ids", actual.index.difference(reference.index)),
    ):
        if len(missing):
            differences[key] = {"count": len(missing), "examples": missing[:10].tolist()}
    for field in ASSIGNMENT_FIELDS:
        left, right = actual.loc[ids, field], reference.loc[ids, field]
        changed = ids[left.ne(right)]
        if len(changed):
            differences[field] = {
                "count": len(changed),
                "examples": [
                    {"image_id": image, "actual": str(left[image]), "historical": str(right[image])}
                    for image in changed[:10]
                ],
            }
    return differences


def compare_roles(actual, expected, clusters):
    assigned = Counter(image for ids in actual.values() for image in ids)
    if set(actual) != set(ROLES) or assigned != Counter(clusters.keys()):
        return {"partition": "Roles must cover every image exactly once"}
    differences = {}
    for role in ROLES:
        observed, reference = set(actual[role]), set(expected[role])
        if observed != reference or len(reference) != len(expected[role]):
            differences.setdefault("membership", {})[role] = {
                "missing": sorted(reference - observed), "unexpected": sorted(observed - reference),
                "duplicate_historical_ids": len(expected[role]) - len(reference),
            }
    for left, right in combinations(ROLES, 2):
        crossing = {clusters[i] for i in actual[left]} & {clusters[i] for i in actual[right]}
        if crossing:
            differences.setdefault("cluster_leakage", {})[f"{left}/{right}"] = sorted(crossing)
    return differences


def validation_auc(raw):
    try:
        score = float(raw)
    except (TypeError, ValueError):
        raise ValueError("Invalid validation macro AUC") from None
    if isinstance(raw, bool) or not math.isfinite(score) or not 0 <= score <= 1:
        raise ValueError("Invalid validation macro AUC")
    return score


def epoch_number(raw):
    if type(raw) is int and raw >= 0:
        return raw
    if isinstance(raw, str) and re.fullmatch(r"[0-9]+", raw):
        return int(raw)
    raise ValueError(f"Invalid epoch: {raw!r}")


def eligible_epoch(history, first_epoch):
    first_epoch = epoch_number(first_epoch)
    epochs = {}
    for row in history:
        epoch = epoch_number(row["epoch"])
        if epoch in epochs:
            raise ValueError("Duplicate epoch in validation history")
        epochs[epoch] = validation_auc(row["macro_auc"])
    eligible = [(epoch, score) for epoch, score in epochs.items() if epoch >= first_epoch]
    if not eligible:
        raise ValueError("No eligible validation epoch")
    return min(eligible, key=lambda pair: (-pair[1], pair[0]))


def winning_fold(candidates, folds):
    if Counter(row["fold"] for row in candidates) != Counter(folds):
        raise ValueError("Missing, duplicate or unexpected fold candidates")
    return min(candidates, key=lambda row: (-validation_auc(row["validation_macro_auc"]), row["fold"]))


def require_fresh(work, cache, dataset):
    paths = [path.resolve() for path in (work, cache, dataset)]
    if any(left.is_relative_to(right) or right.is_relative_to(left)
           for left, right in combinations(paths, 2)):
        raise ValueError("The dataset, reproduction and cache paths must be distinct and disjoint")
    for path, permitted in ((work, {"input-record.json"}), (cache, set())):
        if path.exists() and (not path.is_dir() or {entry.name for entry in path.iterdir()} - permitted):
            raise ValueError(f"Refusing stale or incompatible output in {path}")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def assignment_digest(assignments):
    canonical = assignments.sort_values("image_id").loc[:, ["image_id", *ASSIGNMENT_FIELDS]]
    return hashlib.sha256(canonical.to_csv(index=False, lineterminator="\n").encode()).hexdigest()


def write_json(path, payload):
    path.write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, encoding="utf-8").strip()


def verify_baseline(package_file):
    if Path(package_file).resolve().parent != ROOT / "lesioncam":
        raise ValueError("The imported lesioncam package does not come from this checkout")
    changed = git("diff", "--name-only", BASELINE, "--", "lesioncam", "notebooks", "kaggle", "results")
    untracked = git("ls-files", "--others", "--exclude-standard", "--", "lesioncam")
    if changed or untracked:
        raise ValueError("Research inputs or package differ from the pinned baseline")
    return git("rev-parse", BASELINE)


def inventory(dataset, work):
    import lesioncam
    from lesioncam import Config, data
    from lesioncam.download import BASE, PARTITIONS

    require_workspace_path(work, ROOT / "outputs/reproductions")
    require_workspace_path(dataset, ROOT / "data")
    source_revision = verify_baseline(lesioncam.__file__)
    target = work / "input-record.json"
    if target.exists():
        raise ValueError(f"An acquisition record already exists at {target}")
    if any(path.suffix in {".part", ".ranges"} for path in dataset.iterdir()):
        raise ValueError("ISIC acquisition still has incomplete transfers")
    artifacts = []
    for partition in PARTITIONS:
        for suffix in ("Data.zip", "Part1_GroundTruth.zip", "Part3_GroundTruth.csv"):
            name = f"ISIC-2017_{partition}_{suffix}"
            path = dataset / name
            artifacts.append({"name": name, "bytes": path.stat().st_size,
                              "sha256": digest(path), "source": f"{BASE}/{name}"})
    index = data.load_index(Config(data_root=dataset))
    counts = index.partition.value_counts().to_dict()
    if (counts != {"Training": 2000, "Validation": 150, "Test_v2": 600}
            or index.image_id.duplicated().any() or index.mask_path.eq("").any()):
        raise ValueError("The local copy does not contain the complete labeled and masked dataset")
    hardware = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=name,driver_version,memory.total", "--format=csv,noheader"],
        encoding="utf-8",
    ).strip()
    work.mkdir(parents=True, exist_ok=True)
    write_json(target, {
        "status": "acquired", "dataset": str(dataset), "baseline_revision": source_revision,
        "config_sha256": digest(HISTORY / "config.json"),
        "authorization": "ISIC Challenge 2017 catalog lists the Task 1 and Task 3 data under CC0",
        "license_source": "https://challenge.isic-archive.com/data/#2017",
        "redistribution": "CC0 for the listed challenge files. The project keeps inputs local and out of Git.",
        "archives": artifacts, "artifact_bytes": sum(item["bytes"] for item in artifacts),
        "partition_counts": counts, "free_disk_bytes": shutil.disk_usage(dataset).free,
        "training_hardware": hardware,
    })
    print(f"Recorded {len(artifacts)} files covering {len(index)} images in {target}")


def require_workspace_path(path, allowed):
    if path == allowed or not path.is_relative_to(allowed):
        raise ValueError(f"Use a child directory of {allowed}")


def verify_environment():
    import torch
    import torchvision

    record = json.loads((ROOT / "outputs/setup/training-env.json").read_text(encoding="utf-8"))
    current = {
        "python": platform.python_version(), "torch": torch.__version__, "torchvision": torchvision.__version__,
    }
    if (
        Path(record["training_interpreter"]).resolve() != Path(sys.executable).resolve()
        or any(record[name] != value for name, value in current.items())
        or not torch.cuda.is_available()
        or any(digest(ROOT / name) != sha for name, sha in record["lock_sha256"].items())
    ):
        raise ValueError("Run preparation with the recorded CUDA interpreter and verified locks")
    for name in record["lock_sha256"]:
        for line in (ROOT / name).read_text(encoding="utf-8").splitlines():
            if "==" in line:
                package, expected = line.split("==", 1)
                if version(package) != expected:
                    raise ValueError(f"Installed package differs from training lock: {package}")
    return {**current, "interpreter": sys.executable, "cuda": torch.version.cuda,
            "device": torch.cuda.get_device_name(), "lock_sha256": record["lock_sha256"]}


def verify_initialization(config):
    import torch
    from torchvision.models import ResNet50_Weights
    from lesioncam.model import build_model

    weights = ResNet50_Weights.IMAGENET1K_V2
    artifact = Path(torch.hub.get_dir()) / "checkpoints" / weights.url.rsplit("/", 1)[-1]
    sha = digest(artifact)
    if not sha.startswith(artifact.stem.rsplit("-", 1)[-1]):
        raise ValueError("Cached V2 weights do not match the torchvision checksum prefix")
    model = build_model(config).eval().cuda()
    with torch.no_grad():
        result = model(torch.zeros(1, 3, config.image_size, config.image_size, device="cuda"))
        if result.shape != (1, len(config.classes)) or not torch.isfinite(result).all().item():
            raise ValueError("V2 model construction produced an invalid CUDA output")
    return {"identifier": str(weights), "source": weights.url, "path": str(artifact), "sha256": sha}


def verify_masks(index, assignments):
    from PIL import Image

    dimensions = assignments.set_index("image_id")[["width", "height"]]
    for row in index.itertuples():
        if not row.mask_path:
            raise ValueError(f"Missing Part 1 mask for {row.image_id}")
        if Path(row.mask_path).stem != f"{row.image_id}_segmentation":
            raise ValueError(f"Mask association differs for {row.image_id}")
        with Image.open(row.mask_path) as mask:
            mask.load()
            if mask.size != tuple(dimensions.loc[row.image_id]):
                raise ValueError(f"Mask dimensions differ from image {row.image_id}")


def audit_folds(config, assignments):
    from lesioncam.splits import fold_roles

    clusters = dict(zip(assignments.image_id, assignments.cluster, strict=True))
    folds = {}
    for fold in config.folds_to_run:
        positions = fold_roles(config, assignments, fold)
        roles = {role: assignments.iloc[rows].image_id.tolist()
                 for role, rows in zip(ROLES, positions, strict=True)}
        # Historical prediction scores are deliberately excluded from the read.
        historical = pd.read_csv(HISTORY / f"fold{fold}/predictions.csv", usecols=["image_id", "role"])
        if set(historical.role) != {"val", "test"}:
            raise ValueError(f"Unexpected historical role labels in fold {fold}")
        expected = {role: historical.loc[historical.role.eq(role), "image_id"].tolist()
                    for role in ("val", "test")}
        expected["train"] = sorted(clusters.keys() - set(expected["val"] + expected["test"]))
        differences = compare_roles(roles, expected, clusters)
        counts = {role: len(images) for role, images in roles.items()}
        if tuple(counts.values()) != (1925, 275, 550):
            differences["role_counts"] = counts
        folds[fold] = {
            "counts": counts, "membership_matches": not ({"partition", "membership"} & differences.keys()),
            "clusters_disjoint": not ({"partition", "cluster_leakage"} & differences.keys()),
            "differences": differences,
            "assignment_sha256": hashlib.sha256(json.dumps(
                {role: sorted(images) for role, images in roles.items()}, sort_keys=True,
            ).encode()).hexdigest(),
        }
    return folds


def prepare(dataset, work, cache):
    import lesioncam
    from lesioncam import Config, data, splits

    for path, allowed in ((work, ROOT / "outputs/reproductions"), (cache, ROOT / "cache")):
        require_workspace_path(path, allowed)
    require_fresh(work, cache, dataset)
    work.mkdir(parents=True, exist_ok=True)
    report = {
        "status": "failed", "command": [sys.executable, "-m", "tools.reproduce_run3", *sys.argv[1:]],
        "checks": dict.fromkeys(("baseline", "environment", "configuration", "dataset",
                                 "decoding", "masks", "splits", "roles", "initialization"), "not performed"),
        "differences": {},
    }
    check = "baseline"
    try:
        report["source_revision"] = verify_baseline(lesioncam.__file__)
        report["checks"][check] = "passed"
        check = "environment"
        report["training_environment"] = verify_environment()
        report["checks"][check] = "passed"
        check = "configuration"
        original = HISTORY / "config.json"
        baseline = json.loads(original.read_text(encoding="utf-8"))
        planned = effective_config(baseline, data_root=dataset, input_root=dataset,
                                   raw_dir=dataset, work_dir=work / "folds", cache_dir=cache)
        config = Config(**planned)
        effective = work / "effective-config.json"
        write_json(effective, config.to_dict())
        normalized = json.loads(effective.read_text(encoding="utf-8"))
        verify_recorded_config(normalized, planned)
        report["configurations"] = {
            "original": {"path": str(original), "sha256": digest(original)},
            "effective": {"path": str(effective), "sha256": digest(effective)},
            "path_remaps": {field: normalized[field] for field in sorted(PATH_FIELDS)},
            "unrecorded_stage_two_defaults": {key: normalized[key] for key in sorted(normalized.keys() - planned.keys())},
        }
        report["checks"][check] = "passed"
        check = "dataset"
        record = json.loads((work / "input-record.json").read_text(encoding="utf-8"))
        if (record["status"] != "acquired" or Path(record["dataset"]).resolve() != dataset
                or record["config_sha256"] != report["configurations"]["original"]["sha256"]
                or record["baseline_revision"] != report["source_revision"]
                or not record["archives"]):
            raise ValueError("The acquisition record does not identify these Run 3 inputs")
        report["dataset"] = record
        for artifact in record["archives"]:
            path = dataset / artifact["name"]
            if (path.parent != dataset or path.stat().st_size != artifact["bytes"]
                    or digest(path) != artifact["sha256"]):
                raise ValueError(f"Research input changed since acquisition: {artifact['name']}")
        index = data.load_index(config)
        if len(index) != 2750 or index.image_id.nunique() != 2750:
            raise ValueError("Dataset must contain 2,750 unique labeled images")
        if index.partition.value_counts().to_dict() != record["partition_counts"]:
            raise ValueError("Dataset partition counts differ from the acquisition record")
        report["checks"][check] = "passed"
        check = "decoding"
        array, decoded = data.build_cache(config, index)
        del array
        report["checks"][check] = "passed"
        check = "splits"
        assignments = splits.assign_folds(config, index, decoded)
        reference_path = HISTORY / "splits.csv"
        historical = pd.read_csv(reference_path, dtype={"dhash": str})
        differences = compare_assignments(assignments, historical)
        counts = {config.classes[int(label)]: int(count) for label, count in assignments.label.value_counts().items()}
        report.update(images=len(assignments), class_counts=counts,
                      cluster_count=int(assignments.cluster.nunique()),
                      historical_assignment_sha256=digest(reference_path),
                      historical_logical_assignment_sha256=assignment_digest(historical),
                      regenerated_logical_assignment_sha256=assignment_digest(assignments))
        report["differences"] = differences
        if differences or counts != {"MEL": 521, "SK": 386, "NV": 1843} or report["cluster_count"] != 2506:
            raise ValueError("Regenerated assignments differ from historical Run 3")
        report["checks"][check] = "passed"
        check = "masks"
        verify_masks(index, assignments)
        report["checks"][check] = "passed"
        check = "roles"
        report["folds"] = audit_folds(config, assignments)
        if any(fold["differences"] for fold in report["folds"].values()):
            raise ValueError("Regenerated fold roles differ from historical Run 3 or contain cluster leakage")
        report["checks"][check] = "passed"
        check = "initialization"
        report["initialization"] = verify_initialization(config)
        report["checks"][check] = "passed"
        config.work_dir.mkdir()
        assignment_path = config.work_dir / "splits.csv"
        assignments.to_csv(assignment_path, index=False, lineterminator="\n")
        report["regenerated_assignment_sha256"] = digest(assignment_path)
        report["status"] = "passed"
        report["disposition"] = "All preparation checks passed"
        print(f"Verified {len(assignments)} images, {report['cluster_count']} clusters and all five folds")
    except Exception as error:
        report["checks"][check] = "failed"
        report["disposition"] = str(error)
        raise
    finally:
        write_json(work / "split-audit.json", report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    record = modes.add_parser("record-input", help="Inventory a complete official local download")
    audit = modes.add_parser("prepare", help="Build the cache and audit splits without training")
    for mode in (record, audit):
        mode.add_argument("--dataset", type=Path, required=True)
        mode.add_argument("--work-dir", type=Path, required=True)
    audit.add_argument("--cache-dir", type=Path, required=True)
    training = modes.add_parser("train", help="Verify preparation and reproduce the five baseline folds")
    training.add_argument("--work-dir", type=Path, required=True)
    training.add_argument("--preflight-only", action="store_true")
    training.add_argument("--restart-incomplete", action="store_true")
    selection = modes.add_parser("select", help="Verify all five folds and record validation-only selection")
    selection.add_argument("--work-dir", type=Path, required=True)
    selection.add_argument("--training-revision", required=True)
    for name in ("stage-artifacts", "verify-artifacts"):
        artifacts = modes.add_parser(name, help="Stage or verify the two local activation artifacts")
        artifacts.add_argument("--work-dir", type=Path, required=True)
        artifacts.add_argument("--replacement-fold", type=int, required=True)
    args = parser.parse_args()
    if args.mode in {"select", "stage-artifacts", "verify-artifacts"}:
        from tools.run3_artifacts import run_artifacts
        run_artifacts(args)
        return
    if args.mode == "train":
        from tools.run3_training import run_training
        run_training(args.work_dir.resolve(), args.preflight_only, args.restart_incomplete)
        return
    dataset, work = args.dataset.resolve(), args.work_dir.resolve()
    if args.mode == "record-input":
        inventory(dataset, work)
    else:
        prepare(dataset, work, args.cache_dir.resolve())


if __name__ == "__main__":
    main()
