"""Inventory authorized ISIC uploads and prepare lossless fixture pairs."""

import argparse
from collections import Counter
import csv
from io import BytesIO
from pathlib import Path
import zipfile

from PIL import Image

from tools.probes.parity import write_record
from tools.reproduce_run3 import ROOT, require_workspace_path
from tools.run3_artifacts import digest, require_digest
from tools.run3_training import read_json


def orientation(image):
    raw = image.info.get("exif")
    if raw:
        metadata = Image.Exif()
        metadata.load(raw)
        return metadata.get(274)
    return None


def fixture_metadata(path):
    with Image.open(path) as image:
        width, height = image.size
        metadata = {"format": image.format, "mode": image.mode, "width": width, "height": height,
                    "pixels": width * height, "orientation": orientation(image)}
        image.verify()
    return {**metadata, "bytes": path.stat().st_size, "sha256": digest(path)}


def verify_fixture(path, record):
    meta = fixture_metadata(path)
    if any(record[key] != value for key, value in meta.items()):
        raise ValueError(f"Fixture identity or metadata mismatch: {path}")
    return meta


def scan(archive, members):
    with zipfile.ZipFile(archive) as source:
        for member, assignment in members.items():
            with source.open(member) as stream, Image.open(stream) as image:
                width, height = image.size
                if (width, height) != (int(assignment["width"]), int(assignment["height"])):
                    raise ValueError(f"Archive geometry differs from verified split: {member}")
                yield {**assignment, "archive": archive.name, "member": member,
                       "width": width, "height": height, "pixels": width * height,
                       "bytes": source.getinfo(member).file_size, "mode": image.mode,
                       "orientation": orientation(image)}


def select(rows):
    choices = {}
    for field in ("width", "height", "pixels", "bytes"):
        ranked = sorted(rows, key=lambda row: (row[field], row["image_id"]))
        choices[f"max-{field}"] = ranked[-1]
        if field == "pixels":
            choices["small"] = ranked[0]
            choices["typical"] = ranked[len(rows) // 2]
            choices["large"] = ranked[9 * len(rows) // 10]
    choices["wide"] = max(rows, key=lambda r: r["width"] / r["height"])
    choices["tall"] = min(rows, key=lambda r: r["width"] / r["height"])
    for label in ("mode", "orientation"):
        for value in {r[label] for r in rows} - {None}:
            choices[f"{label}-{value}"] = min((r for r in rows if r[label] == value),
                                             key=lambda r: (r["pixels"], r["image_id"]))
    return choices


def prepare(root, reproduction):
    record = read_json(reproduction)
    inputs = reproduction.parent / "input-record.json"
    assignments = reproduction.parent / "folds/splits.csv"
    require_digest(inputs, record["dataDigest"])
    require_digest(assignments, record["splitDigest"])
    acquired = read_json(inputs)
    if acquired["status"] != "acquired" or not acquired["authorization"]:
        raise ValueError("The verified ISIC acquisition and permission record is required")
    archives = {entry["name"]: entry for entry in acquired["archives"]}
    dataset = Path(acquired["dataset"]).resolve()
    by_archive = {}
    with assignments.open(newline="", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            archive, member = row["image_path"].split("!", 1)
            if Path(archive).resolve().parent != dataset:
                raise ValueError("Source path differs from the authorized dataset")
            by_archive.setdefault(Path(archive).name, {})[member] = row
    rows = []
    for name, members in by_archive.items():
        archive = dataset / name
        require_digest(archive, archives[name]["sha256"])
        rows.extend(scan(archive, members))
        print(f"Verified {name}: {len(members)} JPEG headers", flush=True)

    target = root / "fixtures"
    target.mkdir(parents=True, exist_ok=False)
    choices = select(rows)
    fixtures = []
    for row in {row["image_id"]: row for row in choices.values()}.values():
        source_id = row["image_id"]
        with zipfile.ZipFile(dataset / row["archive"]) as archive:
            raw = archive.read(row["member"])
        jpeg = target / f"{source_id}.jpg"
        jpeg.write_bytes(raw)
        png = target / f"{source_id}.png"
        with Image.open(BytesIO(raw)) as image:
            rgb = image.convert("RGB")
            rgb.save(png, "PNG")
        with Image.open(png) as image:
            if image.tobytes() != rgb.tobytes():
                raise ValueError("Lossless RGB conversion changed decoded pixels")
        for path, conversion in (
            (jpeg, "Original archive member, byte-for-byte"),
            (png, "Lossless decoded Pillow RGB without rotation, resize or EXIF metadata"),
        ):
            fixtures.append({"id": path.name, "path": path.relative_to(root).as_posix(),
                             "sourceId": source_id, "sourceMember": row["member"],
                             "sourceArchive": archives[row["archive"]], "sourceJpegSha256": digest(jpeg),
                             "authorization": acquired["authorization"], "licenseSource": acquired["license_source"],
                             "kind": "original" if path == jpeg else "derived", "conversion": conversion,
                             "reasons": [name for name, chosen in choices.items() if chosen == row],
                             **fixture_metadata(path)})
    write_record(root / "fixtures.json", {
        "archiveVerification": [archives[name] for name in by_archive], "inputRecordSha256": digest(inputs),
        "splitSha256": digest(assignments), "scanned": len(rows),
        "sourceModes": dict(Counter(row["mode"] for row in rows)),
        "sourceOrientations": dict(Counter(str(row["orientation"]) for row in rows)),
        "choices": {name: row["image_id"] for name, row in choices.items()},
        "maxima": {key: max(row[key] for row in rows) for key in ("width", "height", "pixels", "bytes")},
        "fixtures": fixtures,
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--reproduction", type=Path, required=True)
    args = parser.parse_args()
    require_workspace_path(args.root.resolve(), ROOT / "outputs/evidence")
    if not args.root.resolve().is_relative_to(ROOT / "outputs/evidence/upload"):
        raise ValueError("Use the upload evidence directory or one of its children")
    prepare(args.root, args.reproduction)
