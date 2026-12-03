from contextlib import ExitStack
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import sys

from flask import request
from jsonschema import Draft202012Validator
import numpy as np
import pytest
import torch

from backend import inference
from backend.app import create_app
from backend.gallery import load_examples, roles_by_id, verified_splits
from backend.tests.test_classification_artifact import GATE_U, POLICY, REFERENCE, read
from backend.tests.test_gallery import validate
from lesioncam.config import CLASSES, Config
from tools.model_identity import profile_digest
from tools.prepare_gallery import MANIFEST, PRIMARY, open_sources
from tools.run3_artifacts import digest


@pytest.mark.artifact
def test_gallery_upload_equivalence(monkeypatch, contract):
    trusted = inference.TRUSTED_REPRODUCTION
    if not all(path.is_file() for path in (MANIFEST, PRIMARY, trusted, POLICY)):
        pytest.skip("Stage authorized gallery assets, the trusted checkpoint and the measured upload policy")
    activation, record = read(PRIMARY), read(trusted)
    assert digest(trusted) == activation["reproductionManifest"]["sha256"]
    assert digest(PRIMARY.with_name("best.pt")) == activation["artifactDigest"] == record["winner"]["checkpointDigest"]
    assert profile_digest(activation["profile"]) == activation["profileDigest"]
    gate_p, gate_u = read(REFERENCE / "report.json"), read(GATE_U)
    tolerance_path = REFERENCE / "tolerances.json"
    assert gate_p["status"] == gate_u["status"] == "passed"
    assert gate_p["modelId"] == activation["modelId"]
    assert digest(tolerance_path) == gate_p["tolerancesSha256"]
    assert digest(POLICY) == gate_u["policySha256"]
    limits = read(tolerance_path)["limits"]
    acquisition_path = trusted.parent / "input-record.json"
    assert digest(acquisition_path) == record["dataDigest"]
    acquisition = read(acquisition_path)
    examples = load_examples(MANIFEST)
    splits = verified_splits(record, trusted.parent)
    cfg = Config(**record["effectiveConfig"]["values"])
    primary_roles = roles_by_id(cfg, splits, activation["fold"])
    replacement_roles = roles_by_id(cfg, splits, 0)
    monkeypatch.setenv("LESIONCAM_PORT", "5001")
    monkeypatch.setenv("LESIONCAM_GALLERY_MANIFEST", str(MANIFEST))
    monkeypatch.setenv("LESIONCAM_MODEL_MANIFEST", str(PRIMARY))
    monkeypatch.setenv("LESIONCAM_UPLOAD_POLICY", str(POLICY))
    app = create_app()
    client = app.test_client()
    runtime = app.extensions["model_service"].runtime
    device = os.getenv("LESIONCAM_EXPECT_DEVICE", "cuda" if torch.cuda.is_available() else "cpu")
    assert runtime.device.type == device and runtime.metadata["modelId"] == activation["modelId"]
    assert app.extensions["upload_policy"] == gate_u["policy"]
    base_url = "http://127.0.0.1:5001"
    captures = []
    render = inference.render_attribution

    def capture(attribution):
        captures.append(attribution)
        return render(attribution)

    monkeypatch.setattr(inference, "render_attribution", capture)
    request_cleanup = []

    @app.teardown_request
    def check_streams(_error):
        if request.method == "POST":
            request_cleanup.append(bool(request.upload_streams) and all(s.closed for s in request.upload_streams))

    response = client.get("/api/gallery", base_url=base_url)
    assert response.status_code == 200
    validate(contract, response, "/api/gallery", "application/json")
    rows = {row["id"]: row for row in response.json["examples"]}

    def submit(endpoint, image, fields=None):
        reply = client.post(endpoint, base_url=base_url, data={
            "image": (BytesIO(image), "image.jpg"), **(fields or {}),
        })
        assert reply.status_code == 200 and reply.headers["Cache-Control"] == "no-store"
        schema = contract["paths"][endpoint]["post"]["responses"]["200"]["content"]["application/json"]["schema"]
        body = reply.json
        Draft202012Validator({**schema, "components": contract["components"]}).validate(body)
        return body

    evidence = []
    with ExitStack() as stack:
        sources, archives = open_sources(stack, acquisition, {row["partition"] for row in examples})
        for row in examples:
            metadata = rows[row["id"]]
            source = row["sourceId"]
            assert metadata["sourceId"] == source and metadata["label"] == row["label"]
            assert metadata["relationship"] == primary_roles[source] == row["primaryRelationship"] == "held_out_test"
            assert archives[row["archive"]]["sha256"] == row["archiveSha256"]
            asset = client.get(metadata["imageUrl"], base_url=base_url)
            assert asset.status_code == 200 and asset.content_type == "image/jpeg"
            original = sources[row["partition"]].read(row["archiveMember"])
            assert original == asset.data and sha256(original).hexdigest() == row["sha256"]
            identity = {"modelId": activation["modelId"], "imageId": row["sha256"]}
            gallery_result = submit("/api/analyze", asset.data)
            upload_result = submit("/api/analyze", original)
            left, right = [reply["classification"] for reply in (gallery_result, upload_result)]
            prediction = left["predictedClass"]
            assert left["predictedClass"] == right["predictedClass"]
            for reply in (gallery_result, upload_result):
                assert reply["model"]["modelId"] == identity["modelId"] and reply["imageId"] == identity["imageId"]
                assert reply["explanation"]["target"] == prediction
                assert [item["classId"] for item in reply["classification"]["scores"]] == list(CLASSES)
            left_scores, right_scores = ([item["score"] for item in result["scores"]] for result in (left, right))
            assert np.argmax(left_scores) == np.argmax(right_scores) == CLASSES.index(prediction)
            score_residual = float(np.abs(np.array(left_scores) - right_scores).max())
            assert score_residual <= limits["score"]
            assert all(abs(sum(scores) - 1) <= limits["unitSum"] for scores in (left_scores, right_scores))
            assert len(captures) == 2 and captures[0].empty == captures[1].empty
            captures.clear()
            targets = []
            for index, target in enumerate(CLASSES):
                fields = {**identity, "target": target}
                left_reply = submit("/api/explain", asset.data, fields)
                right_reply = submit("/api/explain", original, fields)
                for reply in (left_reply, right_reply):
                    assert all(reply[key] == value for key, value in identity.items())
                    assert reply["explanation"]["target"] == target
                left_map, right_map = captures
                for cam in captures:
                    assert cam.index == index and cam.model_id == identity["modelId"] and cam.image_id == identity["imageId"]
                    assert cam.native.shape == (7, 7) and cam.full.shape == (row["height"], row["width"])
                assert left_map.empty == right_map.empty
                assert left_reply["explanation"]["status"] == right_reply["explanation"]["status"]
                assert (left_reply["explanation"]["status"] == "empty") == left_map.empty
                native = float((left_map.native - right_map.native).abs().max())
                full = float((left_map.full - right_map.full).abs().max())
                assert native <= limits["native"] and full <= limits["full"]
                targets.append({"target": target, "targetIndex": index, "empty": left_map.empty,
                                "nativeResidual": native, "fullResidual": full})
                captures.clear()
            assert not runtime.lock.locked() and not runtime.model.layer4._forward_hooks
            assert not app.extensions["upload_lock"].locked()
            evidence.append({**identity, "sourceId": source, "datasetLabel": row["label"], "fold": row["fold"],
                             "primaryRelationship": primary_roles[source], "replacementRelationship": replacement_roles[source],
                             "predictedClass": prediction, "predictedIndex": CLASSES.index(prediction),
                             "scores": left_scores, "scoreResidual": score_residual, "targets": targets})
    assert len(request_cleanup) == 48 and all(request_cleanup)
    report = {
        "device": device, "interpreter": sys.executable, "python": sys.version, "torch": torch.__version__,
        "modelId": activation["modelId"], "checkpointSha256": activation["artifactDigest"],
        "profileSha256": activation["profileDigest"], "manifestSha256": digest(MANIFEST),
        "reproductionSha256": digest(trusted), "splitSha256": record["splitDigest"],
        "policySha256": digest(POLICY), "tolerancesSha256": digest(tolerance_path),
        "limits": limits, "closedRequestStreams": len(request_cleanup), "examples": evidence,
    }
    if destination := os.getenv("LESIONCAM_GALLERY_ARTIFACT_REPORT"):
        Path(destination).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report))
