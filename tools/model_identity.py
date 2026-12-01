"""Pure Run 3 profile and activation identity shared by staging and serving."""

import hashlib
import json


def canonical_digest(value):
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def profile_digest(profile):
    return canonical_digest(profile)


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
