"""Standalone Stage 2 FP32 reference for the selected Run 3 checkpoint."""

import argparse
from dataclasses import replace
from datetime import UTC, datetime
import json
import math
import os
from pathlib import Path
import platform
import subprocess
import sys
from time import perf_counter

import numpy as np
import PIL
from PIL import Image
import torch
import torchvision

from lesioncam import data, gradcam
from lesioncam.config import CLASSES, Config
from lesioncam.model import build_model
from tools.reproduce_run3 import ROOT, git, require_workspace_path
from tools.run3_artifacts import artifact_manifest, canonical_digest, digest, require_digest, select_candidates
from tools.run3_training import read_json


def write_record(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, indent=2, allow_nan=False)
        stream.write("\n")


def verify_activation(path, trusted):
    activation = read_json(path)
    record = read_json(trusted)
    link = activation["reproductionManifest"]
    linked = Path(link["path"])
    if linked.is_absolute() or (path.parent / linked).resolve() != trusted.resolve():
        raise ValueError("The activation must link to the supplied trusted reproduction manifest")
    require_digest(trusted, link["sha256"])
    winner = record["winner"]
    candidates = record["candidates"]
    chosen = select_candidates(candidates)
    if winner != next(row for row in candidates if row["fold"] == chosen):
        raise ValueError("The trusted reproduction has an inconsistent validation winner")
    expected = artifact_manifest(record, winner, "validation-selected", link)
    if canonical_digest(activation) != canonical_digest(expected):
        raise ValueError("Incompatible winner activation manifest")
    checkpoint = path.parent / expected["artifactPath"]
    require_digest(checkpoint, winner["checkpointDigest"])
    return {"checkpoint": checkpoint, "activation": activation, "record": record,
            "activationSha256": digest(path), "reproductionSha256": digest(trusted)}


def load_model(verified, device):
    activation = verified["activation"]
    ckpt = torch.load(verified["checkpoint"], map_location="cpu", weights_only=True)
    config = verified["record"]["effectiveConfig"]["values"]
    if (type(ckpt["fold"]) is not int or ckpt["fold"] != activation["fold"]
            or type(ckpt["epoch"]) is not int or ckpt["epoch"] != activation["epoch"]
            or canonical_digest(ckpt["config"]) != canonical_digest(config)):
        raise ValueError("Checkpoint metadata disagrees with the verified activation")
    cfg = Config(**config)
    model = build_model(replace(cfg, pretrained=False))
    model.load_state_dict(ckpt["model"], strict=True)
    if gradcam.target_layer(model, cfg.arch) is not getattr(model, activation["profile"]["targetModule"]):
        raise ValueError("Grad-CAM target layer disagrees with the verified activation")
    return model.to(device).eval(), cfg


def requested_device(name):
    if name == "cuda" and not torch.cuda.is_available():
        raise ValueError("CUDA was requested but is unavailable")
    return torch.device(name)


def preprocess(path, fixture, cfg):
    require_digest(path, fixture["sha256"])
    with Image.open(path) as image:
        if image.format != fixture["format"] or image.size != (fixture["width"], fixture["height"]):
            raise ValueError(f"Incorrect encoded image format or dimensions: {path}")
    _, width, height, pixels = data._process_one((str(path), cfg.hash_size, cfg.cache_size))
    if (width, height) != (fixture["width"], fixture["height"]):
        raise ValueError(f"Unexpected research cache dimensions: {path}")
    _, transform = data.make_transforms(cfg)
    tensor, _ = data.CachedImages(pixels[None], [0], [fixture["labelIndex"]], transform)[0]
    return tensor.unsqueeze(0)


def synchronize(device):
    if device.type == "cuda":
        torch.cuda.synchronize(device)


def timed(device, operation, *args):
    synchronize(device)
    start = perf_counter()
    value = operation(*args)
    synchronize(device)
    return value, perf_counter() - start


def classify(model, tensor):
    with torch.no_grad():
        logits = model(tensor).float()
        return logits[0], torch.softmax(logits, dim=1)[0]


def target_map(model, layer, tensor, target):
    camera = gradcam.GradCAM(model, layer)
    try:
        _, (native,) = camera(tensor, [target])
        return native[0]
    finally:
        camera.remove()
        camera._acts = None


def measure(model, arch, tensor, size, device, started_at=None):
    start = perf_counter() if started_at is None else started_at
    (logits, scores), classification = timed(device, classify, model, tensor)
    prediction = int(scores.argmax().item())
    layer = gradcam.target_layer(model, arch)
    native, full, cam_seconds, upsample_seconds = [], [], [], []
    for index in range(len(CLASSES)):
        target = torch.tensor([index], device=device, dtype=torch.long)
        grid, cam_time = timed(device, target_map, model, layer, tensor, target)
        spatial, upsample_time = timed(device, gradcam.upsample, grid, size)
        native.append(grid.cpu().numpy())
        full.append(spatial.cpu().numpy())
        if index == 0:
            first_target = perf_counter() - start
        cam_seconds.append(cam_time)
        upsample_seconds.append(upsample_time)
    arrays = {"logits": logits.cpu().numpy(), "scores": scores.cpu().numpy(),
              "native": np.stack(native), "full": np.stack(full)}
    if any(array.dtype != np.float32 or not np.isfinite(array).all() for array in arrays.values()):
        raise ValueError("Nonfinite values or unexpected dtype in Stage 2 reference")
    labels = {"predictedIndex": prediction, "predictedClass": CLASSES[prediction], "targets": list(CLASSES),
              "empty": [not bool(np.any(grid)) for grid in native]}
    return arrays, labels, {"classification": classification, "cam": cam_seconds,
                             "upsample": upsample_seconds, "firstTarget": first_target}


def environment(device):
    driver = None
    if device.type == "cuda":
        command = ["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader,nounits"]
        driver = subprocess.check_output(command, text=True).splitlines()
    return {
        "interpreter": sys.executable, "python": platform.python_version(), "os": platform.platform(),
        "processor": os.getenv("PROCESSOR_IDENTIFIER") or platform.processor(), "logicalCpus": os.cpu_count(),
        "torch": torch.__version__, "torchvision": torchvision.__version__, "numpy": np.__version__,
        "pillow": PIL.__version__, "requestedDevice": device.type,
        "accelerator": torch.cuda.get_device_name(device) if device.type == "cuda" else None,
        "driver": driver, "cudaRuntime": torch.version.cuda,
        "cudnnVersion": torch.backends.cudnn.version(), "dtype": "float32", "autocast": False,
        "matmulPrecision": torch.get_float32_matmul_precision(),
        "matmulTf32": torch.backends.cuda.matmul.allow_tf32, "cudnnTf32": torch.backends.cudnn.allow_tf32,
        "cudnnBenchmark": torch.backends.cudnn.benchmark,
        "deterministicAlgorithms": torch.are_deterministic_algorithms_enabled(),
        "threads": torch.get_num_threads(), "interopThreads": torch.get_num_interop_threads(),
    }


def run_probe(args):
    from tools.probes.parity_evidence import expected_runs, validate_registry

    require_workspace_path(args.output.resolve(), ROOT / "outputs/evidence/parity")
    started_at = datetime.now(UTC).isoformat()
    device = requested_device(args.device)
    if args.repeats < 3 or args.threads < 1:
        raise ValueError("Request at least three warm repetitions and one CPU thread")
    torch.set_num_threads(args.threads)
    torch.set_num_interop_threads(1)
    torch.set_float32_matmul_precision("highest")
    torch.backends.cudnn.allow_tf32 = False
    start = perf_counter()
    if device.type == "cuda":
        torch.cuda.init()
    synchronize(device)
    device_init = perf_counter() - start
    verified, identity_time = timed(device, verify_activation, args.model_manifest, args.reproduction_manifest)
    (model, cfg), load_time = timed(device, load_model, verified, device)
    batch = read_json(args.fixtures)
    validate_registry(batch)
    if batch["modelId"] != verified["activation"]["modelId"]:
        raise ValueError("Fixtures were registered for a different selected model")
    fixture_rows = [row for row in batch["fixtures"] if row["set"] == args.split]
    entries = {row["id"]: row for row in fixture_rows}
    if not entries or len(entries) != len(fixture_rows):
        raise ValueError("Missing or duplicate fixture IDs")
    args.output.mkdir(parents=True, exist_ok=False)
    results = []
    with torch.autocast(device.type, enabled=False):
        for index, (fixture_id, phase, repeat) in enumerate(expected_runs(list(entries), args.repeats)):
            fixture = entries[fixture_id]
            path = args.fixtures.parent / fixture["path"]
            size = (fixture["height"], fixture["width"])
            start = perf_counter()
            cpu_tensor, prep_time = timed(device, preprocess, path, fixture, cfg)
            tensor, transfer_time = timed(device, cpu_tensor.to, device)
            arrays, labels, timings = measure(model, cfg.arch, tensor, size, device, start)
            elapsed = perf_counter() - start
            arrays["tensor"] = cpu_tensor.numpy()
            require_digest(path, fixture["sha256"])
            name = f"{index:02d}-{fixture_id}-{phase}{repeat}.npz"
            destination = args.output / name
            np.savez_compressed(destination, **arrays)
            results.append({
                "fixture": fixture_id, "fixtureSha256": fixture["sha256"], "phase": phase, "repeat": repeat,
                "dimensions": list(size), **labels, "arrayFile": name, "arraySha256": digest(destination),
                "seconds": {"preprocess": prep_time, "transfer": transfer_time, **timings, "allTargets": elapsed},
            })
    if not all(math.isfinite(row["seconds"]["allTargets"]) for row in results):
        raise ValueError("Invalid performance measurements")
    write_record(args.output / "measurements.json", {
        "split": args.split, "batchSize": 1, "repeats": args.repeats, "command": sys.argv,
        "startedAt": started_at,
        "model": verified["activation"], "activationSha256": verified["activationSha256"],
        "reproductionSha256": verified["reproductionSha256"], "fixtureManifestSha256": digest(args.fixtures),
        "gitHead": git("rev-parse", "HEAD"), "probeSha256": digest(Path(__file__)),
        "environment": environment(device),
        "initializationSeconds": {"device": device_init, "verifyArtifact": identity_time, "modelLoad": load_time},
        "measurements": results,
    })
    print(f"{args.device} {args.split}: captured {len(results)} measurements in {args.output}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-manifest", type=Path, required=True)
    parser.add_argument("--reproduction-manifest", type=Path, required=True)
    parser.add_argument("--fixtures", type=Path, required=True)
    parser.add_argument("--device", choices=("cpu", "cuda"), required=True)
    parser.add_argument("--split", choices=("calibration", "verification"), required=True)
    parser.add_argument("--repeats", type=int, required=True)
    parser.add_argument("--threads", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    run_probe(parser.parse_args())


if __name__ == "__main__":
    main()
