"""Serve registered gallery assets and report their verified split membership."""

from collections import Counter
from hashlib import sha256
from io import BytesIO
from pathlib import Path, PureWindowsPath
import re
from urllib.parse import urlsplit
import warnings

from flask import Blueprint, Response, current_app, jsonify, url_for
import pandas as pd
from PIL import Image

from lesioncam.config import CLASSES, Config
from lesioncam.splits import fold_roles
from tools.model_identity import artifact_manifest

from . import inference


gallery = Blueprint("gallery", __name__)
ASSET_ROOT = inference.ROOT / "data/gallery"
IMAGE_TYPES = {"JPEG": "image/jpeg", "PNG": "image/png"}
RELATIONSHIPS = ("training", "validation", "held_out_test")
PUBLIC_FIELDS = ("id", "source", "sourceId", "permission", "label", "fold")
GALLERY_ERRORS = (OSError, ValueError, TypeError, KeyError, AttributeError, Image.DecompressionBombError,
                  Image.DecompressionBombWarning, SyntaxError, OverflowError)


def load_examples(manifest):
    if not manifest:
        raise ValueError("Gallery manifest is absent")
    value = inference.read_manifest((inference.ROOT / manifest).read_bytes())
    examples = value["examples"]
    if not isinstance(examples, list) or len(examples) != 6:
        raise ValueError("Gallery must contain six examples")
    text_fields = ("dataset", "source", "sourceId", "sourceReference", "permission", "restrictions",
                   "assetPath", "sha256", "selectionRationale")
    for row in examples:
        if (not all(isinstance(row[key], str) and row[key].strip() for key in text_fields)
                or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", row["id"])
                or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", row["sourceId"])
                or not inference.SHA256.fullmatch(row["sha256"])
                or row["label"] not in CLASSES or row["format"] not in IMAGE_TYPES
                or type(row["fold"]) is not int or row["fold"] not in range(5)
                or type(row["cluster"]) is not int or row["cluster"] < 0
                or row["primaryRelationship"] not in RELATIONSHIPS
                or not all(type(row[key]) is int and row[key] > 0 for key in ("bytes", "width", "height", "pixels"))
                or row["pixels"] != row["width"] * row["height"]):
            raise ValueError("Invalid gallery example")
        url = urlsplit(row["sourceReference"])
        if url.scheme != "https" or not url.hostname or url.username or url.password:
            raise ValueError("Gallery source reference must be public HTTPS")
    if (Counter(row["label"] for row in examples) != dict.fromkeys(CLASSES, 2)
            or any(len({row[key] for row in examples}) != 6 for key in ("id", "sourceId", "assetPath", "sha256"))):
        raise ValueError("Repeated gallery entry or incorrect class counts")
    return examples


def verified_asset(row):
    path = Path(row["assetPath"])
    windows_path = PureWindowsPath(row["assetPath"])
    root = ASSET_ROOT.resolve()
    if path.is_absolute() or windows_path.anchor or ".." in windows_path.parts or ":" in row["assetPath"]:
        raise ValueError("Invalid gallery asset path")
    resolved = (root / path).resolve(strict=True)
    if not resolved.is_relative_to(root) or not resolved.is_file() or resolved.stat().st_size != row["bytes"]:
        raise ValueError("Missing or incompatible gallery asset")
    with resolved.open("rb") as stream:
        raw = stream.read(row["bytes"] + 1)
    if len(raw) != row["bytes"] or sha256(raw).hexdigest() != row["sha256"]:
        raise ValueError("Gallery digest mismatch")
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        with Image.open(BytesIO(raw), formats=list(IMAGE_TYPES)) as image:
            if image.format != row["format"] or image.size != (row["width"], row["height"]):
                raise ValueError("Gallery image metadata mismatch")
            image.verify()
        with Image.open(BytesIO(raw), formats=list(IMAGE_TYPES)) as image:
            image.load()
    return raw


def verified_splits(record, directory):
    raw = (directory / "folds/splits.csv").read_bytes()
    if sha256(raw).hexdigest() != record["splitDigest"]:
        raise ValueError("Gallery split digest mismatch")
    splits = pd.read_csv(BytesIO(raw), dtype={"image_id": str})
    if splits.empty or splits.image_id.isna().any() or splits.image_id.duplicated().any():
        raise ValueError("Invalid gallery assignments")
    return splits


def roles_by_id(cfg, splits, fold):
    return {splits.image_id.iat[position]: role
            for role, positions in zip(RELATIONSHIPS, fold_roles(cfg, splits, fold), strict=True)
            for position in positions}


def relationships(examples, runtime):
    trusted = inference.TRUSTED_REPRODUCTION
    try:
        raw = trusted.read_bytes()
        if runtime is not None and sha256(raw).hexdigest() != runtime.reproduction_digest:
            return {}
        record = inference.read_manifest(raw)
        cfg = Config(**record["effectiveConfig"]["values"])
        candidates, winner = inference.trusted_candidates(record, cfg)
        splits = verified_splits(record, trusted.parent)
        indexed = splits.set_index("image_id")
        primary_roles = roles_by_id(cfg, splits, winner)
    except (*GALLERY_ERRORS, IndexError):
        return {}
    for row in examples:
        source = row["sourceId"]
        assigned = indexed.loc[source]
        if ((assigned.label, assigned.fold, assigned.cluster) != (CLASSES.index(row["label"]), row["fold"], row["cluster"])
                or assigned.width != row["width"] or assigned.height != row["height"]
                or primary_roles[source] != row["primaryRelationship"]):
            raise ValueError("Gallery example disagrees with the audited split")
    if runtime is None:
        return {}
    model = runtime.metadata
    fold = model["fold"]
    if fold not in candidates:
        return {}
    expected = artifact_manifest(record, candidates[fold], "validation-selected" if fold == winner else "replacement-test", {})
    if any(model[key] != expected[key] for key in ("runId", "modelId", "fold", "epoch", "validationMacroAuc")):
        return {}
    return primary_roles if fold == winner else roles_by_id(cfg, splits, fold)


def available_gallery(requested_id=None):
    examples = load_examples(current_app.config["GALLERY_MANIFEST"])
    roles = relationships(examples, current_app.extensions["model_service"].runtime)
    asset = None
    for row in examples:
        raw = verified_asset(row)
        if row["id"] == requested_id:
            asset = (raw, IMAGE_TYPES[row["format"]])
    return examples, roles, asset


def unavailable():
    return jsonify(error={"code": "gallery_unavailable", "message": "The research gallery is unavailable."}), 503


@gallery.get("/api/gallery")
def gallery_examples():
    try:
        examples, roles, _ = available_gallery()
    except GALLERY_ERRORS:
        return unavailable()
    response = jsonify(examples=[
        {**{key: row[key] for key in PUBLIC_FIELDS}, "relationship": roles.get(row["sourceId"], "unknown"),
         "imageUrl": url_for(".gallery_image", sample_id=row["id"])}
        for row in examples
    ])
    response.headers["Cache-Control"] = "no-store"
    return response


@gallery.get("/api/gallery/<sample_id>/image")
def gallery_image(sample_id):
    try:
        _, _, asset = available_gallery(sample_id)
    except GALLERY_ERRORS:
        return unavailable()
    if asset is None:
        return jsonify(error={"code": "sample_unknown", "message": "The gallery example is unknown."}), 404
    raw, content_type = asset
    return Response(raw, mimetype=content_type, headers={"Cache-Control": "no-store"})
