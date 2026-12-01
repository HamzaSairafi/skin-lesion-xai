"""Prepare authorized Run 3 parity fixtures and compare measured evidence."""

import argparse
import csv
from datetime import UTC, datetime
from io import BytesIO
from itertools import combinations, product
import math
from pathlib import Path
from statistics import median
import zipfile

import numpy as np
from PIL import Image

from lesioncam.config import CLASSES
from lesioncam.data import _dhash
from tools.probes.parity import verify_activation, write_record
from tools.reproduce_run3 import ROOT, require_workspace_path
from tools.run3_artifacts import digest, require_digest
from tools.run3_training import read_json


SPLITS = ("calibration", "verification")
METRICS = ("score", "unitSum", "native", "full")


def expected_runs(ids, repeats):
    return [(ids[0], "cold", 0)] + [(id_, "warm", repeat) for id_ in ids for repeat in range(repeats)]


def check_runs(rows, ids, repeats):
    keys = [(row["fixture"], row["phase"], row["repeat"]) for row in rows]
    if keys != expected_runs(ids, repeats):
        raise ValueError("Incomplete or unordered measurements for the registered fixtures and repetitions")


def validate_registry(registry):
    rows = registry["fixtures"]
    expected = set(product(SPLITS, CLASSES, ("JPEG", "PNG")))
    coverage = {(row["set"], row["label"], row["format"]) for row in rows}
    if (len(rows) != len(expected) or coverage != expected or len({row["id"] for row in rows}) != len(rows)
            or not registry["permission"] or not registry["licenseSource"]):
        raise ValueError("Incomplete, duplicate or unauthorized fixture registration")
    sources = set()
    for split, label in product(SPLITS, CLASSES):
        pair = [row for row in rows if (row["set"], row["label"]) == (split, label)]
        jpeg, png = sorted(pair, key=lambda row: row["format"])
        identity = ("sourceId", "sourceJpegSha256", "fold", "labelIndex", "cluster", "width", "height")
        if (any(jpeg[key] != png[key] for key in identity) or jpeg["sha256"] != png["sourceJpegSha256"]
                or jpeg["sourceId"] in sources or jpeg["labelIndex"] != CLASSES.index(label)
                or jpeg["width"] == jpeg["height"] or any(row["role"] != "held-out test" for row in pair)):
            raise ValueError("Expected paired formats and six disjoint non-square held-out sources")
        sources.add(jpeg["sourceId"])


def select_sources(rows, fold):
    """Use one compact and one median-sized source per class without predictions."""
    rows = list(rows)
    for index in range(len(CLASSES)):
        candidates = sorted(
            (row for row in rows if int(row["fold"]) == fold and int(row["label"]) == index
             and int(row["cluster_size"]) == 1 and row["width"] != row["height"]),
            key=lambda row: (int(row["width"]) * int(row["height"]), row["image_id"]),
        )
        if not candidates:
            raise ValueError(f"No held-out non-square singleton source for {CLASSES[index]}")
        calibration = candidates[0]
        different = [row for row in candidates
                     if (row["width"], row["height"]) != (calibration["width"], calibration["height"])]
        if not different:
            raise ValueError(f"No second source with different dimensions for {CLASSES[index]}")
        verification = different[len(different) // 2]
        yield "calibration", calibration
        yield "verification", verification


def prepare(root, activation, reproduction):
    verified = verify_activation(activation, reproduction)
    record = verified["record"]
    fold = record["winner"]["fold"]
    inputs = reproduction.parent / "input-record.json"
    require_digest(inputs, record["dataDigest"])
    authorization = read_json(inputs)
    if authorization["status"] != "acquired" or not authorization["authorization"]:
        raise ValueError("An authorized acquired dataset is required")
    assignments = reproduction.parent / "folds/splits.csv"
    require_digest(assignments, record["splitDigest"])
    with assignments.open(newline="", encoding="utf-8") as stream:
        selected = list(select_sources(csv.DictReader(stream), fold))
    archives = {row["name"]: row for row in authorization["archives"]}
    folder = root / "fixtures"
    root.mkdir(parents=True, exist_ok=True)
    folder.mkdir(exist_ok=False)
    fixtures = []
    for split, row in selected:
        archive, member = row["image_path"].split("!", 1)
        archive = Path(archive)
        source = archives[archive.name]
        if archive.parent.resolve() != Path(authorization["dataset"]).resolve() or archive.stat().st_size != source["bytes"]:
            raise ValueError("Fixture archive disagrees with the authorized acquisition record")
        with zipfile.ZipFile(archive) as source_archive:
            raw = source_archive.read(member)
        width, height = int(row["width"]), int(row["height"])
        identifier = row["image_id"]
        with Image.open(BytesIO(raw)) as image:
            if image.format != "JPEG" or image.size != (width, height):
                raise ValueError(f"{identifier} disagrees with audited source dimensions or format")
            rgb = image.convert("RGB")
            if _dhash(rgb, record["effectiveConfig"]["values"]["hash_size"]).hex() != row["dhash"]:
                raise ValueError(f"{identifier} disagrees with the audited dHash")
        jpeg = folder / f"{identifier}.jpg"
        png = folder / f"{identifier}.png"
        jpeg.write_bytes(raw)
        rgb.save(png, format="PNG")
        with Image.open(png) as converted:
            if converted.mode != "RGB" or converted.tobytes() != rgb.tobytes():
                raise ValueError(f"{identifier} PNG conversion changed decoded RGB pixels")
        index = int(row["label"])
        for path, format_, conversion in (
            (jpeg, "JPEG", "unchanged official archive member"),
            (png, "PNG", "lossless PNG of the Pillow-decoded JPEG RGB pixels; no EXIF rotation or resize"),
        ):
            fixtures.append({
                "id": f"{identifier}-{format_.lower()}", "set": split, "sourceId": identifier,
                "originalPartition": row["partition"], "cluster": int(row["cluster"]),
                "sourceArchive": source, "sourceArchiveMember": member, "sourceJpegSha256": digest(jpeg),
                "label": CLASSES[index], "labelIndex": index, "fold": fold, "role": "held-out test",
                "format": format_, "conversion": conversion, "width": width, "height": height,
                "path": path.relative_to(root).as_posix(), "sha256": digest(path), "encodedBytes": path.stat().st_size,
            })
    write_record(root / "fixtures.json", {
        "modelId": verified["activation"]["modelId"], "splitDigest": record["splitDigest"],
        "inputRecordSha256": digest(inputs), "permission": authorization["authorization"],
        "licenseSource": authorization["license_source"], "redistribution": authorization["redistribution"],
        "selection": "Per ground-truth class, rank held-out non-square singleton-cluster sources by pixel area "
                     "then ID. Calibrate on the smallest and verify on the middle of the remaining different "
                     "dimensions. Retain paired original JPEG and lossless RGB PNG in the same set.",
        "fixtures": fixtures,
    })


def load_capture(folder, row, fixture):
    if (row["fixtureSha256"] != fixture["sha256"] or row["targets"] != list(CLASSES)
            or row["dimensions"] != [fixture["height"], fixture["width"]]):
        raise ValueError("Fixture, target order or dimensions disagree with registration")
    array_path = folder / row["arrayFile"]
    require_digest(array_path, row["arraySha256"])
    height, width = row["dimensions"]
    shapes = {"tensor": (1, 3, 224, 224), "logits": (3,), "scores": (3,),
              "native": (3, 7, 7), "full": (3, height, width)}
    with np.load(array_path, allow_pickle=False) as archive:
        if set(archive.files) != set(shapes):
            raise ValueError("Incomplete array capture")
        arrays = {}
        for name, shape in shapes.items():
            array = archive[name]
            if array.shape != shape or array.dtype != np.float32 or not np.isfinite(array).all():
                raise ValueError(f"Invalid Stage 2 array: {name}")
            if name in ("scores", "native", "full") and (array.min() < 0 or array.max() > 1):
                raise ValueError(f"Out-of-range Stage 2 array: {name}")
            arrays[name] = array
    index = int(arrays["scores"].argmax())
    empty = [not bool(np.any(grid)) for grid in arrays["native"]]
    if (row["predictedIndex"] != index or row["predictedClass"] != CLASSES[index] or row["empty"] != empty
            or [not bool(np.any(grid)) for grid in arrays["full"]] != empty):
        raise ValueError("Recorded class or empty-map status disagrees with the captured arrays")
    return row, arrays


def compare_pair(left, right):
    lrow, la = left
    rrow, ra = right
    exact = {
        "tensor": np.array_equal(la["tensor"], ra["tensor"]),
        "class": lrow["predictedClass"] == rrow["predictedClass"],
        "index": lrow["predictedIndex"] == rrow["predictedIndex"],
        "targets": lrow["targets"] == rrow["targets"],
        "empty": lrow["empty"] == rrow["empty"],
    }
    per_target = {
        label: {name: float(np.max(np.abs(la[name][index] - ra[name][index]))) for name in ("native", "full")}
        for index, label in enumerate(CLASSES)
    }
    residuals = {
        "score": float(np.max(np.abs(la["scores"].astype(np.float64) - ra["scores"]))),
        "unitSum": max(abs(float(arrays["scores"].sum(dtype=np.float64)) - 1) for arrays in (la, ra)),
        **{name: max(row[name] for row in per_target.values()) for name in ("native", "full")},
    }
    return {"left": lrow["arrayFile"], "right": rrow["arrayFile"], "exact": exact,
            "residuals": residuals, "perTarget": per_target}


def timing_summary(device_report):
    summaries = {}
    for phase in ("cold", "warm"):
        rows = [row["seconds"] for row in device_report["measurements"] if row["phase"] == phase]
        metrics = {key: [row[key] for row in rows]
                   for key in ("preprocess", "transfer", "classification", "firstTarget", "allTargets")}
        for key in ("cam", "upsample"):
            for index, label in enumerate(CLASSES):
                metrics[f"{key}-{label}"] = [row[key][index] for row in rows]
        summaries[phase] = {}
        for name, values in metrics.items():
            if any(not math.isfinite(value) or value < 0 for value in values):
                raise ValueError("Invalid timing sample")
            summaries[phase][name] = {"n": len(values), "min": min(values), "median": median(values),
                                      "max": max(values)}
    return {"initialization": device_report["initializationSeconds"], **summaries}


def analyze(root, split):
    path = root / "fixtures.json"
    registry = read_json(path)
    validate_registry(registry)
    fixtures = [row for row in registry["fixtures"] if row["set"] == split]
    ids = [row["id"] for row in fixtures]
    if len(set(ids)) != len(ids) or len(fixtures) != 6:
        raise ValueError("Expected six distinct registered fixtures per split")
    paths = {device: root / f"{split}-{device}" for device in ("cpu", "cuda")}
    report_paths = {device: folder / "measurements.json" for device, folder in paths.items()}
    reports = {device: read_json(p) for device, p in report_paths.items()}
    for device, report in reports.items():
        if (report["split"] != split or report["fixtureManifestSha256"] != digest(path)
                or report["batchSize"] != 1 or report["model"]["modelId"] != registry["modelId"]
                or report["environment"]["requestedDevice"] != device
                or report["environment"]["autocast"] or report["environment"]["cudnnTf32"]
                or report["environment"]["matmulTf32"] or report["repeats"] < 3):
            raise ValueError(f"Unexpected {device} reference measurement configuration")
        check_runs(report["measurements"], ids, report["repeats"])
    for key in ("model", "activationSha256", "reproductionSha256", "repeats", "probeSha256"):
        if reports["cpu"][key] != reports["cuda"][key]:
            raise ValueError(f"CPU and CUDA measurements disagree on {key}")
    comparisons = []
    for fixture in fixtures:
        captures = {
            device: [load_capture(paths[device], row, fixture) for row in report["measurements"]
                     if row["fixture"] == fixture["id"]]
            for device, report in reports.items()
        }
        for kind, pairs in (
            ("cpu-cpu", combinations(captures["cpu"], 2)),
            ("cuda-cuda", combinations(captures["cuda"], 2)),
            ("cpu-cuda", product(captures["cpu"], captures["cuda"])),
        ):
            comparisons.extend({"fixture": fixture["id"], "comparison": kind, **compare_pair(left, right)}
                               for left, right in pairs)
    return {
        "split": split, "fixtureManifestSha256": digest(path), "probeSha256": reports["cpu"]["probeSha256"],
        "modelId": registry["modelId"], "comparisons": comparisons,
        "gitHead": reports["cpu"]["gitHead"],
        "measurementStartedAt": {device: report["startedAt"] for device, report in reports.items()},
        "maxResiduals": {name: max(row["residuals"][name] for row in comparisons) for name in METRICS},
        "exactAgreement": {key: all(row["exact"][key] for row in comparisons)
                           for key in comparisons[0]["exact"]},
        "environment": {device: report["environment"] for device, report in reports.items()},
        "timingsSeconds": {device: timing_summary(report) for device, report in reports.items()},
        "measurementReports": {device: {"path": p.relative_to(root).as_posix(), "sha256": digest(p)}
                               for device, p in report_paths.items()},
    }


def calibrate(root):
    observations = analyze(root, "calibration")
    observations_path = root / "calibration.json"
    write_record(observations_path, observations)
    if not all(observations["exactAgreement"].values()):
        raise ValueError("Calibration has an exact agreement discrepancy")
    # Fixed empirical headroom for small variation in FP32 operation order on different inputs.
    limits = {name: 4 * value for name, value in observations["maxResiduals"].items()}
    write_record(root / "tolerances.json", {
        "calibrationSha256": digest(observations_path), "fixtureManifestSha256": observations["fixtureManifestSha256"],
        "frozenAt": datetime.now(UTC).isoformat(),
        "limits": limits, "rationale": "Four times the observed calibration maximum per metric. Fixed "
        "empirical headroom for input-dependent FP32 operation order and a deliberately small fixture set. "
        "Exact agreement is separate. A zero calibration residual retains a zero limit.",
    })


def verify(root):
    tolerance_path = root / "tolerances.json"
    calibration_path = root / "calibration.json"
    tolerance = read_json(tolerance_path)
    require_digest(calibration_path, tolerance["calibrationSha256"])
    observations = analyze(root, "verification")
    calibration = read_json(calibration_path)
    for key in ("fixtureManifestSha256", "gitHead", "probeSha256", "modelId", "environment"):
        if observations[key] != calibration[key]:
            raise ValueError(f"Verification and calibration disagree on {key}")
    frozen_at = datetime.fromisoformat(tolerance["frozenAt"])
    if any(datetime.fromisoformat(start) <= frozen_at for start in observations["measurementStartedAt"].values()):
        raise ValueError("Verification must be measured after tolerances are frozen")
    if tolerance["limits"] != {name: 4 * value for name, value in calibration["maxResiduals"].items()}:
        raise ValueError("Frozen limits disagree with the calibration rule")
    checks = {name: value <= tolerance["limits"][name] for name, value in observations["maxResiduals"].items()}
    observations["withinTolerance"] = checks
    verification_path = root / "verification.json"
    write_record(verification_path, observations)
    passed = all(checks.values()) and all(observations["exactAgreement"].values())
    report = {key: observations[key] for key in (
        "modelId", "fixtureManifestSha256", "gitHead", "probeSha256", "environment",
    )}
    report.update({
        "gate": "P", "status": "passed" if passed else "open", "batchSize": 1,
        "evidenceToolSha256": digest(Path(__file__)),
        "tolerances": tolerance["limits"], "tolerancesSha256": digest(tolerance_path),
        "calibration": {"sha256": digest(calibration_path), "maxResiduals": calibration["maxResiduals"],
                        "exactAgreement": calibration["exactAgreement"]},
        "verification": {"sha256": digest(verification_path), "maxResiduals": observations["maxResiduals"],
                         "exactAgreement": observations["exactAgreement"], "withinTolerance": checks},
    })
    write_record(root / "report.json", report)
    if not passed:
        raise ValueError("Independent verification did not satisfy frozen Gate P criteria")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    registration = sub.add_parser("prepare")
    registration.add_argument("--model-manifest", type=Path, required=True)
    registration.add_argument("--reproduction-manifest", type=Path, required=True)
    for mode in (registration, sub.add_parser("calibrate"), sub.add_parser("verify")):
        mode.add_argument("--root", type=Path, required=True)
    args = parser.parse_args()
    require_workspace_path(args.root.resolve(), ROOT / "outputs/evidence")
    if args.mode == "prepare":
        prepare(args.root, args.model_manifest, args.reproduction_manifest)
    elif args.mode == "calibrate":
        calibrate(args.root)
    else:
        verify(args.root)


if __name__ == "__main__":
    main()
