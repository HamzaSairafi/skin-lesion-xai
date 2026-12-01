from hashlib import sha256
from io import BytesIO
import csv
import json
import os
from types import SimpleNamespace

from jsonschema import Draft202012Validator
from PIL import Image
import pytest

from backend.app import create_app
from backend import gallery
from tools.model_identity import artifact_manifest


@pytest.fixture
def setup_gallery(tmp_path, monkeypatch):
    root = tmp_path / "assets"
    root.mkdir()
    manifest = tmp_path / "manifest.json"
    examples = []
    for index, label in enumerate(["MEL", "MEL", "SK", "SK", "NV", "NV"]):
        image = BytesIO()
        Image.new("RGB", (8, 6), (index, 40, 60)).save(image, format="JPEG")
        raw = image.getvalue()
        name = f"image-{index}.jpg"
        (root / name).write_bytes(raw)
        examples.append({
            "id": f"example-{index}", "dataset": "ISIC 2017", "source": "ISIC Challenge 2017",
            "sourceId": f"ISIC_{index:07}", "sourceReference": "https://challenge.isic-archive.com/data/#2017",
            "permission": "CC0 1.0", "restrictions": "Local demonstration assets",
            "label": label, "fold": 3, "cluster": index, "primaryRelationship": "held_out_test",
            "assetPath": name, "format": "JPEG", "sha256": sha256(raw).hexdigest(), "bytes": len(raw),
            "width": 8, "height": 6, "pixels": 48, "selectionRationale": "Controlled fixture.",
        })
    monkeypatch.setattr(gallery, "ASSET_ROOT", root)
    monkeypatch.setattr(gallery.inference, "TRUSTED_REPRODUCTION", tmp_path / "missing-trusted.json")
    monkeypatch.setenv("LESIONCAM_GALLERY_MANIFEST", str(manifest))
    monkeypatch.delenv("LESIONCAM_MODEL_MANIFEST", raising=False)
    monkeypatch.delenv("LESIONCAM_UPLOAD_POLICY", raising=False)

    def save():
        manifest.write_text(json.dumps({"schemaVersion": 1, "examples": examples}), encoding="utf-8")

    save()
    return SimpleNamespace(root=root, manifest=manifest, examples=examples, save=save, client=create_app().test_client())


def validate(contract, response, path, schema_type):
    schema = contract["paths"][path]["get"]["responses"][str(response.status_code)]["content"][schema_type]["schema"]
    Draft202012Validator({**schema, "components": contract["components"]}).validate(response.json)


def test_registered_images_and_public_projection(setup_gallery, contract):
    data = setup_gallery
    response = data.client.get("/api/gallery")
    assert response.status_code == 200
    validate(contract, response, "/api/gallery", "application/json")
    rows = response.json["examples"]
    assert [row["label"] for row in rows] == ["MEL", "MEL", "SK", "SK", "NV", "NV"]
    for example, row in zip(data.examples, rows, strict=True):
        assert row["relationship"] == "unknown"
        assert row["imageUrl"] == f'/api/gallery/{example["id"]}/image'
        served = data.client.get(row["imageUrl"])
        assert served.status_code == 200 and served.content_type == "image/jpeg"
        assert served.data == (data.root / example["assetPath"]).read_bytes()
        assert "assetPath" not in row
    (data.root / "unregistered.jpg").write_bytes(b"private")
    unknown = data.client.get("/api/gallery/unregistered.jpg/image")
    assert unknown.status_code == 404 and unknown.json["error"]["code"] == "sample_unknown"
    validate(contract, unknown, "/api/gallery/{id}/image", "application/json")


@pytest.mark.parametrize("damage", ["missing", "json", "few", "labels", "id", "source", "rights", "fold",
                                    "deleted", "modified", "format", "unreadable", "absolute", "traversal", "escape"])
def test_unavailable_is_sanitized_and_other_routes_still_work(setup_gallery, contract, damage):
    data = setup_gallery
    row, second = data.examples[:2]
    asset = data.root / row["assetPath"]
    if damage == "missing":
        data.manifest.unlink()
    elif damage == "json":
        data.manifest.write_text("{", encoding="utf-8")
    else:
        if damage in ("format", "unreadable"):
            raw = b"not an image"
            if damage == "format":
                stream = BytesIO()
                Image.new("RGB", (8, 6)).save(stream, format="GIF")
                raw = stream.getvalue()
            asset.write_bytes(raw)
            row.update(bytes=len(raw), sha256=sha256(raw).hexdigest())
        elif damage == "few":
            data.examples.pop()
        elif damage == "deleted":
            asset.unlink()
        elif damage == "modified":
            asset.write_bytes(b"z" * row["bytes"])
        elif damage == "escape":
            outside = data.root.parent / "private"
            outside.mkdir()
            asset.rename(outside / asset.name)
            link = data.root / "linked"
            try:
                link.symlink_to(outside, target_is_directory=True)
            except OSError:
                import _winapi

                _winapi.CreateJunction(str(outside), str(link))
            row["assetPath"] = f"linked/{asset.name}"
        else:
            field, value = {
                "labels": ("label", "NV"), "id": ("id", second["id"]), "source": ("sourceId", second["sourceId"]),
                "rights": ("permission", ""), "fold": ("fold", 5), "absolute": ("assetPath", str(asset)),
                "traversal": ("assetPath", f"../assets/{asset.name}"),
            }[damage]
            row[field] = value
        data.save()
    for path, contract_path in [
        ("/api/gallery", "/api/gallery"), (f'/api/gallery/{row["id"]}/image', "/api/gallery/{id}/image"),
    ]:
        response = data.client.get(path)
        assert response.status_code == 503 and response.json["error"]["code"] == "gallery_unavailable"
        validate(contract, response, contract_path, "application/json")
        assert str(data.root) not in response.get_data(as_text=True)
    assert data.client.get("/api/health").json["uploadLimits"] is None
    assert data.client.get("/api/research").status_code == 200
    assert data.client.get("/api/model").json["status"] == "unavailable"
    assert data.client.post("/api/analyze", base_url=f"http://127.0.0.1:{os.getenv('LESIONCAM_PORT', '5000')}").status_code == 503


def test_verified_split_roles_recalculate_after_replacement(setup_gallery, monkeypatch):
    data = setup_gallery
    path = gallery.inference.TRUSTED_REPRODUCTION
    splits = path.parent / "folds/splits.csv"
    splits.parent.mkdir()
    with splits.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["image_id", "label", "fold", "cluster", "width", "height"])
        for row in data.examples:
            writer.writerow([row["sourceId"], ("MEL", "SK", "NV").index(row["label"]), 3, row["cluster"], 8, 6])
        for number in range(6, 156):
            writer.writerow([f"source-{number}", number % 3, (number // 3) % 5, number, 8, 6])
    candidates = [{"fold": fold, "epoch": 6, "validationMacroAuc": 0.9 if fold == 3 else 0.8,
                   "checkpointDigest": str(fold) * 64} for fold in range(5)]
    config = json.loads((gallery.inference.ROOT / "results/run3/config.json").read_bytes())
    config["val_fraction"] = 0.5
    record = {
        "schemaVersion": 1, "runId": "a" * 64, "splitDigest": sha256(splits.read_bytes()).hexdigest(),
        "selection": {"metric": "validation macro AUC", "firstEligibleEpoch": 5},
        "effectiveConfig": {"values": config},
        "candidates": candidates, "winner": candidates[3],
    }
    path.write_text(json.dumps(record), encoding="utf-8")
    state = SimpleNamespace(runtime=None)
    monkeypatch.setattr("backend.app.load_service", lambda _: state)
    client = create_app().test_client()

    def roles():
        return [row["relationship"] for row in client.get("/api/gallery").json["examples"]]

    assert roles() == ["unknown"] * 6
    state.runtime = SimpleNamespace(metadata=artifact_manifest(record, candidates[3], "validation-selected", {}),
                                    reproduction_digest=sha256(path.read_bytes()).hexdigest())
    assert roles() == ["held_out_test"] * 6
    state.runtime.metadata = artifact_manifest(record, candidates[0], "replacement-test", {})
    replacement = roles()
    assert set(replacement) == {"training", "validation"}
    state.runtime.metadata["modelId"] = "f" * 64
    assert roles() == ["unknown"] * 6
    trusted_bytes = path.read_bytes()
    state.runtime.metadata = artifact_manifest(record, candidates[0], "replacement-test", {})
    path.write_bytes(trusted_bytes + b"\n")
    assert roles() == ["unknown"] * 6
    path.write_bytes(trusted_bytes)
    data.examples[0]["cluster"] = 42
    data.save()
    assert client.get("/api/gallery").status_code == 503
    data.examples[0]["cluster"] = 0
    data.save()
    splits.write_bytes(splits.read_bytes() + b"\n")
    assert roles() == ["unknown"] * 6


def test_png_is_served_with_verified_original_content(setup_gallery):
    data = setup_gallery
    row = data.examples[0]
    image = BytesIO()
    Image.new("RGB", (8, 6), "blue").save(image, format="PNG")
    raw = image.getvalue()
    (data.root / "sample.png").write_bytes(raw)
    row.update(assetPath="sample.png", format="PNG", bytes=len(raw), sha256=sha256(raw).hexdigest())
    data.save()
    reply = data.client.get("/api/gallery/example-0/image")
    assert reply.status_code == 200 and reply.content_type == "image/png" and reply.data == raw
