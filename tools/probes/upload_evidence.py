"""Generate controlled upload stress fixtures and validate Gate U evidence."""

import argparse
import csv
from pathlib import Path
import re

import numpy as np
from PIL import Image

from tools.probes.parity import write_record
from tools.probes.upload_fixtures import fixture_metadata
from tools.probes.upload_memory import summarize_samples, validate_policy
from tools.reproduce_run3 import ROOT, require_workspace_path
from tools.run3_artifacts import digest
from tools.run3_training import read_json


LONG_FILENAME = "雪" * 251 + ".png"


def case(id_, fixture, shape="analyze", expect=200, **options):
    return {"id": id_, "fixture": fixture["id"], "width": fixture["width"], "height": fixture["height"],
            "orientation": fixture["orientation"], "shape": shape, "expect": expect, **options}


def prepare(root):
    registry = read_json(root / "fixtures.json")
    maxima = registry["maxima"]
    width, height, pixels = (maxima[key] for key in ("width", "height", "pixels"))
    boundary = root / "boundaries"
    boundary.mkdir(exist_ok=False)
    rng = np.random.default_rng(42)
    controlled = []

    def save(name, image, description, **params):
        path = boundary / name
        with image:
            image.save(path, **params)
        controlled.append({"id": name, "path": path.relative_to(root).as_posix(),
                           "sourceId": None, "sourceArchive": None, "kind": "controlled synthetic",
                           "authorization": "Locally generated geometric or pseudorandom pixels",
                           "conversion": description, **fixture_metadata(path)})

    # Worst recorded landscape area with four high-entropy channels stresses encoded
    # bytes, PNG decoding, alpha removal, native CAM and browser raster together.
    noise = rng.integers(0, 256, size=(height, width, 4), dtype=np.uint8)
    save("max-rgba.png", Image.fromarray(noise), "Seed 42 random RGBA at the largest recorded area", compress_level=1)
    del noise
    maximum = controlled[-1]
    oversized = boundary / "file-plus-one.png"
    oversized.write_bytes((root / maximum["path"]).read_bytes() + b"\0")
    controlled.append({**maximum, "id": oversized.name, "path": oversized.relative_to(root).as_posix(),
                       "conversion": "Maximum-size PNG plus one controlled byte following IEND",
                       **fixture_metadata(oversized)})
    for name, dimensions in [
        ("portrait-max.png", (height, width)), ("width-plus-one.png", (width + 1, 8)),
        ("height-plus-one.png", (8, width + 1)), ("pixels-over.png", (width, pixels // width + 1)),
    ]:
        save(name, Image.new("RGB", dimensions, "navy"), f"Solid RGB raster at {dimensions}")
    for mode in ("L", "P"):
        save(f"mode-{mode}.png", Image.new(mode, (153, 245), 120), f"Controlled {mode} PNG")
    landmark = Image.new("RGB", (231, 113), "navy")
    landmark.paste("red", (0, 0, 40, 40))
    exif = Image.Exif()
    exif[274] = 6
    save("exif-6.jpg", landmark, "Red upper-left raw-raster landmark, EXIF rotate 90", exif=exif, quality=95)
    for entry in registry["fixtures"]:
        if entry["bytes"] > maximum["bytes"]:
            raise ValueError("Synthetic encoded stress bound failed to cover a registered sample")
    write_record(root / "boundaries.json", {"fixtures": controlled})
    # Provisional envelope for obtaining browser-generated overhead. Final limit is measured below.
    draft = dict(maxBytes=maximum["bytes"], maxWidth=width, maxHeight=width, maxPixels=pixels,
                 maxBodyBytes=maximum["bytes"] + 4096)
    write_record(root / "draft-policy.json", validate_policy(draft))
    write_record(root / "envelope-cases.json", {"cases": [
        case("envelope-analyze", maximum, filename=LONG_FILENAME),
        case("envelope-explain", maximum, "explain", filename=LONG_FILENAME),
    ]})


def candidate(root):
    raw = read_json(root / "envelope-edge" / "requests.json")
    draft = read_json(root / "draft-policy.json")
    if len(raw) != 2 or {row["shape"] for row in raw} != {"analyze", "explain"} or any(
        row["status"] != 200 or row["fileBytes"] != draft["maxBytes"]
        or row["bodyBytesRead"] != row["declaredBodyBytes"] or not row["streamsClosed"] for row in raw
    ):
        raise ValueError("Incomplete successful browser multipart envelope measurements")
    policy = {**draft, "maxBodyBytes": max(row["bodyBytesRead"] for row in raw)}
    write_record(root / "candidate-policy.json", validate_policy(policy))
    registry = read_json(root / "fixtures.json")["fixtures"]
    synthetic = {entry["id"]: entry for entry in read_json(root / "boundaries.json")["fixtures"]}
    maximum = synthetic["max-rgba.png"]
    cases = [
        case("worst-analyze", maximum, filename=LONG_FILENAME),
        case("exact-body", maximum, "explain", filename=LONG_FILENAME),
        case("repeat-worst", maximum, "explain", filename=LONG_FILENAME, target="SK"),
        case("portrait-height", synthetic["portrait-max.png"], "explain", zero=True),
        case("tagged-orientation", synthetic["exif-6.jpg"], landmark=True),
        *(case(f"original-or-derived-{index}", fixture) for index, fixture in enumerate(registry)),
        *(case(f"decoder-{mode}", synthetic[f"mode-{mode}.png"]) for mode in ("L", "P")),
        case("file-over", synthetic["file-plus-one.png"], expect=413, rejection="maxBytes"),
        case("width-over", synthetic["width-plus-one.png"], expect=413, rejection="maxWidth"),
        case("height-over", synthetic["height-plus-one.png"], expect=413, rejection="maxHeight"),
        case("pixels-over", synthetic["pixels-over.png"], expect=413, rejection="maxPixels"),
        case("body-over", maximum, "explain", 413, filename=LONG_FILENAME + "x", rejection="maxBodyBytes"),
    ]
    write_record(root / "measured-cases.json", {"cases": cases})


def gpu_samples(path):
    samples = []
    with path.open(newline="", encoding="utf-8") as stream:
        for timestamp, used, free, total, utilization in csv.reader(stream, skipinitialspace=True):
            samples.append({"timestamp": timestamp, "usedMiB": int(used), "freeMiB": int(free),
                            "totalMiB": int(total), "utilizationPct": int(utilization)})
    if not samples:
        raise ValueError("Incomplete NVIDIA system memory samples")
    return samples


def validate_run(root, device, policy, cases):
    folder = root / device
    records = read_json(folder / "requests.json")
    browser = read_json(folder / "browser.json")
    measurement = read_json(folder / "measurement.json")
    samples = read_json(folder / "samples.json")
    if (measurement["policy"] != policy or len(records) != len(cases)
            or len(browser["cases"]) != len(cases) or browser.get("error")):
        raise ValueError(f"Incomplete {device} policy measurements")
    for case_, http, observation in zip(cases, records, browser["cases"]):
        expected = case_["expect"]
        if (case_["id"] != http["case"] or case_["id"] != observation["id"]
                or expected != http["status"] or expected != observation["status"]
                or not observation["released"] or not http["streamsClosed"]):
            raise ValueError(f"Incomplete browser/backend agreement for {device} {case_['id']}")
        steps = {phase["phase"] for phase in http["phases"]}
        if expected == 200:
            if not {"before-multipart", "multipart-buffered", "decoded-rgb", "research-tensor",
                    "real-fold3-cam", "native-float", "encoded-png", "base64", "serialized-json",
                    "request-finally"}.issubset(steps):
                raise ValueError("Incomplete backend processing phases")
            if http["fileBytes"] != observation["fileBytes"] or http["bodyBytesRead"] != http["declaredBodyBytes"]:
                raise ValueError("Inconsistent transport accounting")
            if observation["dimensions"] != [case_["width"], case_["height"]]:
                raise ValueError("Browser did not render at native image dimensions")
            if case_.get("landmark") and not observation["previewExifRemoved"]:
                raise ValueError("Tagged fixture did not exercise raw-raster preview handling")
            if case_.get("zero") and (not observation["empty"] or any(observation["alpha"])):
                raise ValueError("Controlled empty map did not render transparently")
        elif http.get("reason") != case_["rejection"] or "decoded-rgb" in steps:
            raise ValueError("A rejected boundary decoded pixels or used an unexpected error")
    indexed = {row["case"]: row for row in records}
    landscape = indexed["exact-body"]["image"]
    portrait = indexed["portrait-height"]["image"]
    if (indexed["exact-body"]["bodyBytesRead"] != policy["maxBodyBytes"]
            or indexed["body-over"]["declaredBodyBytes"] != policy["maxBodyBytes"] + 1
            or indexed["exact-body"]["fileBytes"] != policy["maxBytes"]
            or landscape["width"] != policy["maxWidth"] or portrait["height"] != policy["maxHeight"]
            or landscape["width"] * landscape["height"] != policy["maxPixels"]
            or portrait["width"] * portrait["height"] != policy["maxPixels"]
            or not any(row["backendPhase"] == "after-cleanup" for row in samples)
            or not any(row["browserPhase"] == "composited-native" for row in samples)):
        raise ValueError("Incomplete exact multipart boundary or resource cleanup measurements")
    gpu = gpu_samples(folder / "gpu.csv")
    cuda_peaks = [phase for row in records for phase in row["phases"] if "peakAllocated" in phase]
    peaks = summarize_samples(samples)
    baselines = [row for row in samples if row["backendPhase"] == "model-resident"]
    cleanup = [row for row in samples if row["backendPhase"] == "after-cleanup"][-1]
    per_phase = {}
    for kind in ("backendPhase", "browserPhase"):
        for phase in {row[kind] for row in samples}:
            rows = [row for row in samples if row[kind] == phase and row.get("browser")
                    and row["browser"]["privateCommit"]]
            if rows:
                per_phase[f"{kind}:{phase}"] = summarize_samples(rows)
    return {
        "environment": measurement["environment"], "browser": browser["userAgent"],
        "edgeVersion": (folder / "edge-profile/Last Version").read_text(encoding="utf-8").strip(),
        "modelId": measurement["modelId"], "artifactDigest": measurement["artifactDigest"],
        "sourceSha256": measurement["sourceSha256"], "gitHead": measurement["gitHead"], "peaks": peaks,
        "beforeModel": samples[0], "modelResident": baselines[0], "cleanup": cleanup,
        "perPhase": per_phase, "requestCount": len(records),
        "torchResident": measurement["residentTorchBytes"],
        "torchPeak": {name: max(row[name] for row in cuda_peaks) for name in ("peakAllocated", "peakReserved")}
        if cuda_peaks else None,
        "gpuOverall": {"peakUsedMiB": max(row["usedMiB"] for row in gpu),
                       "minFreeMiB": min(row["freeMiB"] for row in gpu), "samples": len(gpu)},
        "evidence": {name: direct_digest(folder / name) for name in
                     ("samples.json", "gpu.csv", "requests.json", "browser.json", "measurement.json")},
    }


def direct_digest(path):
    return {"path": path.as_posix(), "sha256": digest(path)}


def finish(root, target):
    policy = validate_policy(read_json(root / "candidate-policy.json"))
    cases = read_json(root / "measured-cases.json")["cases"]
    models = {device: validate_run(root, device, policy, cases) for device in ("cpu", "cuda")}
    for key in ("modelId", "artifactDigest", "sourceSha256", "gitHead", "edgeVersion"):
        if models["cpu"][key] != models["cuda"][key]:
            raise ValueError(f"CPU and CUDA runs used different {key}")
    safety = {}
    for device, values in models.items():
        memory = values["peaks"]
        baseline = values["beforeModel"]["system"]
        # Reserve one additional observed whole-workload increase for background variation.
        commit_growth = max(0, memory["systemPeakCommit"] - baseline["commit"])
        physical_growth = max(0, baseline["available"] - memory["minAvailablePhysical"])
        available_gpu = values["gpuOverall"]["minFreeMiB"]
        gpu_reserve = (values["torchPeak"]["peakReserved"] / 2**20) if device == "cuda" else 0
        safety[device] = {"commitGrowth": commit_growth, "physicalAvailabilityDrop": physical_growth,
                          "reserveCommit": commit_growth, "reservePhysical": physical_growth,
                          "reserveVramMiB": gpu_reserve,
                          "passes": memory["minCommitHeadroom"] > commit_growth
                          and memory["minAvailablePhysical"] > physical_growth and available_gpu > gpu_reserve}
    if any(not value["passes"] for value in safety.values()):
        raise ValueError("Measured system headroom cannot support the candidate with the observed-workload reserve")
    target.parent.mkdir(parents=True, exist_ok=True)
    write_record(target, policy)
    write_record(root / "report.json", {
        "status": "passed", "gate": "U", "policy": policy, "policySha256": digest(target),
        "fixtureRegistry": direct_digest(root / "fixtures.json"),
        "controlledRegistry": direct_digest(root / "boundaries.json"),
        "envelopeCalibration": direct_digest(root / "envelope-edge/requests.json"),
        "policyAnalysisSourceSha256": digest(Path(__file__)),
        "cases": direct_digest(root / "measured-cases.json"), "measured": models, "resourceReserve": safety,
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "candidate", "finish"))
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--policy-output", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    require_workspace_path(root, ROOT / "outputs/evidence")
    if not root.is_relative_to(ROOT / "outputs/evidence/upload"):
        raise ValueError("Use the upload evidence directory or one of its children")
    if args.action == "prepare":
        prepare(root)
    elif args.action == "candidate":
        candidate(root)
    else:
        target = (args.policy_output or ROOT / "outputs/config/upload-policy.json").resolve()
        if not (target.is_relative_to(root) or target.is_relative_to(ROOT / "outputs/config")):
            raise ValueError("Keep the policy in ignored configuration or probe evidence")
        finish(root, target)
