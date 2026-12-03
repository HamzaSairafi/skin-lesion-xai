"""Validate and restore the configured Run 3 model for one Flask process."""

from _thread import LockType
from base64 import b64encode
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
import hashlib
from io import BytesIO
import json
import logging
import math
from pathlib import Path
import pickle
import re
from threading import Lock

import numpy as np
from PIL import Image
import torch
from torch import nn

from lesioncam import data, gradcam
from lesioncam.config import CLASSES, Config
from lesioncam.gradcam import target_layer
from lesioncam.model import build_model
from tools.model_identity import artifact_manifest, canonical_digest


ROOT = Path(__file__).resolve().parents[1]
TRUSTED_REPRODUCTION = ROOT / "outputs/reproductions/run3-repro/manifest.json"
GATE_P = ROOT / "outputs/evidence/parity"
LOGGER = logging.getLogger(__name__)
SHA256 = re.compile(r"[a-f0-9]{64}")
LOAD_ERRORS = (OSError, ValueError, LookupError, TypeError, RuntimeError, AttributeError, AssertionError,
               EOFError, pickle.UnpicklingError)
PUBLIC_FIELDS = ("modelId", "label", "runId", "fold", "epoch", "validationMacroAuc")


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def reject_constant(value):
    raise ValueError("Non-finite JSON constant")


def read_manifest(raw):
    value = json.loads(raw, object_pairs_hook=unique_object, parse_constant=reject_constant)
    if not isinstance(value, dict) or type(value.get("schemaVersion")) is not int or value["schemaVersion"] != 1:
        raise ValueError("Unsupported manifest schema")
    return value


def trusted_candidates(record, config):
    selection = record["selection"]
    if (not SHA256.fullmatch(record["runId"]) or selection["metric"] != "validation macro AUC"
            or type(selection["firstEligibleEpoch"]) is not int or selection["firstEligibleEpoch"] != 5
            or config.select_from_epoch != 5 or type(config.epochs) is not int or config.epochs <= 5):
        raise ValueError("Incompatible Run 3 selection record")
    by_fold = {}
    for candidate in record["candidates"]:
        fold, epoch, score = (candidate[key] for key in ("fold", "epoch", "validationMacroAuc"))
        if (type(fold) is not int or fold not in range(5) or fold in by_fold
                or type(epoch) is not int or not 5 <= epoch < config.epochs
                or type(score) not in (float, int) or not 0 <= score <= 1 or not math.isfinite(score)
                or not SHA256.fullmatch(candidate["checkpointDigest"])):
            raise ValueError("Invalid trusted candidate")
        by_fold[fold] = candidate
    if set(by_fold) != set(range(5)):
        raise ValueError("Incomplete trusted candidates")
    winner = min(by_fold.values(), key=lambda row: (-row["validationMacroAuc"], row["fold"]))
    if canonical_digest(record["winner"]) != canonical_digest(winner):
        raise ValueError("Trusted winner disagrees with its validation records")
    return by_fold, winner["fold"]


def validate_activation(path):
    # Resolve relative application configuration from the repository, independently of cwd.
    path = (ROOT / path).resolve()
    activation = read_manifest(path.read_bytes())
    link = activation["reproductionManifest"]
    linked = Path(link["path"])
    trusted = TRUSTED_REPRODUCTION.resolve()
    if linked.drive or linked.is_absolute() or (path.parent / linked).resolve() != trusted:
        raise ValueError("Activation does not link to the trusted reproduction record")
    raw = trusted.read_bytes()
    if hashlib.sha256(raw).hexdigest() != link["sha256"]:
        raise ValueError("Trusted reproduction digest mismatch")
    record = read_manifest(raw)
    config_values = record["effectiveConfig"]["values"]
    cfg = Config(**config_values)
    candidates, winner_fold = trusted_candidates(record, cfg)
    fold = activation["fold"]
    if type(fold) is not int or fold not in candidates:
        raise ValueError("Activation fold was not verified")
    role = "validation-selected" if fold == winner_fold else "replacement-test"
    expected = artifact_manifest(record, candidates[fold], role, link)
    if canonical_digest(activation) != canonical_digest(expected):
        raise ValueError("Incompatible activation metadata or Run 3 profile")
    checkpoint = path.parent / expected["artifactPath"]
    if checkpoint.resolve().parent != path.parent:
        raise ValueError("Checkpoint escapes its activation directory")
    return expected, checkpoint, cfg, config_values


def configure_precision():
    torch.set_num_threads(4)
    if torch.get_num_interop_threads() != 1:
        torch.set_num_interop_threads(1)
    torch.set_float32_matmul_precision("highest")
    torch.backends.cudnn.allow_tf32 = False
    torch.backends.cudnn.benchmark = False


def restore_checkpoint(path, activation, cfg, config_values):
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != activation["artifactDigest"]:
            raise ValueError("Checkpoint digest mismatch")
        stream.seek(0)
        checkpoint = torch.load(stream, map_location="cpu", weights_only=True)
    if (not isinstance(checkpoint, dict) or set(checkpoint) != {"fold", "epoch", "config", "model"}
            or any(type(checkpoint[key]) is not int or checkpoint[key] != activation[key] for key in ("fold", "epoch"))
            or not isinstance(checkpoint["config"], dict)
            or canonical_digest(checkpoint["config"]) != canonical_digest(config_values)):
        raise ValueError("Invalid checkpoint metadata")
    model = build_model(replace(cfg, pretrained=False)).float()
    head = model.fc
    profile = activation["profile"]
    if (not isinstance(head, nn.Sequential) or len(head) != 2 or not isinstance(head[0], nn.Dropout)
            or head[0].p != profile["dropout"] or not isinstance(head[1], nn.Linear)
            or list(head[1].weight.shape) != profile["headShape"]
            or target_layer(model, cfg.arch) is not getattr(model, profile["targetModule"])):
        raise ValueError("Model construction disagrees with the supported head or Grad-CAM target")
    state = checkpoint["model"]
    expected = model.state_dict()
    if not isinstance(state, dict) or state.keys() != expected.keys():
        raise ValueError("Checkpoint parameter names differ from the model")
    for name, template in expected.items():
        tensor = state[name]
        if (not isinstance(tensor, torch.Tensor) or tensor.device.type != "cpu"
                or tensor.layout != torch.strided or tensor.dtype != template.dtype or tensor.shape != template.shape
                or (tensor.is_floating_point() and not torch.isfinite(tensor).all().item())):
            raise ValueError("Invalid checkpoint parameter")
    model.load_state_dict(state, strict=True)
    return model


def place_model(model, device):
    if device.type == "cuda":
        torch.cuda.init()
    return model.to(device)


@dataclass
class ModelRuntime:
    model: nn.Module
    device: torch.device
    metadata: dict
    cache_size: int
    evaluation_transform: object
    reproduction_digest: str | None = None
    lock: LockType = field(default_factory=Lock, init=False, repr=False)

    @contextmanager
    def operation(self):
        """Hold the model lock and reference precision for a future inference operation."""
        with self.lock, torch.autocast(self.device.type, enabled=False):
            yield self.model


def load_score_tolerance():
    try:
        report = json.loads((GATE_P / "report.json").read_bytes())
        raw = (GATE_P / "tolerances.json").read_bytes()
        tolerance = json.loads(raw)["limits"]["unitSum"]
        if (report["status"] == "passed" and report["gate"] == "P"
                and hashlib.sha256(raw).hexdigest() == report["tolerancesSha256"]
                and type(tolerance) in (float, int) and 0 <= tolerance <= 1):
            return tolerance
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


@dataclass(frozen=True)
class ClassificationResult:
    model_id: str
    image_id: str
    scores: tuple
    index: int

    def public(self):
        return {"predictedClass": CLASSES[self.index],
                "scores": [{"classId": key, "score": score} for key, score in zip(CLASSES, self.scores)]}


def validate_scores(scores, index, tolerance):
    if (len(scores) != len(CLASSES) or any(not math.isfinite(value) or not 0 <= value <= 1 for value in scores)
            or abs(math.fsum(scores) - 1) > tolerance
            or type(index) is not int or index != max(range(len(CLASSES)), key=scores.__getitem__)):
        raise ValueError("Invalid classification scores")


def preprocess_rgb(runtime, rgb):
    # Match the research cache raster, then reuse its evaluation transform.
    with rgb.resize((runtime.cache_size, runtime.cache_size), Image.BILINEAR, reducing_gap=3.0) as resized:
        pixels = np.asarray(resized, dtype=np.uint8)
    dataset = data.CachedImages(pixels[None], [0], [0], runtime.evaluation_transform)
    tensor, _ = dataset[0]
    return tensor.unsqueeze(0)


def classify_image(runtime, upload, tolerance):
    if tuple(runtime.metadata["classes"]) != CLASSES:
        raise ValueError("Invalid model class order")
    tensor = preprocess_rgb(runtime, upload.rgb)
    with runtime.operation() as model, torch.no_grad():
        logits = model(tensor.to(runtime.device))
        if logits.shape != (1, len(CLASSES)) or logits.dtype != torch.float32 or not torch.isfinite(logits).all():
            raise ValueError("Invalid FP32 classification logits")
        scores = tuple(torch.softmax(logits, dim=1)[0].cpu().tolist())
    index = max(range(len(CLASSES)), key=scores.__getitem__)
    validate_scores(scores, index, tolerance)
    return ClassificationResult(runtime.metadata["modelId"], upload.image_id, scores, index)


@dataclass(frozen=True)
class Attribution:
    model_id: str
    image_id: str
    index: int
    native: torch.Tensor
    full: torch.Tensor
    empty: bool


def validate_map(values, shape):
    if tuple(values.shape) != shape or values.dtype != torch.float32:
        raise ValueError("Unexpected attribution shape or dtype")
    minimum, maximum = torch.aminmax(values)
    if not 0 <= minimum.item() <= maximum.item() <= 1:
        raise ValueError("Attribution values must be finite and normalized")


def compute_attribution(runtime, upload, target):
    if target not in CLASSES or tuple(runtime.metadata["classes"]) != CLASSES:
        raise ValueError("Invalid attribution target or class order")
    if runtime.metadata["architecture"] != "resnet50":
        raise ValueError("Unsupported attribution grid")
    index = CLASSES.index(target)
    tensor = preprocess_rgb(runtime, upload.rgb)
    size = (upload.rgb.height, upload.rgb.width)
    with runtime.operation() as model:
        camera = gradcam.GradCAM(model, gradcam.target_layer(model, "resnet50"))
        try:
            _, (grid,) = camera(tensor.to(runtime.device), [torch.tensor([index], device=runtime.device)])
        finally:
            try:
                camera.remove()
            finally:
                camera._acts = None
        validate_map(grid, (1, 7, 7))
        native = grid[0].detach()
        full = gradcam.upsample(native, size).detach()
        validate_map(full, size)
        empty = not torch.any(native).item()
        return Attribution(runtime.metadata["modelId"], upload.image_id, index, native.cpu(), full.cpu(), empty)


def render_attribution(attribution):
    target = CLASSES[attribution.index]
    if attribution.empty:
        return {"status": "empty", "target": target}
    values = attribution.full.numpy()
    rgba = np.empty((*values.shape, 4), dtype=np.uint8)
    rgba[..., 0] = 255
    rgba[..., 1] = values * 180
    rgba[..., 2] = (1 - values) * 100
    rgba[..., 3] = np.maximum(values * 255, values > 0)
    with Image.fromarray(rgba) as image, BytesIO() as output:
        image.save(output, format="PNG")
        width, height = image.size
        with output.getbuffer() as png:
            encoded = b64encode(png).decode("ascii")
    return {"status": "ok", "target": target, "width": width, "height": height, "pngBase64": encoded}


def explain_image(runtime, upload, target):
    return render_attribution(compute_attribution(runtime, upload, target))


@dataclass
class ModelService:
    runtime: ModelRuntime | None = None
    error: dict | None = None

    def status(self):
        if self.runtime is not None:
            return {"status": "ready", "model": self.runtime.metadata}
        return {"status": "unavailable", "error": self.error}


def unavailable(code, message):
    return ModelService(error={"code": code, "message": message})


def load_service(manifest):
    missing = "The configured trained model files are missing."
    incompatible = "The configured trained model could not be verified or restored."
    if not manifest:
        return unavailable("model_missing", "No trained model is configured.")
    try:
        activation, checkpoint, cfg, config_values = validate_activation(Path(manifest))
        configure_precision()
        model = restore_checkpoint(checkpoint, activation, cfg, config_values)
    except FileNotFoundError:
        return unavailable("model_missing", missing)
    except LOAD_ERRORS as error:
        LOGGER.warning("Model activation failed (%s)", type(error).__name__)
        return unavailable("model_incompatible", incompatible)
    device_type = "cuda"
    try:
        if not torch.cuda.is_available():
            device_type = "cpu"
        device = torch.device(device_type)
        model = place_model(model, device).eval()
    except LOAD_ERRORS as error:
        LOGGER.warning("Model placement failed on %s (%s)", device_type, type(error).__name__)
        message = "The trained model could not initialize on CUDA." if device_type == "cuda" else incompatible
        return unavailable("model_incompatible", message)
    metadata = {key: activation[key] for key in PUBLIC_FIELDS}
    metadata.update(architecture=cfg.arch, classes=list(cfg.classes), device=device.type)
    _, evaluation = data.make_transforms(cfg)
    return ModelService(runtime=ModelRuntime(model, device, metadata, cfg.cache_size, evaluation,
                                             reproduction_digest=activation["reproductionManifest"]["sha256"]))
