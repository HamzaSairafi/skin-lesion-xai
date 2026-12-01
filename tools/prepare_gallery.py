"""Select authorized gallery examples once, or stage the registered original bytes."""

import argparse
from contextlib import ExitStack
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

from PIL import Image, ImageStat

from backend.gallery import ASSET_ROOT, load_examples, roles_by_id, verified_splits
from backend.images import load_upload_policy
from backend.inference import ROOT, TRUSTED_REPRODUCTION
from lesioncam.config import CLASSES, Config
from tools.probes.parity import verify_activation
from tools.run3_artifacts import digest, require_digest


MANIFEST = ROOT / "gallery/manifest.json"
PRIMARY = ROOT / "outputs/models/run3-reproduced/manifest.json"
POLICY = ROOT / "outputs/config/upload-policy.json"
CATALOG = "https://challenge.isic-archive.com/data/#2017"
ARCHIVES = {
    "Training": "ISIC-2017_Training_Data.zip",
    "Validation": "ISIC-2017_Validation_Data.zip",
    "Test_v2": "ISIC-2017_Test_v2_Data.zip",
}


def open_sources(stack, acquisition, partitions):
    local = Path(acquisition["dataset"])
    records = {entry["name"]: entry for entry in acquisition["archives"]}
    sources = {}
    for partition in sorted(partitions):
        name = ARCHIVES[partition]
        entry = records[name]
        path = local / name
        if (entry["source"] != f"https://isic-archive.s3.amazonaws.com/challenges/2017/{name}"
                or path.stat().st_size != entry["bytes"]):
            raise ValueError(f"Invalid authorized archive record for {name}")
        require_digest(path, entry["sha256"])
        sources[partition] = stack.enter_context(ZipFile(path))
    return sources, records


def inspect(raw, width, height, policy):
    if (len(raw) > policy["maxBytes"] or width > policy["maxWidth"] or height > policy["maxHeight"]
            or width * height > policy["maxPixels"]):
        raise ValueError("Gallery asset exceeds the measured upload policy")
    with Image.open(BytesIO(raw), formats=["JPEG"]) as image:
        if image.size != (width, height):
            raise ValueError("Gallery image dimensions disagree with the audited split")
        image.verify()
    with Image.open(BytesIO(raw), formats=["JPEG"]) as image:
        image.draft("L", (64, 64))
        image.thumbnail((64, 64))
        return ImageStat.Stat(image).mean[0]


def select_examples(splits, roles, sources, records, policy):
    held_out = splits[splits.image_id.map(roles) == "held_out_test"].copy()
    held_out["area"] = held_out.width * held_out.height
    examples = []
    clusters = set()
    for index, label in enumerate(CLASSES):
        # Use the lower quarter by native area to keep the demo lightweight.
        # Within it, vary visible image brightness and keep clusters distinct.
        pool = held_out[held_out.label == index].sort_values(["area", "image_id"])
        shortlist = []
        for row in pool.head(len(pool) // 4).itertuples():
            member = row.image_path.split("!", 1)[1]
            raw = sources[row.partition].read(member)
            brightness = inspect(raw, row.width, row.height, policy)
            shortlist.append((brightness, row, member, raw))
        ordered = sorted(shortlist, key=lambda item: (item[0], item[1].image_id))
        for description, candidates in (("Darker", ordered), ("Lighter", reversed(ordered))):
            brightness, row, member, raw = next(item for item in candidates if item[1].cluster not in clusters)
            clusters.add(row.cluster)
            archive = records[ARCHIVES[row.partition]]
            examples.append({
                "id": row.image_id.lower().replace("_", "-"), "dataset": "ISIC 2017",
                "source": "ISIC 2017 Challenge", "sourceId": row.image_id, "sourceReference": CATALOG,
                "permission": "CC0 1.0 Universal (ISIC 2017 Challenge distribution)",
                "restrictions": "Team-local demonstration. Keep image bytes out of Git and credit the source.",
                "label": label, "fold": row.fold, "cluster": row.cluster, "primaryRelationship": "held_out_test",
                "assetPath": f"{row.image_id}.jpg", "format": "JPEG", "sha256": sha256(raw).hexdigest(),
                "bytes": len(raw), "width": row.width, "height": row.height, "pixels": row.area,
                "selectionRationale": f"{description} example within the lower native-area quartile for {label} "
                                      f"(mean thumbnail luminance {brightness:.1f}/255); distinct audited cluster.",
                "partition": row.partition, "archive": archive["name"], "archiveUrl": archive["source"],
                "archiveSha256": archive["sha256"], "archiveMember": member,
            })
    return examples


def prepare(select):
    if select and MANIFEST.exists():
        raise ValueError("The existing gallery selection is frozen")
    verified = verify_activation(PRIMARY, TRUSTED_REPRODUCTION)
    record = verified["record"]
    directory = TRUSTED_REPRODUCTION.parent
    acquisition_path = directory / "input-record.json"
    require_digest(acquisition_path, record["dataDigest"])
    acquisition = json.loads(acquisition_path.read_bytes())
    if acquisition["status"] != "acquired" or acquisition["license_source"] != CATALOG or "CC0" not in acquisition["authorization"]:
        raise ValueError("The authorized ISIC 2017 acquisition record is required")
    splits = verified_splits(record, directory)
    roles = roles_by_id(Config(**record["effectiveConfig"]["values"]), splits, record["winner"]["fold"])
    assigned = splits.set_index("image_id")
    policy = load_upload_policy(POLICY)
    if not policy:
        raise ValueError("The measured upload policy is required")
    with ExitStack() as stack:
        examples = None if select else load_examples(MANIFEST)
        partitions = ARCHIVES if select else {row["partition"] for row in examples}
        sources, records = open_sources(stack, acquisition, partitions)
        if select:
            examples = select_examples(splits, roles, sources, records, policy)
        staged = []
        for row in examples:
            source = assigned.loc[row["sourceId"]]
            archive = records[ARCHIVES[row["partition"]]]
            member = source.image_path.split("!", 1)[1]
            if (source.partition != row["partition"] or source.fold != row["fold"] or source.cluster != row["cluster"]
                    or source.label != CLASSES.index(row["label"]) or (source.width, source.height) != (row["width"], row["height"])
                    or roles[row["sourceId"]] != row["primaryRelationship"]
                    or (archive["name"], archive["sha256"], archive["source"], member) !=
                       (row["archive"], row["archiveSha256"], row["archiveUrl"], row["archiveMember"])):
                raise ValueError("Gallery provenance disagrees with the audited source")
            raw = sources[row["partition"]].read(member)
            inspect(raw, row["width"], row["height"], policy)
            if sha256(raw).hexdigest() != row["sha256"] or len(raw) != row["bytes"] or row["assetPath"] != row["sourceId"] + ".jpg":
                raise ValueError("Gallery original bytes or local asset name are incompatible")
            path = ASSET_ROOT / row["assetPath"]
            if path.is_symlink() or (path.exists() and digest(path) != row["sha256"]):
                raise ValueError(f"Refusing to replace incompatible gallery asset {path.name}")
            staged.append((path, raw))
    ASSET_ROOT.mkdir(parents=True, exist_ok=True)
    for path, raw in staged:
        if not path.exists():
            with path.open("xb") as stream:
                stream.write(raw)
    if select:
        MANIFEST.parent.mkdir(exist_ok=True)
        with MANIFEST.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump({"schemaVersion": 1, "examples": examples}, stream, indent=2)
            stream.write("\n")
    print(json.dumps({
        "galleryManifestSha256": digest(MANIFEST), "reproductionSha256": verified["reproductionSha256"],
        "policySha256": digest(POLICY), "splitSha256": record["splitDigest"],
        "verifiedArchives": {name: records[ARCHIVES[name]]["sha256"] for name in partitions},
        "authorization": acquisition["authorization"], "examples": examples,
    }, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--select", action="store_true", help="Create an initial selection before inference")
    prepare(parser.parse_args().select)
