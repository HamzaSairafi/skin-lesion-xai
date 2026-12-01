"""Verify completed Run 3 training and stage local checkpoint artifacts."""

import csv
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

from tools.reproduce_run3 import (
    HISTORY, PATH_FIELDS, ROOT, digest, eligible_epoch, epoch_number, git, require_workspace_path,
    validation_auc, verify_baseline, verify_recorded_config, winning_fold, write_json,
)
from tools.run3_training import read_json


FOLDS = tuple(range(5))
SOURCE_FILES = ("tools/run3_training.py", "tools/reproduce_run3.py")


def canonical_digest(value):
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def profile_digest(profile):
    return canonical_digest(profile)


def require_digest(path, expected):
    if not path.is_file() or digest(path) != expected:
        raise ValueError(f"Missing file or SHA-256 digest mismatch: {path}")


def verify_source(identity, training_revision):
    import lesioncam

    baseline = verify_baseline(lesioncam.__file__)
    revision = git("rev-parse", "--verify", f"{training_revision}^{{commit}}")
    base = identity["code_revision"]
    if baseline != identity["baseline"] or not (
        git("merge-base", baseline, base) == baseline
        and git("merge-base", base, revision) == base
        and base != revision
        and git("merge-base", revision, "HEAD") == revision
    ):
        raise ValueError("The training revision does not match the reported baseline and checkout ancestry")
    if git("diff", "--name-only", baseline, revision, "--", "lesioncam", "notebooks", "kaggle", "results"):
        raise ValueError("Training revision differs from the pinned research source")

    recorded = {name.replace("\\", "/"): sha for name, sha in identity["runner_sha256"].items()}
    if recorded.keys() != set(SOURCE_FILES):
        raise ValueError("Training report has unexpected source files")
    for name in SOURCE_FILES:
        committed = subprocess.check_output(["git", "show", f"{revision}:{name}"], cwd=ROOT)
        lf = committed.replace(b"\r\n", b"\n")
        versions = (committed, lf, lf.replace(b"\n", b"\r\n"))
        if not any(hashlib.sha256(blob).hexdigest() == recorded[name] for blob in versions):
            raise ValueError(f"Executed source does not match the committed blob: {name}")
        # The CLI gains selection commands after training. The training runner stays pinned.
        if name == SOURCE_FILES[0] and (ROOT / name).read_bytes().replace(b"\r\n", b"\n") != lf:
            raise ValueError("The current training runner differs from the verified source")
    return {"recordedHead": base, "executedSha256": recorded, "committedRevision": revision}


def verify_candidate(directory, fold, config, report):
    import torch

    hashes = report["sha256"]
    for name in ("best.pt", "history.csv", "metrics.json"):
        require_digest(directory / name, hashes[name])
    with (directory / "history.csv").open(newline="", encoding="utf-8") as stream:
        history = list(csv.DictReader(stream))
    epochs = [epoch_number(row["epoch"]) for row in history]
    epoch, score = eligible_epoch(history, config["select_from_epoch"])
    count = min(config["epochs"], epoch + config["patience"] + 1)
    if epochs != list(range(count)) or any(
        key is None or value is None or not math.isfinite(float(value))
        for row in history for key, value in row.items() if key != "epoch"
    ):
        raise ValueError(f"Fold {fold} has invalid or incomplete validation history")
    if (report["status"] != "verified" or report["epochs"] != count
            or epoch_number(report["best_epoch"]) != epoch
            or validation_auc(report["validation_macro_auc"]) != score):
        raise ValueError(f"Fold {fold} disagrees with the completed training report")

    metrics = read_json(directory / "metrics.json")
    val = metrics["val"]
    if (type(metrics["fold"]) is not int or metrics["fold"] != fold
            or epoch_number(metrics["best_epoch"]) != epoch
            or validation_auc(val["macro_auc"]) != score or val != report["validation_metrics"]
            or any(not math.isclose(float(history[epoch][key]), float(value), abs_tol=1e-12)
                   for key, value in val.items() if key != "confusion")):
        raise ValueError(f"Fold {fold} validation metrics disagree with its selected epoch")

    checkpoint = torch.load(directory / "best.pt", weights_only=True, map_location="cpu")
    if (type(checkpoint["fold"]) is not int or checkpoint["fold"] != fold
            or epoch_number(checkpoint["epoch"]) != epoch):
        raise ValueError(f"Fold {fold} checkpoint metadata disagrees with its selected epoch")
    if json.loads(json.dumps(checkpoint["config"])) != config:
        raise ValueError(f"Fold {fold} checkpoint configuration differs from the effective configuration")
    state = checkpoint["model"]
    if any(not isinstance(state.get(key), torch.Tensor) or tuple(state[key].shape) != shape
           for key, shape in (("fc.1.weight", (3, 2048)), ("fc.1.bias", (3,)))):
        raise ValueError(f"Fold {fold} checkpoint has an incompatible ResNet-50 head")
    # T014 verified the rest of the state dictionary. Its report binds those exact weights.
    return {"fold": fold, "epoch": epoch, "validationMacroAuc": score, "checkpointDigest": hashes["best.pt"]}


def select_candidates(candidates):
    for candidate in candidates:
        epoch = candidate["epoch"]
        if type(epoch) is not int or epoch_number(epoch) < 5:
            raise ValueError(f"Invalid or ineligible candidate epoch: {epoch!r}")
        if type(candidate["fold"]) is not int:
            raise ValueError("Invalid fold candidates")
        if not re.fullmatch(r"[0-9a-f]{64}", candidate["checkpointDigest"]):
            raise ValueError("Invalid candidate checkpoint digest")
    return winning_fold([{"fold": row["fold"], "validation_macro_auc": row["validationMacroAuc"]}
                         for row in candidates], FOLDS)["fold"]


def select_reproduction(work, training_revision):
    report_path = work / "training-report.json"
    report = read_json(report_path)
    identity = report["identity"]
    run_identity = {key: value for key, value in identity.items() if key != "code_revision"}
    run_id = hashlib.sha256(json.dumps(run_identity, sort_keys=True).encode()).hexdigest()
    if report["status"] != "passed" or report["run_id"] != run_id or report["methodology_differences"]:
        raise ValueError("A complete, matching five-fold training report is required")
    source = verify_source(identity, training_revision)
    inputs = identity["inputs_sha256"]
    effective_path = work / "effective-config.json"
    original_path = HISTORY / "config.json"
    splits = work / "folds/splits.csv"
    input_path = work / "input-record.json"
    audit_path = work / "split-audit.json"
    for path, name in ((effective_path, "effective_config"), (original_path, "original_config"),
                       (splits, "splits"), (input_path, "input_record"), (audit_path, "split_audit")):
        require_digest(path, inputs[name])
    for name, sha in identity["environment"]["lock_sha256"].items():
        require_digest(ROOT / name, sha)
    original, effective = read_json(original_path), read_json(effective_path)
    verify_recorded_config(effective, {key: value for key, value in original.items() if key not in PATH_FIELDS})
    audit = read_json(audit_path)
    if audit["status"] != "passed" or effective["folds_to_run"] != list(FOLDS):
        raise ValueError("A verified five-fold split audit is required")
    if set(report["folds"]) != {str(fold) for fold in FOLDS}:
        raise ValueError("Missing, duplicate or unexpected fold candidates")
    candidates = [verify_candidate(work / "folds" / f"fold{fold}", fold, effective, report["folds"][str(fold)])
                  for fold in FOLDS]
    winner = candidates[select_candidates(candidates)]
    manifest = {
        "schemaVersion": 1, "experiment": "Run 3 baseline reproduction",
        "runId": run_id, "sourceRevision": identity["baseline"], "trainingSource": source,
        "trainingReportSha256": digest(report_path),
        "environment": {**identity["environment"], "gpuDriver": identity["gpu_driver"]},
        "originalConfig": {"sha256": inputs["original_config"], "values": original},
        "effectiveConfig": {"sha256": inputs["effective_config"], "values": effective},
        "dataset": {"name": "ISIC 2017", "archives": identity["archives"], "cache": identity["cache"]},
        "dataDigest": inputs["input_record"], "splitDigest": inputs["splits"],
        "logicalSplitDigest": audit["regenerated_logical_assignment_sha256"],
        "splitAuditDigest": inputs["split_audit"], "initialization": identity["initialization"],
        "selection": {
            "metric": "validation macro AUC", "firstEligibleEpoch": effective["select_from_epoch"],
            "withinFoldTie": "earliest epoch", "acrossFoldsTie": "lowest fold number",
            "rule": "highest unrounded validation macro AUC",
        },
        "candidates": candidates, "winner": winner,
    }
    record = work / "manifest.json"
    if record.exists():
        if canonical_digest(read_json(record)) != canonical_digest(manifest):
            raise ValueError("Existing selection record differs from the verified reproduction")
    else:
        with TemporaryDirectory(dir=work) as temp:
            pending = Path(temp) / record.name
            write_json(pending, manifest)
            pending.rename(record)
    return winner


def artifact_manifest(record, candidate, role, reproduction_link):
    config = record["effectiveConfig"]["values"]
    settings = (config["arch"], config["dropout"], config["classes"], config["cache_size"], config["image_size"])
    if settings != ("resnet50", 0.2, ["MEL", "SK", "NV"], 256, 224):
        raise ValueError("The checkpoint does not match the Run 3 model profile")
    profile = {
        "architecture": config["arch"], "dropout": config["dropout"],
        "headShape": [3, 2048], "classes": config["classes"],
        "cacheSize": config["cache_size"], "imageSize": config["image_size"], "targetModule": "layer4",
        "preprocessing": {
            "colorMode": "RGB",
            "cacheResize": {"library": "Pillow", "interpolation": "bilinear", "reducingGap": 3.0,
                            "dtype": "uint8"},
            "evaluationResize": {"library": "torchvision", "interpolation": "bilinear", "antialias": True},
            "tensor": {"layout": "CHW", "divisor": 255},
            "normalize": {"mean": [0.485, 0.456, 0.406], "std": [0.229, 0.224, 0.225]},
        },
    }
    profile_sha = profile_digest(profile)
    artifact_sha = candidate["checkpointDigest"]
    return {
        "schemaVersion": 1, "experiment": "Run 3 baseline reproduction", "runId": record["runId"],
        "label": f"Run 3 reproduced ResNet-50, fold {candidate['fold']} ({role})",
        "role": role, "fold": candidate["fold"], "epoch": candidate["epoch"],
        "validationMacroAuc": candidate["validationMacroAuc"],
        "artifactPath": "best.pt", "artifactDigest": artifact_sha,
        "profile": profile, "profileDigest": profile_sha,
        "modelId": canonical_digest({"artifactDigest": artifact_sha, "profileDigest": profile_sha}),
        "reproductionManifest": reproduction_link,
    }


def stage_artifacts(work, models, replacement_fold, *, verify_only=False):
    record_path = work / "manifest.json"
    record = read_json(record_path)
    candidates = record["candidates"]
    winner_fold = select_candidates(candidates)
    by_fold = {candidate["fold"]: candidate for candidate in candidates}
    if canonical_digest(record["winner"]) != canonical_digest(by_fold[winner_fold]):
        raise ValueError("The reproduction manifest has an inconsistent selection record")
    if replacement_fold not in by_fold or replacement_fold == winner_fold:
        raise ValueError("Choose a distinct verified replacement fold")

    pairs = []
    for fold, name, role in ((winner_fold, "run3-reproduced", "validation-selected"),
                             (replacement_fold, "replacement-check", "replacement-test")):
        candidate = by_fold[fold]
        source = work / "folds" / f"fold{fold}" / "best.pt"
        require_digest(source, candidate["checkpointDigest"])
        destination = models / name
        link = {"path": Path(os.path.relpath(record_path, destination)).as_posix(), "sha256": digest(record_path)}
        manifest = artifact_manifest(record, candidate, role, link)
        if destination.exists() or verify_only:
            require_digest(destination / "best.pt", manifest["artifactDigest"])
            saved = read_json(destination / "manifest.json")
            if canonical_digest(saved) != canonical_digest(manifest):
                raise ValueError(f"Existing activation manifest differs from the verified artifact: {destination}")
        pairs.append((source, destination, manifest))

    for source, destination, manifest in pairs:
        if not destination.exists():
            models.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(dir=models) as temp:
                pending = Path(temp) / destination.name
                pending.mkdir()
                shutil.copyfile(source, pending / "best.pt")
                require_digest(pending / "best.pt", manifest["artifactDigest"])
                write_json(pending / "manifest.json", manifest)
                pending.rename(destination)
    return tuple(manifest for _, _, manifest in pairs)


def run_artifacts(args):
    work = args.work_dir.resolve()
    require_workspace_path(work, ROOT / "outputs/reproductions")
    if args.mode == "select":
        print(json.dumps(select_reproduction(work, args.training_revision), indent=2))
    else:
        artifacts = stage_artifacts(work, ROOT / "outputs/models", args.replacement_fold,
                                    verify_only=args.mode == "verify-artifacts")
        for artifact in artifacts:
            print(json.dumps({field: artifact[field] for field in (
                "role", "fold", "epoch", "validationMacroAuc", "artifactDigest", "profileDigest", "modelId",
            )}, indent=2))
