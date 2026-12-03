"""Verify Run 3 inputs and outputs around the original Stage 1 trainer."""

import csv
import ctypes
import hashlib
from itertools import combinations, islice
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from threading import Event, Thread
import time

import numpy as np
import pandas as pd

from tools.reproduce_run3 import (
    HISTORY, ROOT, PATH_FIELDS, assignment_digest, audit_folds, compare_assignments,
    digest, effective_config, eligible_epoch, epoch_number, git, require_workspace_path,
    verify_baseline, verify_environment, verify_initialization, verify_recorded_config, write_json,
)


ARTIFACTS = ("best.pt", "history.csv", "predictions.csv", "metrics.json")
AUDIT_CHECKS = {"baseline", "environment", "configuration", "dataset", "decoding",
                "masks", "splits", "roles", "initialization"}


class ReadOnlyCache:
    """Keep Windows spawn from serializing the entire NumPy memmap per worker."""

    def __init__(self, path):
        self.path = path
        self.array = np.load(path, mmap_mode="r", allow_pickle=False)

    def __reduce__(self):
        return type(self), (self.path,)

    def __getitem__(self, index):
        return self.array[index]


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def fold_hashes(path, expected=None):
    if any(not (path / name).is_file() for name in ARTIFACTS):
        raise ValueError(f"Incomplete fold artifacts: {path.name}")
    hashes = {name: digest(path / name) for name in ARTIFACTS}
    if expected is not None and hashes != expected:
        raise ValueError(f"Fold artifacts differ from the verified manifest: {path.name}")
    return hashes


def compare_caches(actual, reference, actual_meta, reference_meta, shape):
    if any(array.shape != shape or array.dtype != np.uint8 for array in (actual, reference)):
        raise ValueError("Cache array shape or dtype mismatch")
    if not actual_meta.equals(reference_meta):
        raise ValueError("Cache metadata or image ordering differs from source regeneration")
    for start in range(0, shape[0], 64):
        if not np.array_equal(actual[start:start + 64], reference[start:start + 64]):
            raise ValueError(f"Cache pixels differ from source regeneration near index {start}")


def verify_prepared(work):
    import lesioncam
    from lesioncam import Config
    from lesioncam.download import BASE, PARTITIONS

    audit_path = work / "split-audit.json"
    audit = read_json(audit_path)
    if (audit["status"] != "passed" or set(audit["checks"]) != AUDIT_CHECKS
            or set(audit["checks"].values()) != {"passed"}):
        raise ValueError("Training requires a successful nine-check split audit")
    baseline = verify_baseline(lesioncam.__file__)
    env = verify_environment()
    recorded = read_json(HISTORY / "config.json")
    effective = read_json(work / "effective-config.json")
    cfg = Config(**effective)
    dataset, cache = cfg.data_root.resolve(), cfg.cache_dir.resolve()
    for path, parent in ((cache, ROOT / "cache"), (dataset, ROOT / "data")):
        require_workspace_path(path, parent)
    if cfg.work_dir.resolve() != work / "folds" or any(
        a.is_relative_to(b) or b.is_relative_to(a) for a, b in combinations((work, dataset, cache), 2)
    ):
        raise ValueError("Dataset, cache and reproduction outputs must be disjoint")
    verify_recorded_config(effective, effective_config(recorded, **audit["configurations"]["path_remaps"]))
    if effective != {**audit["configurations"]["unrecorded_stage_two_defaults"],
                     **effective_config(recorded, **audit["configurations"]["path_remaps"])}:
        raise ValueError("Effective configuration differs from the preparation audit")
    hashes = {
        "original_config": digest(HISTORY / "config.json"),
        "effective_config": digest(work / "effective-config.json"),
        "splits": digest(cfg.work_dir / "splits.csv"),
        "split_audit": digest(audit_path),
        "input_record": digest(work / "input-record.json"),
    }
    if (baseline != audit["source_revision"] or env != audit["training_environment"]
            or hashes["original_config"] != audit["configurations"]["original"]["sha256"]
            or hashes["effective_config"] != audit["configurations"]["effective"]["sha256"]
            or hashes["splits"] != audit["regenerated_assignment_sha256"]
            or digest(HISTORY / "splits.csv") != audit["historical_assignment_sha256"]):
        raise ValueError("Prepared identities no longer match the split audit")
    record = read_json(work / "input-record.json")
    if (record != audit["dataset"] or record["status"] != "acquired"
            or Path(record["dataset"]).resolve() != dataset or record["config_sha256"] != hashes["original_config"]):
        raise ValueError("Acquisition record differs from the audited dataset")
    expected_names = {
        f"ISIC-2017_{part}_{suffix}" for part in PARTITIONS
        for suffix in ("Data.zip", "Part1_GroundTruth.zip", "Part3_GroundTruth.csv")
    }
    if len(record["archives"]) != 9 or {item["name"] for item in record["archives"]} != expected_names:
        raise ValueError("Acquisition record must identify all nine official files")
    for item in record["archives"]:
        path = dataset / item["name"]
        if (path.resolve().parent != dataset or item["source"] != f"{BASE}/{item['name']}"
                or path.stat().st_size != item["bytes"] or digest(path) != item["sha256"]):
            raise ValueError(f"Acquired file changed: {item['name']}")
    initialization = verify_initialization(cfg)
    if initialization != audit["initialization"]:
        raise ValueError("Pretrained initialization differs from the split audit")
    assignments = pd.read_csv(cfg.work_dir / "splits.csv", dtype={"dhash": str})
    if (assignment_digest(assignments) != audit["regenerated_logical_assignment_sha256"]
            or compare_assignments(assignments, pd.read_csv(HISTORY / "splits.csv", dtype={"dhash": str}))
            or audit_folds(cfg, assignments) != {int(fold): detail for fold, detail in audit["folds"].items()}):
        raise ValueError("Current assignments or roles differ from Run 3")
    return cfg, assignments, {
        "baseline": baseline, "code_revision": git("rev-parse", "HEAD"),
        "runner_sha256": {str(path.relative_to(ROOT)): digest(path) for path in (
            Path(__file__).resolve(), ROOT / "tools/reproduce_run3.py",
        )},
        "environment": env, "inputs_sha256": hashes, "initialization": initialization,
        "archives": record["archives"],
    }


def verify_cache(cfg, assignments, work):
    from dataclasses import replace
    from lesioncam import data, splits

    index = data.load_index(cfg)
    path = cfg.cache_dir / f"images_{cfg.cache_size}.npy"
    metadata = cfg.cache_dir / "meta.csv"
    array = np.load(path, mmap_mode="r", allow_pickle=False)
    actual = pd.read_csv(metadata, dtype={"dhash": str})
    shape = (len(assignments), cfg.cache_size, cfg.cache_size, 3)
    with tempfile.TemporaryDirectory(prefix="cache-reference-", dir=work) as reference:
        rebuilt, fresh = data.build_cache(replace(cfg, cache_dir=Path(reference)), index)
        try:
            compare_caches(array, rebuilt, actual, fresh, shape)
            regenerated = splits.assign_folds(cfg, index, fresh)
            if (actual.image_id.tolist() != assignments.image_id.tolist()
                    or compare_assignments(regenerated, assignments)
                    or not regenerated[["image_path", "mask_path"]].equals(assignments[["image_path", "mask_path"]])):
                raise ValueError("Cache image ordering, source paths or regenerated assignments differ")
        finally:
            del rebuilt
    return ReadOnlyCache(path), {"array_sha256": digest(path), "metadata_sha256": digest(metadata),
                                 "shape": list(shape), "dtype": str(array.dtype), "independent_decode": True,
                                 "worker_transport": "read-only mapping of the same verified array"}


def resource_snapshot(path):
    class MemoryStatus(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
            (name, ctypes.c_ulonglong) for name in (
                "total_physical", "available_physical", "total_commit", "available_commit",
                "total_virtual", "available_virtual", "available_extended_virtual",
            )
        ]

    status = MemoryStatus()
    status.length = ctypes.sizeof(status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        raise OSError("Cannot read Windows memory status")
    gpu = subprocess.check_output(
        ["nvidia-smi", "-i", "0", "--query-gpu=name,driver_version,memory.total,memory.used",
         "--format=csv,noheader,nounits"], encoding="utf-8", timeout=10,
    ).strip().split(", ")
    return {"physical_total": status.total_physical, "physical_available": status.available_physical,
            "commit_available": status.available_commit, "disk_free": shutil.disk_usage(path).free,
            "gpu": gpu[0], "driver": gpu[1], "gpu_total_mib": int(gpu[2]), "gpu_used_mib": int(gpu[3])}


def workload(cfg, array, assignments):
    import torch
    from lesioncam import splits, train

    fold = cfg.folds_to_run[0]
    train.seed_everything(cfg.seed + fold)
    tr, va, te = splits.fold_roles(cfg, assignments, fold)
    loaders = train._loaders(cfg, array, assignments, tr, va, te)
    model = train.build_model(cfg).cuda()
    weights = train._class_weights(assignments.label.values[tr], len(cfg.classes)).cuda()
    loss_fn = torch.nn.CrossEntropyLoss(weight=weights, label_smoothing=cfg.label_smoothing)
    optimizer = torch.optim.AdamW(model.parameters(), lr=cfg.lr, weight_decay=cfg.weight_decay)
    warmup = cfg.warmup_epochs * len(loaders[0])
    steps = cfg.epochs * len(loaders[0])
    scheduler = torch.optim.lr_scheduler.LambdaLR(
        optimizer, lambda step: (step + 1) / max(1, warmup) if step < warmup
        else 0.5 * (1 + math.cos(math.pi * (step - warmup) / max(1, steps - warmup))),
    )
    scaler = torch.amp.GradScaler("cuda", enabled=cfg.amp)
    torch.cuda.reset_peak_memory_stats()
    start = time.monotonic()
    losses = []
    for x, y in islice(loaders[0], 8):
        if tuple(x.shape) != (cfg.batch_size, 3, cfg.image_size, cfg.image_size) or not x.is_pinned():
            raise ValueError("Probe did not receive a full pinned Run 3 batch")
        with torch.autocast("cuda", enabled=cfg.amp):
            loss = loss_fn(model(x.cuda(non_blocking=True)), y.cuda(non_blocking=True))
        optimizer.zero_grad(set_to_none=True)
        scaler.scale(loss).backward()
        scaler.step(optimizer)
        scaler.update()
        scheduler.step()
        losses.append(float(loss.detach()))
    if len(losses) != 8 or not all(math.isfinite(loss) for loss in losses):
        raise ValueError("Probe did not complete eight finite CUDA training batches")
    print(f"Workload: eight training batches passed, loss range {min(losses):.5f}–{max(losses):.5f}", flush=True)
    for name, value in model.state_dict().items():
        if not torch.isfinite(value).all().item():
            raise ValueError(f"Probe produced nonfinite training state at {name}")
    # Activates both evaluation worker pools while the train pool remains resident, as in Stage 1.
    for role, loader in zip(("validation", "test"), loaders[1:], strict=True):
        labels, predictions = train.predict(model, islice(loader, 2), torch.device("cuda"), cfg.amp)
        expected_shape = (2 * cfg.batch_size, len(cfg.classes))
        if predictions.shape != expected_shape or labels.shape != (expected_shape[0],):
            raise ValueError(f"Probe {role} score shape {predictions.shape}; expected {expected_shape}")
        if not np.isfinite(predictions).all():
            count = np.count_nonzero(~np.isfinite(predictions))
            raise ValueError(f"Probe {role} returned {count} nonfinite scores with finite training state")
        print(f"Workload: {role} batches passed with finite scores", flush=True)
    torch.cuda.synchronize()
    return {"training_batches": len(losses), "batches_per_epoch": len(loaders[0]), "eval_batches_per_role": 2,
            "worker_pools": [loader.num_workers for loader in loaders], "batch_size": cfg.batch_size,
            "amp": cfg.amp, "seconds": time.monotonic() - start,
            "cuda_peak_allocated_bytes": torch.cuda.max_memory_allocated(),
            "cuda_peak_reserved_bytes": torch.cuda.max_memory_reserved()}


def observed(operation, path, log_path, observations):
    done = Event()
    observations.append(resource_snapshot(path))
    with log_path.open("a", encoding="utf-8") as stream:
        def sample():
            while not done.wait(5):
                try:
                    snapshot = resource_snapshot(path)
                    observations.append(snapshot)
                    print(json.dumps({"time": time.time(), **snapshot}), file=stream, flush=True)
                except (OSError, subprocess.SubprocessError, ValueError) as error:
                    print(json.dumps({"sample_error": str(error)}), file=stream, flush=True)

        thread = Thread(target=sample, daemon=True)
        thread.start()
        try:
            return operation()
        finally:
            done.set()
            thread.join()
            observations.append(resource_snapshot(path))


def verify_fold(cfg, assignments, fold, expected_hashes=None):
    import torch
    from lesioncam.metrics import classification_report
    from lesioncam.splits import fold_roles

    directory = cfg.work_dir / f"fold{fold}"
    artifacts = fold_hashes(directory, expected_hashes)
    with (directory / "history.csv").open(newline="", encoding="utf-8") as stream:
        history = list(csv.DictReader(stream))
    epochs = [epoch_number(row["epoch"]) for row in history]
    best_epoch, val_auc = eligible_epoch(history, cfg.select_from_epoch)
    expected_epochs = min(cfg.epochs, best_epoch + cfg.patience + 1)
    if epochs != list(range(expected_epochs)) or any(
        value is None or not math.isfinite(float(value))
        for row in history for name, value in row.items() if name != "epoch"
    ):
        raise ValueError(f"Fold {fold} history is incomplete or contains invalid validation records")

    checkpoint = torch.load(directory / "best.pt", map_location="cpu", weights_only=True)
    if checkpoint["fold"] != fold or epoch_number(checkpoint["epoch"]) != best_epoch:
        raise ValueError(f"Fold {fold} checkpoint metadata differs from its eligible validation winner")
    verify_recorded_config(
        json.loads(json.dumps(checkpoint["config"])), json.loads(json.dumps(cfg.to_dict())),
    )
    state = checkpoint["model"]
    if not state or any(not isinstance(value, torch.Tensor) for value in state.values()):
        raise ValueError(f"Fold {fold} checkpoint has an invalid state dictionary")
    # Check loadability without downloading a second pretrained model or using GPU memory.
    from dataclasses import replace
    from lesioncam.model import build_model
    network = build_model(replace(cfg, pretrained=False))
    network.load_state_dict(state)
    if any(not torch.isfinite(value).all().item() for value in state.values()):
        raise ValueError(f"Fold {fold} checkpoint contains nonfinite parameters")
    del network, checkpoint, state

    metrics = read_json(directory / "metrics.json")
    if metrics["fold"] != fold or epoch_number(metrics["best_epoch"]) != best_epoch:
        raise ValueError(f"Fold {fold} metrics disagree with the checkpoint")
    predictions = pd.read_csv(directory / "predictions.csv", dtype={"image_id": str})
    if set(predictions.role) != {"val", "test"} or predictions.image_id.duplicated().any():
        raise ValueError(f"Fold {fold} prediction roles or IDs are invalid")
    _, val_rows, test_rows = fold_roles(cfg, assignments, fold)
    for role, positions in (("val", val_rows), ("test", test_rows)):
        actual = predictions.loc[predictions.role.eq(role)].set_index("image_id")
        expected = assignments.iloc[positions].set_index("image_id")
        if set(actual.index) != set(expected.index) or not actual.label.equals(expected.loc[actual.index, "label"]):
            raise ValueError(f"Fold {fold} {role} predictions differ from the audited assignment")
        scores = actual[[f"p_{name}" for name in cfg.classes]].to_numpy(dtype=np.float32)
        if (not np.isfinite(scores).all() or (scores < 0).any() or (scores > 1).any()
                or not np.allclose(scores.sum(axis=1), 1)
                or not np.array_equal(scores.argmax(axis=1), actual.pred)):
            raise ValueError(f"Fold {fold} contains invalid {role} probabilities or predictions")
        recomputed = classification_report(actual.label.values, scores, cfg.classes)
        if recomputed.keys() != metrics[role].keys() or any(
            value != metrics[role][name] for name, value in recomputed.items()
        ):
            raise ValueError(f"Fold {fold} {role} metrics do not match saved predictions")
    if not math.isclose(val_auc, metrics["val"]["macro_auc"], abs_tol=1e-12):
        raise ValueError(f"Fold {fold} saved validation AUC differs from the eligible epoch history")
    if any(
        not math.isclose(float(history[best_epoch][metric]), value, abs_tol=1e-12)
        for metric, value in metrics["val"].items() if metric != "confusion"
    ):
        raise ValueError(f"Fold {fold} validation metrics differ from best epoch history")
    return {"status": "verified", "epochs": len(history), "best_epoch": best_epoch,
            "validation_macro_auc": val_auc, "sha256": artifacts,
            "test_metrics": metrics["test"], "validation_metrics": metrics["val"]}


def execute_folds(work, cfg, array, assignments, identity, restart_incomplete):
    import torch
    from lesioncam import train

    path = work / "training-report.json"
    # Bind the records to the prepared data, training environment and exact runner bytes.
    run_id = hashlib.sha256(json.dumps(
        {key: value for key, value in identity.items() if key != "code_revision"}, sort_keys=True,
    ).encode()).hexdigest()
    if path.exists():
        report = read_json(path)
        if report["run_id"] != run_id:
            raise ValueError("Existing fold report belongs to a different reproduction identity")
    else:
        report = {"run_id": run_id, "identity": identity,
                  "folds": {str(fold): {"status": "pending"} for fold in cfg.folds_to_run},
                  "attempts": [], "methodology_differences": [],
                  "previous_reports": [str(p) for p in sorted(work.glob("interrupted-*/training-report.json"))]}
    expected_dirs = {f"fold{fold}" for fold in cfg.folds_to_run}
    if {p.name for p in cfg.work_dir.iterdir()} - (expected_dirs | {"splits.csv", "config.json", "summary.csv"}):
        raise ValueError("Unexpected entries in the verified fold output directory")
    if any(path.resolve().parent != cfg.work_dir for path in cfg.work_dir.iterdir()):
        raise ValueError("A fold output resolves outside the verified reproduction directory")
    config_path = cfg.work_dir / "config.json"
    effective = json.loads(json.dumps(cfg.to_dict()))
    if config_path.exists() and read_json(config_path) != effective:
        raise ValueError("Existing training config differs from the verified configuration")
    if not config_path.exists():
        write_json(config_path, effective)

    # Validate all existing folds before entering the original trainer's skip path.
    for fold in cfg.folds_to_run:
        state = report["folds"][str(fold)]
        directory = cfg.work_dir / f"fold{fold}"
        if state["status"] == "verified":
            verify_fold(cfg, assignments, fold, state["sha256"])
        elif directory.exists():
            if not restart_incomplete:
                raise ValueError(f"Unverified fold {fold}; use --restart-incomplete after reviewing its evidence")
            archive = work / f"interrupted-fold{fold}-{time.time_ns()}"
            directory.rename(archive)
            report.setdefault("preserved_incomplete_folds", []).append(str(archive))
    summary = cfg.work_dir / "summary.csv"
    if summary.exists() and any(state["status"] != "verified" for state in report["folds"].values()):
        raise ValueError("A summary already exists for an incomplete run")

    def save():
        pending = path.with_suffix(".tmp")
        write_json(pending, report)
        pending.replace(path)

    attempt = {"started_unix": time.time(), "code_revision": identity["code_revision"],
               "command": [sys.executable, "-m", "tools.reproduce_run3", *sys.argv[1:]]}
    report["attempts"].append(attempt)
    report["status"] = "running"
    save()
    started = time.monotonic()
    results = []
    current = None
    try:
        for fold in cfg.folds_to_run:
            current = str(fold)
            state = report["folds"][current]
            if state["status"] == "verified":
                results.append(read_json(cfg.work_dir / f"fold{fold}" / "metrics.json"))
                continue
            report["folds"][current] = {"status": "training"}
            save()
            fold_start = time.monotonic()
            samples = []
            torch.cuda.empty_cache()
            torch.cuda.reset_peak_memory_stats()
            output = observed(lambda: train.train_fold(cfg, array, assignments, fold), work,
                              work / f"fold{fold}-resources.jsonl", samples)
            verified = verify_fold(cfg, assignments, fold)
            report["folds"][current] = {
                **verified, "elapsed_seconds": time.monotonic() - fold_start,
                "cuda_peak_allocated_bytes": torch.cuda.max_memory_allocated(),
                "cuda_peak_reserved_bytes": torch.cuda.max_memory_reserved(),
                "minimum_available_ram_bytes": min(sample["physical_available"] for sample in samples),
                "maximum_gpu_used_mib": max(sample["gpu_used_mib"] for sample in samples),
            }
            results.append(output)
            save()
        current = None
        train.summarise(cfg, results)
        report["summary_sha256"] = digest(summary)
        report["status"] = "passed"
    except BaseException as error:
        attempt["error"] = f"{type(error).__name__}: {error}"
        report["status"] = "incomplete"
        if current is not None and report["folds"][current]["status"] != "verified":
            report["folds"][current] = {"status": "incomplete", "error": attempt["error"]}
        raise
    finally:
        attempt["elapsed_seconds"] = time.monotonic() - started
        report["elapsed_seconds"] = sum(item.get("elapsed_seconds", 0) for item in report["attempts"])
        save()


def run_training(work, preflight_only, restart_incomplete):
    require_workspace_path(work, ROOT / "outputs/reproductions")
    lock = work / "training.lock"
    with lock.open("x", encoding="utf-8") as handle:
        handle.write(str(os.getpid()))
    report = {"status": "preflight", "command": [sys.executable, "-m", "tools.reproduce_run3", *sys.argv[1:]]}
    report_path = work / "training-preflight.json"
    attempt_path = work / f"training-preflight-{time.time_ns()}.json"
    try:
        cfg, assignments, identity = verify_prepared(work)
        print("Verified preparation, official inputs, configuration, CUDA locks and initialization", flush=True)
        array, identity["cache"] = verify_cache(cfg, assignments, work)
        report["identity"] = identity
        print("Verified independent resized cache and exact assignment consistency", flush=True)
        if shutil.disk_usage(work).free < 2 * 1024**3:
            raise OSError("Less than 2 GiB free for sequential checkpoint writes and outputs")
        samples = report["resource_samples"] = []
        identity["gpu_driver"] = resource_snapshot(work)["driver"]
        report["workload"] = observed(lambda: workload(cfg, array, assignments), work,
                                      work / "preflight-resources.jsonl", samples)
        report["status"] = "passed"
        write_json(attempt_path, report)
        write_json(report_path, report)
        print("Controlled training workload passed", flush=True)
        if not preflight_only:
            execute_folds(work, cfg, array, assignments, identity, restart_incomplete)
    except BaseException as error:
        if report["status"] != "passed":
            report.update(status="failed", error=f"{type(error).__name__}: {error}")
        raise
    finally:
        try:
            if report["status"] != "passed":
                write_json(attempt_path, report)
                write_json(report_path, report)
        finally:
            lock.unlink()
